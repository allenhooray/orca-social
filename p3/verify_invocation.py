"""macOS arm64 only. Real isolated Orca + Pi; scripted loopback model, no API credentials."""
import argparse
import shlex
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess as sp
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE=Path(__file__).resolve().parent
ORCA='/Applications/Orca.app/Contents/Resources/bin/orca'
PIN='d7e33874b4e9f10ad6f0b7f16da0e341f17ddd441e46c3a81f8612299dfdce05'
PI='44628583b354ea6ed3652befc8fbedffdea637086cd845d2e10e8347f2436621'
SKILL='.agents/skills/orca-social/SKILL.md'
PROMPT='使用 $orca-social 在当前项目离线安装我的分身，验证健康后演示四轮模拟交流。'
VERSION='3.0.0'
ARCH='arm64'
DIST=BASE/'dist'
DONE='已完成离线安装和四轮模拟交流。'
SKIPPED='未发现项目技能，停止。'
CACHE=BASE/'.work/orcad-artifacts'
PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'

def require(ok,why):
    if not ok: raise RuntimeError(why)

class Scenario:
    def __init__(self,project,trusted):
        self.trusted=trusted
        self.project=project
        self.step=0
        self.key=secrets.token_hex(24)
        self.failed=False

    def decide(self,body):
        require(body['model']=='skill-test','model')
        messages=body['messages']
        tools={row['function']['name'] for row in body.get('tools',[])}
        text=json.dumps(messages,ensure_ascii=False)
        print('mock turn',self.step,'read available', 'read' in tools,'bash available','bash' in tools,flush=True)
        require(any(m['role']=='user' and PROMPT in json.dumps(m['content'],ensure_ascii=False)
                    for m in messages),'explicit request missing')
        require({'read','bash'}<=tools,'missing tools')
        if self.step==0:
            location=str(self.project/SKILL)
            if not self.trusted:
                require(SKILL not in text and '验证、诊断' not in text,'unexpected project skill')
                self.step+=1
                return None,SKIPPED
            require('<available_skills>' in text and location in text and '验证、诊断' in text,'skill not advertised')
            print('PASS explicit mention and project skill location in request',flush=True)
            self.step+=1
            return 'read',{'path':location}
        last=messages[-1]
        require(last.get('role')=='tool','expected a real tool result')
        result=last['content']
        if isinstance(result,list):
            result='\n'.join(t.get('text','') for t in result)
        if self.step==1:
            expected=(self.project/SKILL).read_text().strip()
            require(expected in result,'skill read mismatch')
            found=re.search(r'管理器. 指 .(python3 -I -B [^\x60]+)\x60',result)
            require(found and found[1]=='python3 -I -B .agents/skills/orca-social/scripts/social.py','manager mismatch')
            self.manager=found[1]
            self.actions=re.findall(r'\x60管理器 (check|install|demo)\x60',result)
            require(self.actions==['check','install','demo'],'action list mismatch')
            if VERSION=='3.1.0':
                maintenance=re.findall(r'\x60管理器 (doctor|auth)\x60',result)
                require(maintenance==['doctor','auth'],'maintenance list mismatch')
                self.actions.extend(maintenance)
            print('PASS complete SKILL.md read by Pi, actions parsed from result',flush=True)
        elif 2<=self.step<=len(self.actions)+1:
            expected=('校验通过 linux/arm64 3.0.0','install OK 3.0.0','demo OK 3.0.0','doctor OK 3.0.0','不向聊天提供密钥')[self.step-2].replace('3.0.0',VERSION).replace('arm64',ARCH)
            if expected not in result:
                print('filtered diagnostics',re.findall(r'停止 [a-zA-Z0-9 一-龥，+.-]{1,65}|Permission denied|No such file|timed out|command not found|Killed',result),flush=True)
                raise RuntimeError('action failed: '+self.actions[self.step-2])
            if self.step==3:
                require(result.count('独立会话，零工具')==1,'missing installation probe')
            if self.step==4:
                require(result.count('独立会话，零工具')==4,'missing simulated rounds')
            print('PASS tool result',self.actions[self.step-2],flush=True)
        else: raise RuntimeError('unexpected extra request')
        self.step+=1
        if self.step==len(self.actions)+2: return None,DONE
        command=self.manager+' '+self.actions[self.step-2]
        if ARCH=='amd64':
            require('明确同意跨架构模拟' in PROMPT and '--emulate' in (self.project/SKILL).read_text(),'emulation consent')
            command+=' --emulate'
        return 'bash',{'command':command,'timeout':390 if ARCH=='amd64' else 150}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        case=self.server.case
        try:
            require(self.path=='/v1/chat/completions' and not case.failed,'endpoint')
            require(self.headers.get('Authorization')=='Bearer '+case.key,'probe identity')
            length=int(self.headers['Content-Length'])
            require(0<length<1048576,'size')
            name,args=case.decide(json.loads(self.rfile.read(length)))
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.end_headers()
            def emit(delta,finish=None):
                msg={'id':'chatcmpl-local'+str(case.step),'object':'chat.completion.chunk',
                     'created':int(time.time()),'model':'skill-test',
                     'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                self.wfile.write(b'data: '+json.dumps(msg).encode()+b'\n\n')
            emit({'role':'assistant'})
            if name:
                emit({'tool_calls':[{'index':0,'id':'call_test_'+str(case.step),'type':'function',
                                    'function':{'name':name,'arguments':json.dumps(args)}}]})
            else: emit({'content':args})
            emit({},'tool_calls' if name else 'stop')
            self.wfile.write(b'data: [DONE]\n\n')
        except Exception as e:
            print('mock stopped',str(e) if type(e)==RuntimeError else type(e).__name__,flush=True)
            case.failed=True
            self.send_error(400)

def invoke(root,project,case,port):
    private=Path.home()
    require(re.fullmatch(r'/Users/[a-zA-Z0-9._-]+',str(private)),'requires local macOS user')
    socket_path=Path('/var/run/docker.sock').resolve()
    require(socket_path.is_socket(),'local Docker required')
    rules=f'''(version 1)(allow default)
    (deny network-outbound (remote ip "*:*"))
    (allow network-outbound (remote ip "localhost:*"))
    (deny file-read* file-write* (subpath "{private}"))
    (allow file-read* (literal "{socket_path}"))'''
    for name in ('tmp','.docker/cli-plugins','.pi/agent'): (root/name).mkdir(parents=True)
    (root/'.docker/cli-plugins/docker-compose').symlink_to('/Applications/Docker.app/Contents/Resources/cli-plugins/docker-compose')
    agent=root/'.pi/agent'
    (agent/'models.json').write_text(json.dumps({'providers':{'local-test':{
        'baseUrl':f'http://127.0.0.1:{port}/v1','api':'openai-completions','apiKey':case.key,
        'models':[{'id':'skill-test','name':'Local test','contextWindow':64000,'maxTokens':4096,
                   'reasoning':False,'input':['text']}]}}}))
    (agent/'settings.json').write_text(json.dumps(dict(defaultProvider='local-test',defaultModel='skill-test',
                                                         shellCommandPrefix='export PATH='+PATH+';',
                                                         defaultTools=['read','bash'])))
    env=dict(PATH=str(root/'pi')+':'+PATH,
             HOME=str(root),ORCA_USER_DATA_PATH=str(root/'profile'),ORCA_SERVE_RUNTIME='orcad',
             PI_SKIP_VERSION_CHECK='1',SHELL='/bin/bash',TMPDIR=str(root/'tmp'),DO_NOT_TRACK='1',
             DOCKER_CONFIG=str(root/'.docker'),LANG='en_US.UTF-8',BASH_ENV='/dev/null')
    pi=root/'pi/pi'
    exe=pi.rename(pi.with_name('pi-real'))
    # Scope one-time approval to this exact, verified temporary project.
    approval=' --approve' if case.trusted else ''
    pi.write_text('#!/bin/sh\n[ "$(pwd -P)" = '+shlex.quote(str(project))+' ] || exit 90\nexec '+shlex.quote(str(exe))+approval+' "$@"\n')
    pi.chmod(0o700)
    require(CACHE.is_dir(),'prepare official orcad runtime first')
    shutil.copytree(CACHE,root/'profile/orcad-artifacts',symlinks=True)
    cli=['/usr/bin/sandbox-exec','-p',rules,ORCA]
    kw=dict(env=env,cwd=project,stdin=sp.DEVNULL,stderr=sp.DEVNULL)
    def call(*args):
        obj=sp.run([*cli,*args,'--json'],**kw,stdout=sp.PIPE,timeout=15)
        if not obj.stdout:raise RuntimeError('CLI unavailable '+args[0])
        out=json.loads(obj.stdout)
        if not out.get('ok'):
            raise RuntimeError(args[0]+' '+out.get('error',{}).get('code','failure'))
        return out['result']
    proc=start_server(cli,kw)
    try:
        for _ in range(30):
            require(proc.poll() is None,'server stopped')
            time.sleep(.5)
            try:status=call('status')
            except RuntimeError:continue
            if status.get('runtime',{}).get('state')=='ready':break
        else:raise RuntimeError('server not ready')
        require((root/'profile').is_dir() and os.getpgid(status['app']['pid'])==proc.pid,'wrong server')
        call('repo','add','--path',str(project),'--kind','folder')
        rows=call('skills','installed')['skills']
        require(any(r['name']=='orca-social' and r['sourceKind']=='repo' for r in rows),'not discovered')
        print('PASS isolated runtime and project discovery',flush=True)
        time.sleep(2)
        result=call('agent','launch','--worktree','path:'+str(project),'--surface','chat',
                    '--agent','pi','--model','local-test/skill-test','--prompt',PROMPT)['outcome']
        require(result['kind']=='structured','not structured')
        print('PASS structured launch, project approval',case.trusted,flush=True)
        for _ in range(410 if ARCH=='amd64' else 135):
            time.sleep(1)
            require(not case.failed,'mock rejection')
            reply=call('agent','read','orca_session_id:'+result['sessionId'])
            final=DONE if case.trusted else SKIPPED
            if reply.get('entries') and reply['entries'][-1].get('text')==final:
                require(case.step==(len(case.actions)+2 if case.trusted else 1),'incomplete chain')
                break
            require(reply.get('state') not in ['failed','error'],'agent failed')
        else:raise RuntimeError('timeout')
        if not case.trusted:
            require(not (project/'.orca-social').exists(),'unexpected installation')
            print('PASS default trust: prompt present, skill absent, mock stopped before tools',flush=True)
            return
        state=json.loads((project/'.orca-social/state.json').read_text())
        require(state['active']==hashlib.sha256((project/'release/manifest.json').read_bytes()).hexdigest(),'activation')
        print('PASS structured final reply and active manifest',flush=True)
    finally:
        stop_server(proc)
    verify_identity(cli[:-1],kw,project)

def start_server(cli,kw):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=str(s.getsockname()[1])
    return sp.Popen([*cli,'serve','--bind','127.0.0.1','--port',port,'--no-pairing','--refuse-public'],
                    **kw,stdout=sp.DEVNULL,start_new_session=True)

def stop_server(proc):
    if proc.poll() is not None:return
    os.killpg(proc.pid,signal.SIGTERM)
    try:proc.wait(timeout=8)
    except sp.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait(timeout=5)

def prepare():
    # Separate online dependency preparation. No projects, agents or real profile.
    require(not CACHE.exists(),'use a fresh work directory')
    CACHE.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='social-prep-') as d:
        root=Path(d)
        env=dict(HOME=d,PATH=PATH,TMPDIR=d,ORCA_USER_DATA_PATH=str(root/'profile'),
                 ORCA_SERVE_RUNTIME='orcad',DO_NOT_TRACK='1',SHELL='/bin/bash')
        kw=dict(env=env,cwd=root,stdin=sp.DEVNULL,stderr=sp.DEVNULL)
        proc=start_server([ORCA],kw)
        try:
            for _ in range(150):
                time.sleep(2)
                require(proc.poll() is None,'runtime preparation stopped')
                info=sp.run([ORCA,'status','--json'],**kw,stdout=sp.PIPE,timeout=15)
                if info.returncode:continue
                status=json.loads(info.stdout)['result']
                if status.get('runtime',{}).get('state')=='ready':
                    require(os.getpgid(status['app']['pid'])==proc.pid,'wrong runtime')
                    break
            else:raise RuntimeError('dependency timeout')
        finally:stop_server(proc)
        src=root/'profile/orcad-artifacts'
        require(list(src.glob('darwin-arm64/*/.runtime-node')),'missing orcad runtime')
        shutil.move(src,CACHE)
        print('PASS isolated orcad dependency preparation')

