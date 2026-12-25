"""Only the two explicit local Codex routes. No access to account or agent files."""
import http.client
import json
import os
import socket
import subprocess
from safety import check, build, validate
MODEL_PATH='/v1/responses'
from transport import read_response

APP='/Applications/magpie.app/Contents/MacOS/magpie'
ENDPOINT=('127.0.0.1',3425)


def command(*args):
    return subprocess.check_output(args,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                   timeout=4,text=True)


def listener():
    pids=[line[1:] for line in command('/usr/sbin/lsof','-nP','-iTCP:3425',
                                      '-sTCP:LISTEN','-Fp').splitlines() if line.startswith('p')]
    check(len(pids)==1 and pids[0].isdigit(),'magpie-listener')
    uid,exe=command('/bin/ps','-p',pids[0],'-o','uid=,comm=').strip().split(None,1)
    check(int(uid)==os.getuid() and os.path.samefile(APP,exe),'magpie-owner')
    return int(pids[0])


def preflight(model):
    view=json.loads(command(APP,'status','--json'))
    check(view.get('running') is True and view.get('pid')==listener() and
          view.get('url','').rstrip('/')=='http://127.0.0.1:3425','magpie-status')
    lines=[line.split() for line in command(APP,'models','pi').splitlines()]
    check(any(row and row[0]==model and 'low' in row[-1].split('/') for row in lines),'magpie-catalog')
    return view['pid']


def ask(model,slot,prior,pid):
    raw=json.dumps(build(model,slot,prior),ensure_ascii=False,separators=(',',':')).encode()
    return validate(_post(raw,pid),model)


def _post(raw_body,pid):
    check(listener()==pid,'magpie-restarted')
    conn=http.client.HTTPConnection(*ENDPOINT)
    conn.auto_open=False
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as raw:
            raw.settimeout(14)
            raw.connect(ENDPOINT)
            check(raw.getpeername()==ENDPOINT and raw.getsockname()[0]==ENDPOINT[0] and
                  listener()==pid,'magpie-peer')
            conn.sock=raw
            # Magpie attributes loopback requests by User-Agent. No login material needed.
            headers={'User-Agent':'OrcaSocial/3.1','Connection':'close',
                     'Content-Type':'application/json','Accept':'application/json'}
            conn.request('POST',MODEL_PATH,raw_body,headers)
            return read_response(conn.getresponse(),200,False)
    finally:
        conn.close()
