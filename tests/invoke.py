"""Explicit mention through real Pi tools with a scripted, loopback chat model.
Provide the path to a trusted Pi 1.11.0 executable. Use only on an isolated local test host.
"""
import argparse, hashlib, json, os, re, secrets, shutil, subprocess as sp, tempfile, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE=Path(__file__).resolve().parents[1]
SKILL='.agents/skills/orca-social/SKILL.md'
PROMPT='使用 $orca-social 在当前项目安装分身，允许下载官方依赖并本地构建，然后演示三方六条离线模拟交流。'
VERSION='5.0.0'
ARCH={'aarch64':'arm64','arm64':'arm64','x86_64':'amd64'}[os.uname().machine]
DONE='已完成离线安装和三方六条模拟交流。'
SKIPPED='未发现项目技能，停止。'

def require(ok,why):
    if not ok: raise RuntimeError(why)

class Scenario:
    def __init__(self,project,trusted):
        self.trusted=trusted
        self.project=project
        self.step=0
        self.key=secrets.token_hex(24)
        self.failed=False
        self.archives=False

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
            if self.trusted:
                maintenance=re.findall(r'\x60管理器 (doctor|auth)\x60',result)
                require(maintenance==['doctor','auth'],'maintenance list mismatch')
                self.actions.extend(maintenance)
            print('PASS complete SKILL.md read by Pi, actions parsed from result',flush=True)
        elif 2<=self.step<=len(self.actions)+1:
            expected=(f'校验通过 linux/{ARCH} 5.0.0','install OK 5.0.0','demo OK 5.0.0','doctor OK 5.0.0','不向聊天提供密钥')[self.step-2]
            if expected not in result:
                print('controlled error',re.findall(r'停止 [a-zA-Z0-9 一-龥，+.-]{1,64}',result),flush=True)
                raise RuntimeError('action failed: '+self.actions[self.step-2])
            if self.step==3:
                require(result.count('独立会话，零工具')==1,'missing installation probe')
            if self.step==4:
                require(result.count('独立会话，零工具')==6,'missing simulated rounds')
            print('PASS tool result',self.actions[self.step-2],flush=True)
        else: raise RuntimeError('unexpected extra request')
        self.step+=1
        if self.step==len(self.actions)+2: return None,DONE
        command=self.manager+' '+self.actions[self.step-2]
        if command.endswith(' install') and self.archives:
            command+=' --archives ../sources'
        return 'bash',{'command':command,'timeout':1800}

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


def copy_skill(project,installer):
    src=Path(SKILL).parent
    if not installer:
        shutil.copytree(BASE/src,project/src)
        return
    # Run the standard installer with only its archive transport replaced.
    import io, importlib.util, sys, zipfile
    sys.path.insert(0,str(installer.parent.resolve()))
    spec=importlib.util.spec_from_file_location('skill_install',installer)
    helper=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=helper
    spec.loader.exec_module(helper)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w') as z:
        z.writestr('orca-social-main/ignored.txt','not a dependency')
        for f in (BASE/src).rglob('*'):
            if f.is_file():z.write(f,'orca-social-main/'+str(f.relative_to(BASE)))
    def request(url):
        require(url=='https://codeload.github.com/allenhooray/orca-social/zip/main','source URL')
        return archive.getvalue()
    helper._request=request
    rc=helper.main(['--repo','allenhooray/orca-social','--path',str(src),'--method','download',
                    '--dest',str(project/src.parent)])
    def files(d):return {f.relative_to(d):f.read_bytes() for f in d.rglob('*') if f.is_file()}
    require(rc==0 and files(project)=={src/k:v for k,v in files(BASE/src).items()},'single directory')
    print('PASS standard installer, fixture archive, only named directory',flush=True)


def test(pi,archives,plugins,trusted=True,installer=None):
    with tempfile.TemporaryDirectory() as d:
        home=Path(d).resolve()
        project=home/'empty'
        copy_skill(project,installer)
        for sub in ('tmp','.pi/agent','.docker/cli-plugins'):(home/sub).mkdir(parents=True)
        if plugins:
            for name in ('docker-compose','docker-buildx'):
                (home/'.docker/cli-plugins'/name).symlink_to(plugins/name)
        case=Scenario(project,trusted)
        if archives:
            case.archives=True
            (home/'sources').mkdir()
            for pin in json.loads((project/SKILL).with_name('scripts').joinpath('pins.json').read_text())[ARCH].values():
                if isinstance(pin,dict):
                    name=pin['url'].split('/')[-1]
                    shutil.copyfile(archives/name,home/'sources'/name)
        env=dict(PATH=os.environ['PATH'],HOME=str(home),DOCKER_CONFIG=str(home/'.docker'),
                 TMPDIR=str(home/'tmp'),PI_SKIP_VERSION_CHECK='1',DO_NOT_TRACK='1',SHELL='/bin/bash',
                 LANG='en_US.UTF-8',BASH_ENV='/dev/null')
        with HTTPServer(('127.0.0.1',0),Handler) as server:
            server.case=case
            port=server.server_port
            agent=home/'.pi/agent'
            (agent/'models.json').write_text(json.dumps({'providers':{'local-test':{
                'baseUrl':f'http://127.0.0.1:{port}/v1','api':'openai-completions','apiKey':case.key,
                'models':[{'id':'skill-test','name':'Local test','contextWindow':64000,'maxTokens':4096,
                           'reasoning':False,'input':['text']}]}}}))
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                cli=[str(pi),'--approve' if trusted else '--no-approve','--no-mcp','--no-session',
                     '--model','local-test/skill-test','--tools','read,bash','-p',PROMPT]
                proc=sp.run(cli,cwd=project,env=env,capture_output=True,stdin=sp.DEVNULL,timeout=2200)
                require(not proc.returncode and not case.failed and
                        (DONE if trusted else SKIPPED).encode() in proc.stdout,'Pi did not complete')
            finally:
                server.shutdown()
                thread.join()
        if not trusted:
            require(not (project/'.orca-social').exists(),'untrusted installed')
            print('PASS untrusted project skipped')
            return
        state=json.loads((project/'.orca-social/state.json').read_text())
        require(case.step==7 and state['active']['version']==VERSION,'incomplete installation')
        print('PASS activated',state['active']['image'][:19],flush=True)
        for action in ('install','uninstall'):
            result=sp.run(['python3','-I','-B',str(Path(SKILL).parent/'scripts/social.py'),action],
                          cwd=project,env=env,capture_output=True,timeout=150)
            require(not result.returncode and '准备官方依赖'.encode() not in result.stdout,'maintenance')
        require(json.loads((project/'.orca-social/state.json').read_text())['active'] is None,'still active')
        print('PASS repeat install, uninstall, original round directory retained')
        sp.run(['docker','image','rm',state['active']['tag']],env=env,check=True,capture_output=True)

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('pi',type=Path)
    parser.add_argument('--plugins',type=Path)
    parser.add_argument('--archives',type=Path)
    parser.add_argument('--installer',type=Path)
    args=parser.parse_args()
    for trusted in (False,True):
        test(args.pi.resolve(),args.archives,args.plugins,trusted,args.installer)
