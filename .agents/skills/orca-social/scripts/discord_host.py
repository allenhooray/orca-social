"""Short-lived Discord connection. Never reads history or accepts an arbitrary URL."""
import hashlib
import json
import logging
import queue
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

from safety import check, inspect_message, mine, payload
from transport import HOST, _https, pin, remote_v4, checked_peer, unique_fields


def vendor():
    wheel=Path(__file__).parent/'vendor/websockets-15.0.1-py3-none-any.whl'
    check(not wheel.is_symlink() and hashlib.sha256(wheel.read_bytes()).hexdigest()==
          'f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f','websocket-package')
    if str(wheel) not in sys.path:sys.path.insert(0,str(wheel))


def credential(alias):
    result=subprocess.run(['/usr/bin/security','find-generic-password','-s','orca-social-discord',
                           '-a',alias,'-w'],capture_output=True,stdin=subprocess.DEVNULL,
                          timeout=12,env={'PATH':'/usr/bin:/bin'})
    key=result.stdout.decode('ascii').strip()
    check(result.returncode==0 and 24<len(key)<300 and key.isprintable() and ' ' not in key,'credential')
    return key


def request(cfg,path,key=None,body=None):
    host=HOST['discord']
    return _https(host,pin(host,mode=cfg['dns']),path,200,method='GET' if body is None else 'POST',
                  auth='Bot '+key if key else None,data=body,channel=cfg['channel'])


def connect(dns):
    vendor()
    from websockets.sync.client import connect as open_socket
    host=HOST['gateway']
    ip=pin(host,mode=dns)
    remote_v4(ip)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.hostname_checks_common_name=False
    ctx.load_default_certs()
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        sock.settimeout(8)
        sock.connect((ip,443))
        checked_peer(sock,ip)
        ws=open_socket('wss://gateway.discord.gg/?v=10&encoding=json',sock=sock,ssl=ctx,
                       proxy=None,compression=None,open_timeout=8,close_timeout=2,
                       max_size=262144,max_queue=8,ping_interval=None)
        checked_peer(ws.socket,ip)
        return ws


def decode(frame):
    check(type(frame) is str and len(frame)<=262144,'gateway-frame')
    return json.loads(frame,object_pairs_hook=unique_fields)


class Events:
    def __init__(self,cfg,ws,key):
        self.cfg=cfg
        self.ws=ws
        self.messages=queue.Queue(4)
        self.ready=threading.Event()
        self.failed=threading.Event()
        self.closed=threading.Event()
        greeting=decode(ws.recv(timeout=8))
        check(greeting['op']==10,'gateway-hello')
        self.interval=greeting['d']['heartbeat_interval']/1000
        check(1<=self.interval<=90,'heartbeat')
        self.start=time.time()
        ws.send(json.dumps(dict(op=2,d=dict(token=key,intents=1<<9,properties={
            'os':'macos','browser':'orca-social','device':'orca-social'}))))
        self.thread=threading.Thread(target=self.pump,daemon=True)
        self.thread.start()
        check(self.ready.wait(10) and not self.failed.is_set(),'gateway-ready')

    def pump(self):
        seq=None
        ack=True
        beat=time.monotonic()+self.interval/2
        try:
            while not self.closed.is_set():
                if time.monotonic()>=beat:
                    check(ack,'heartbeat-timeout')
                    self.ws.send(json.dumps(dict(op=1,d=seq)))
                    beat=time.monotonic()+self.interval
                    ack=False
                try:event=decode(self.ws.recv(timeout=max(.01,beat-time.monotonic())))
                except TimeoutError:continue
                op=event['op']
                if op==11:
                    ack=True
                    continue
                if op==1:
                    self.ws.send(json.dumps(dict(op=1,d=seq)))
                    ack=False
                    continue
                check(op==0 and type(event['s']) is int and (seq is None or event['s']>seq),'gateway-event')
                seq=event['s']
                data=event['d']
                if event['t']=='READY':
                    check(not self.ready.is_set() and data['user']['id']==self.cfg['bot']
                          and data['user']['bot'] is True,'gateway-identity')
                    self.ready.set()
                elif event['t']=='MESSAGE_CREATE' and self.ready.is_set():
                    if (data.get('guild_id'),data.get('channel_id'),data.get('author',{}).get('id'))==(
                            self.cfg['guild'],self.cfg['channel'],self.cfg['peer']):
                        self.messages.put_nowait(data)
        except BaseException:
            self.failed.set()
            self.ready.set()

    def healthy(self):
        check(not self.failed.is_set(),'gateway-disconnected')

    def next(self):
        while True:
            self.healthy()
            try:return self.messages.get(timeout=.25)
            except queue.Empty:pass


def serve(pipe,cfg):
    logging.disable(logging.CRITICAL)
    check(request(cfg,'/api/v10/gateway')['url'].rstrip('/')=='wss://gateway.discord.gg','gateway-url')
    key=credential(cfg['alias'])
    base='/api/v10/channels/'+cfg['channel']
    me=request(cfg,'/api/v10/users/@me',key)
    check(me['bot'] is True and me['id']==cfg['bot'] and
          me['username'].casefold()==cfg['bot_name'].casefold(),'bot-identity')
    room=request(cfg,base,key)
    check(room['type']==0 and room['guild_id']==cfg['guild'] and room['id']==cfg['channel']
          and room['name']==cfg['channel_name'],'channel')
    parent=None
    last=0
    with connect(cfg['dns']) as ws:
        stream=Events(cfg,ws,key)
        pipe.send(True)
        for slot in range(4):
            command=pipe.recv()
            stream.healthy()
            check(command['slot']==slot and command['parent']==parent,'order')
            if mine(cfg,slot):
                msg=payload(cfg,slot,command['text'],parent)
                time.sleep(max(0,last+2-time.monotonic()))
                stream.healthy()
                start=time.time()
                response=request(cfg,base+'/messages',key,msg)
                receipt=inspect_message(cfg,slot,parent,response,start,msg)
            else:
                receipt=inspect_message(cfg,slot,parent,stream.next(),stream.start)
            stream.healthy()
            parent=receipt['id']
            last=time.monotonic()
            pipe.send(receipt)
        stream.closed.set()
