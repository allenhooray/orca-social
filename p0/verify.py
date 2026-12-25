"""Rebuild and exercise an isolated arm64 pair of processes. No real models."""
import argparse
import concurrent.futures
import contextlib
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
import uuid
from lab import HERE, LIMITS, docker, build

SERVER='exec orca-ide serve --bind 127.0.0.1 --port 6768 --no-pairing --refuse-public'
FIXTURE="""set -eu
mkdir -m700 /sandbox/fiction
node -e "$1" &
while ! test -f /tmp/fixture-ready; do sleep 0.05; done
""" + SERVER

def log(*data):
    print(*data,flush=True)

def require(condition, what):
    if not condition:
        raise RuntimeError(what)

def eventually(test, timeout=20):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if test():
            return
        time.sleep(.12)
    raise TimeoutError('Readiness check expired')

@contextlib.contextmanager
def instance(tag, mock=True):
    cmd=['sh','-c',FIXTURE,'fixture',(HERE/'mock.cjs').read_text()] if mock else []
    c=docker('create',*LIMITS,tag,*cmd)
    try:
        yield c
    finally:
        docker('rm','-f',c)

def inside(c,*args):
    return docker('exec',c,*args,timeout=35)

def call(c,*args):
    result=subprocess.run(['docker','exec',c,'orca-ide',*args,'--json'],
                          capture_output=True,timeout=25)
    if result.returncode:
        return {}
    msg=json.loads(result.stdout)
    return msg['result'] if msg.get('ok') else {}

def healthy(c):
    status=call(c,'status')
    return (status.get('app',{}).get('running') and status['runtime']['reachable']
            and status['runtime']['state']=='ready' and status['graph']['state']=='ready')

def start(c):
    docker('start',c)
    eventually(lambda:healthy(c),60)
    require(inside(c,'node','-e',
            'const s=require("net").connect(6768,"127.0.0.1",()=>{console.log("ok");s.end()})')=='ok','no listener')

def snapshot(c):
    return json.loads(inside(c,'node','/opt/probe.cjs','stats'))

def check_boundary(c):
    state=json.loads(docker('inspect',c))[0]
    require(not state['Mounts'] and not state['NetworkSettings']['Ports']
            and state['HostConfig']['NetworkMode']=='none' and state['HostConfig']['ReadonlyRootfs']
            and not state['HostConfig']['Privileged'],'container boundary')
    info=json.loads(inside(c,'node','/opt/probe.cjs','boundary'))
    log('boundary',info)
    require(info['uid']==10001 and int(info['cap'],16)==0 and info['nnp']=='1' and
            not info['dockerSocket'] and not info['auth'] and info['readonly']=='EROFS'
            and info['interfaces']==['lo'] and info['outbound']=='ENETUNREACH'
            and info['loggedOut'] and info['deviceFlag'],'probe failed')
    inside(c,'sh','-c','for d in /sandbox/codex /sandbox/.codex /sandbox/orca/codex-runtime-home/home; '
           'do test ! -e "$d/auth.json" || exit 1; done')

def idle(tag,seconds):
    with instance(tag,False) as c:
        start(c)
        inside(c,'mkdir','-m700','/sandbox/codex')
        check_boundary(c)
        log('idle starts',seconds)
        sample='date +%s; cat /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak'
        log('idle',docker('exec',c,'sh','-c',sample+f'; sleep {seconds}; '+sample+
             '; cat /sys/fs/cgroup/memory.events; du -sk /sandbox /tmp',timeout=seconds+45))
        require(healthy(c),'idle health')

def last(c,sid):
    entries=call(c,'agent','read',sid,'--limit','2').get('entries',[])
    return entries[-1]['text'] if entries and entries[-1]['role']=='assistant' else ''

def launch(c,key):
    result=call(c,'agent','launch','--worktree','path:/sandbox/fiction','--surface','chat',
                '--agent','codex','--model','fixture-model','--prompt','ASK-'+key)
    require(result.get('outcome',{}).get('kind')=='structured','no structured session')
    sid='orca_session_id:'+result['outcome']['sessionId']
    eventually(lambda:last(c,sid)=='PAPER-'+key)
    return sid

