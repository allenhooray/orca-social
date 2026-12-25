"""Pinned HTTPS transport. No redirects, proxy discovery, persistent DNS or retries."""
import errno
import http.client
import ipaddress
import json
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor

from safety import check, Denied
import re

HOST={'discord':'discord.com','gateway':'gateway.discord.gg'}
# Only the public recursive resolvers have static bootstrap addresses.
RESOLVERS = (
    ('cloudflare-dns.com', '1.1.1.1', '/dns-query'),
    ('dns.google', '8.8.8.8', '/resolve'),
)
DNS_MODES = ('system', 'doh')
SPECIAL = tuple(map(ipaddress.ip_network, (
    '0.0.0.0/8', '100.64.0.0/10', '192.0.0.0/24', '192.88.99.0/24',
    '198.18.0.0/15', '224.0.0.0/4', '240.0.0.0/4',
)))


def public(address):
    check(isinstance(address, str) and '%' not in address, 'address')
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        raise Denied('address') from None
    check(ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_private
          or ip.is_link_local or ip.is_loopback or ip.is_unspecified), 'non-public-dns')
    if ip.version == 4:
        check(not any(ip in net for net in SPECIAL), 'special-address')
    else:
        check(not (ip.ipv4_mapped or ip.sixtofour or ip.teredo or
                   ip in ipaddress.ip_network('64:ff9b::/96')), 'translated-address')
    return ip


def remote_v4(address):
    ip = public(address)
    check(ip.version == 4 and str(ip) == address, 'ipv4-required')
    # Reject even a global address assigned to a local NIC. No packet is sent.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.bind((address, 0))
        except OSError as exc:
            check(exc.errno == errno.EADDRNOTAVAIL, 'local-address-check')
        else:
            raise Denied('local-address')


def unique_fields(pairs):
    result = {}
    for k, v in pairs:
        check(k not in result, 'duplicate-json-field')
        result[k] = v
    return result


def checked_peer(sock, address):
    check(sock.getpeername() == (address, 443) and sock.getsockname()[0] != address, 'peer')


def read_response(res, expected, doh):
    check(res.status == expected and not 300 <= res.status < 400, 'upstream-'+str(res.status))
    kind = res.getheader('Content-Type', '').split(';')[0].strip().lower()
    check(kind in (('application/dns-json','application/json') if doh else ('application/json',)),
          'response-format')
    check(res.getheader('Content-Encoding','identity').lower() == 'identity', 'encoding')
    limit = 16384 if doh else 131072
    body = res.read(limit+1)
    check(len(body) <= limit, 'response-size')
    data = json.loads(body, object_pairs_hook=unique_fields)
    check(type(data) is dict, 'response-shape')
    return data


def _https(host, address, path, expected, *, method='GET', auth=None, data=None, doh=False, channel=None):
    if doh:
        check(method == 'GET' and auth is None and data is None and expected == 200 and
              any((host,address,path) == (name,ip,query(prefix,target))
                  for name,ip,prefix in RESOLVERS for target in HOST.values()), 'doh-route')
    elif auth is None:
        check(method=='GET' and host==HOST['discord'] and path=='/api/v10/gateway'
              and expected==200 and data is None,'probe-route')
    else:
        check(re.fullmatch('[0-9]{17,20}',channel),'channel')
        base='/api/v10/channels/'+channel
        check(host==HOST['discord'] and expected==200 and (
            (method=='GET' and path in ('/api/v10/users/@me',base) and data is None)
            or (method=='POST' and path==base+'/messages' and type(data) is dict)), 'private-route')
    remote_v4(address)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_default_certs()
    ctx.hostname_checks_common_name = False
    check(ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED, 'tls-policy')
    conn = http.client.HTTPSConnection(host, 443, context=ctx)
    conn.auto_open = False  # A closed pinned socket must never reconnect by DNS.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(4 if doh else 9)
            raw.connect((address, 443))
            checked_peer(raw, address)
            conn.sock = ctx.wrap_socket(raw, server_hostname=host)
            checked_peer(conn.sock, address)
            headers = {'User-Agent':'OrcaSocial/3.1', 'Connection':'close',
                       'Accept':'application/dns-json' if doh else 'application/json'}
            if auth is not None:
                headers['Authorization'] = auth
            if data is not None:
                headers['Content-Type'] = 'application/json'
            conn.request(method, path, None if data is None else json.dumps(data).encode(), headers)
            return read_response(conn.getresponse(), expected, doh)
    finally:
        conn.close()


def query(prefix, host):
    check(host in HOST.values(), 'host')
    return prefix+'?name='+host+'&type=A'


def records(host, obj):
    check(host in HOST.values() and type(obj) is dict, 'dns-host')
    check(type(obj.get('Status')) is int and obj['Status'] == 0 and obj.get('TC') is False
          and obj.get('CD') is False, 'dns-status')
    question, answers = obj.get('Question'), obj.get('Answer')
    check(type(question) is list and len(question)==1 and type(answers) is list
          and 0<len(answers)<=32 and not obj.get('Additional') and not obj.get('Authority'), 'dns-shape')
    for row in question+answers:
        check(type(row) is dict and type(row.get('type')) is int and row['type']==1
              and row.get('name') in (host, host+'.'), 'dns-owner-type')
    ips = set()
    for row in answers:
        ttl = row.get('TTL')
        check(type(ttl) is int and 0<ttl<=86400, 'dns-ttl')
        ip = public(row.get('data'))
        check(ip.version==4 and str(ip)==row['data'] and ip not in ips, 'dns-record')
        ips.add(ip)
    return frozenset(ips), min(r['TTL'] for r in answers)


def resolve_one(server, host):
    name, address, prefix = server
    reply = _https(name, address, query(prefix,host), 200, doh=True)
    ips, ttl = records(host, reply)
    return ips, time.monotonic()+ttl


def pin(host, resolver=socket.getaddrinfo, *, mode='system'):
    check(host in HOST.values() and mode in DNS_MODES,'host-or-mode')
    if mode == 'system':
        answers = resolver(host,443,type=socket.SOCK_STREAM)
        ips = [public(row[4][0]) for row in answers]
        ip = next((v for v in ips if v.version==4), None)
        check(ip is not None,'ipv4-required')
        return str(ip)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(resolve_one, server, host) for server in RESOLVERS]
        (a, expires_a), (b, expires_b) = [job.result() for job in jobs]
    check(a and a == b, 'dns-disagreement')
    check(time.monotonic() < min(expires_a, expires_b), 'dns-expired')
    # Never choose a different address after a failed connect.
    return str(min(a))