def verify_identity(sandbox,kw,project):
    # Separate direct auth tests only. No deployment command outside the Pi session.
    target=project/'.orca-social/identity.json'
    cfg=json.loads(target.read_text())
    require(cfg['enabled'] is False and not any(cfg[k] for k in ('bot','peer','guild','channel','model')),
            'expected simulation defaults')
    cfg.update({k:str(i)*18 for i,k in enumerate(('bot','peer','guild','channel'),1)})
    cfg['model']='codex/gpt-6.2-sol'
    for patch,reason in [({},'未登录、未启用收发'),({'enabled':True},'禁止附加字段或启用发送'),
                         ({'extra':'test'},'禁止附加字段或启用发送'),({'peer':cfg['bot']},'请补齐独立身份'),
                         ({'model':'unknown'},'身份或模型无效')]:
        target.write_text(json.dumps({**cfg,**patch}))
        response=sp.run([*sandbox,'python3','-I','-B','.agents/skills/orca-social/scripts/social.py','auth'],
                        **dict(kw,stderr=sp.STDOUT),stdout=sp.PIPE,timeout=35)
        require(response.returncode==int(bool(patch)) and reason in response.stdout.decode(),'auth boundary')
    print('PASS direct auth checks: synthetic identity accepted, four invalid profiles rejected')

def run(pi,trusted):
    bundle=DIST/f'orca-social-{VERSION}-linux-{ARCH}.zip'
    require(hashlib.sha256(bundle.read_bytes()).hexdigest()==PIN,'unverified zip')
    require(hashlib.sha256(pi.read_bytes()).hexdigest()==PI,'unverified Pi')
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='social-invoke-') as d:
        root=Path(d)
        project=root/'project'
        with zipfile.ZipFile(bundle) as z:z.extractall(project)
        shutil.unpack_archive(str(pi),d,'gztar',filter='data')
        scenario=Scenario(project,trusted)
        with HTTPServer(('127.0.0.1',0),Handler) as server:
            server.case=scenario
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:invoke(root,project,scenario,server.server_port)
            finally:
                server.shutdown()
                thread.join()

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true',help='let isolated Orca fetch its official runtime only')
    if parser.parse_args().prepare:
        prepare()
    else:
        for trusted in (False,True):
            run(BASE/'.work/pi.tgz',trusted)
        print('PASS both temporary profiles removed')