def send(c,sid,key):
    result=call(c,'agent','send',sid,'ASK-'+key)
    require(result.get('status')=='accepted','send refused')
    return result['receipt']['requestId']

def turn(c,sid,key):
    t=time.monotonic()
    rid=send(c,sid,key)
    done=call(c,'agent','wait',rid,'--timeout','15')
    require(done.get('outcome')=='success' and done['turn']=='own' and
            done['requestId']==rid and 'orca_session_id:'+done['orcaSessionId']==sid,'turn mismatch')
    require(last(c,sid)=='PAPER-'+key,'reply mismatch')
    return time.monotonic()-t

def active(tag,run):
    t=time.monotonic()
    with instance(tag) as c:
        start(c)
        ready=time.monotonic()-t
        require(call(c,'repo','add','--kind','folder','--path','/sandbox/fiction'),'folder failed')
        a=launch(c,'8000')
        log('cold',run,round(ready,3),round(time.monotonic()-t,3),snapshot(c))
        if run!=3:
            return
        check_boundary(c)
        require(call(c,'bot','list').get('bots')==[],'unexpected bot')
        rc=inside(c,'sh','-c','timeout 12 codex login --device-auth >/dev/null 2>&1; echo $?')
        log('offline device flow exit',rc)
        check_boundary(c)
        before=snapshot(c)
        times=[turn(c,a,f'{i:04d}') for i in range(1,31)]
        after=snapshot(c)
        log('serial n, total, median, max',len(times),sum(times),statistics.median(times),max(times))
        log('before',before,'after',after)
        b=launch(c,'8001')
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            for i in range(10):
                slow=pool.submit(turn,c,a,str(1000+i))
                fast=pool.submit(turn,c,b,str(2000+i))
                slow.result()
                fast.result()
        order=inside(c,'cat','/sandbox/replied').split()
        requests=[line.split() for line in inside(c,'cat','/sandbox/count').splitlines()]
        log('paired turns',20,'fast first',sum(order.index(str(2000+i))<order.index(str(1000+i)) for i in range(10)),
            'requests',len(requests),'tool counts',sorted({int(x[1]) for x in requests}),
            'auth headers',sum(int(x[2]) for x in requests),snapshot(c))
        require(len(requests)==len({x[0] for x in requests})==52,'extra requests')
        require(all(x[2]=='0' for x in requests),'unexpected authorization')
        counts=dict(line.split() for line in inside(c,'cat','/sandbox/context-count').splitlines())
        log('tools advertised',inside(c,'cat','/sandbox/tools'),
            'distinct synthetic IDs in A/B last request',counts['1009'],counts['2009'])
        require(int(counts['8001'])==1,'cross-session history')
        require(inside(c,'cat','/sandbox/cross')=='0','foreign synthetic id')
        send(c,a,'9999')
        eventually(lambda:'9999 ' in inside(c,'cat','/sandbox/count'))
        require('9999' not in inside(c,'cat','/sandbox/replied'),'late stop')
        inside(c,'touch','/sandbox/marker','/tmp/marker')
        t=time.monotonic()
        docker('restart','-t','5',c)
        eventually(lambda:healthy(c))
        elapsed=time.monotonic()-t
        inside(c,'sh','-c','test ! -e /sandbox/marker && test ! -e /tmp/marker && test ! -e /sandbox/count')
        require(not call(c,'agent','read',a).get('entries'),'history survived')
        require(call(c,'repo','add','--kind','folder','--path','/sandbox/fiction'),'folder failed')
        launch(c,'8002')
        time.sleep(max(0,31-(time.monotonic()-t)))
        require(inside(c,'cat','/sandbox/replied')=='8002','old reply')
        log('restart ready seconds',round(elapsed,3),'new reply only',snapshot(c))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--quick',action='store_true',help='skip 30-minute idle window')
    args=parser.parse_args()
    tag='orca-social-p0:'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(dir=HERE) as context:
        build(Path(context),tag)
    try:
        for n in range(1,4):
            active(tag,n)
        if not args.quick:
            idle(tag,1800)
    finally:
        docker('image','rm',tag)
