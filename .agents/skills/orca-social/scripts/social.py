"""Install a pinned local build and run bounded, isolated sessions."""
import argparse, contextlib, fcntl, json, os, re, selectors, shutil
import subprocess as sp
import sys, tempfile, time, uuid
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from brokers import close_client
from channel import Channel
from transport import unique_fields
from safety import Denied,check,position,speaker,LAPS,MAX_MEMBERS
ROOT=Path.cwd()/'.orca-social'
import build
ENV={'PATH':os.environ['PATH'],'HOME':os.environ['HOME'],'COMPOSE_DISABLE_ENV_FILE':'1'}
if 'DOCKER_CONFIG' in os.environ: ENV['DOCKER_CONFIG']=os.environ['DOCKER_CONFIG']

def docker(*cmd,side='1',optional=False,timeout=25):
    p=sp.run(['docker',*cmd],env=dict(ENV,SOCIAL_SIDE=side),stdin=sp.DEVNULL,
             capture_output=True,text=True,timeout=timeout)
    if p.returncode:
        if optional and ('No such image' in p.stderr or 'No such object' in p.stderr): return None
        raise ValueError('Docker '+cmd[0]+' 失败，请检查本地引擎和插件')
    return p.stdout.strip()

def preflight():
    check(sys.version_info>=(3,10) and shutil.which('docker'),'需要 Python 3.10+ 和 Docker')
    check(not any(os.getenv(k) for k in ('DOCKER_HOST','DOCKER_CONTEXT','BUILDX_BUILDER','DOCKER_TLS_VERIFY')),
          '仅支持默认本地 Unix 引擎')
    endpoint=docker('context','inspect','--format','{{.Endpoints.docker.Host}}')
    check(endpoint.startswith('unix://'),'禁止远程引擎')
    engine=docker('version','--format','{{.Server.Os}}/{{.Server.Arch}}')
    check(engine in ('linux/arm64','linux/amd64'),'不支持该平台')
    version=docker('compose','version','--short').lstrip('v')
    check(tuple(map(int,version.split('.')[:2]))>=(2,24),'需要 Compose 2.24+')
    check(int(docker('info','--format','{{.MemTotal}}'))>=2*1024**3,'Docker 内存不足')
    print('本地引擎',engine,'Compose',version,'分身断网，无端口，无宿主挂载',flush=True)
    return engine

def receive(proc,timeout=115):
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout,selectors.EVENT_READ)
        check(sel.select(timeout),'分身响应超时')
    line=proc.stdout.readline(4097)
    check(line and len(line)<4097,'分身退出或协议异常')
    return json.loads(line)

def send(proc,value):
    proc.stdin.write((json.dumps(value)+'\n').encode())
    proc.stdin.flush()

@contextlib.contextmanager
def avatar(path,side,expected):
    name='social-'+uuid.uuid4().hex[:16]
    args=['compose','--env-file',os.devnull,'-p',name,'-f',str(path/'compose.yaml')]
    p=None
    try:
        docker(*args,'create','--pull','never','--no-build','avatar',side=side,timeout=55)
        cid=docker(*args,'ps','-a','-q','avatar',side=side)
        check(re.fullmatch('[0-9a-f]{12,64}',cid),'无法确认容器')
        info=json.loads(docker('inspect','--format','{{json .}}',cid))
        check(info['Config']['Labels']['com.docker.compose.project']==name,'项目冲突')
        check({x.split('=',1)[0] for x in info['Config']['Env']}==
              {'PATH','HOME','PI_SKIP_VERSION_CHECK','XDG_CACHE_HOME','SIDE','SOCIAL_EMULATED'},'拒绝额外环境注入')
        h=info['HostConfig']
        check(info['Image']==expected and info['Config']['User']=='10001:10001' and
              h['NetworkMode']=='none' and not info['Mounts'] and not h['Binds'] and
              not h['PortBindings'] and h['ReadonlyRootfs'] and not h['Privileged'] and
              not h['CapAdd'] and 'ALL' in h['CapDrop'] and h['RestartPolicy']['Name']=='no'
              and h['LogConfig']['Type']=='none' and any('no-new-privileges' in x for x in h['SecurityOpt']),
              '容器隔离不合格')
        p=sp.Popen(['docker','start','-ai',cid],env=ENV,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
        check(receive(p)==dict(kind='isolated',side=side),'隔离探针失败')
        yield p
    finally:
        # The unique project also covers a partial create with no known container ID.
        try:
            docker(*args,'down','--timeout','1',side=side,timeout=35)
        finally:
            close_client(p)

def simulate(path,identity,full,size):
    channel=Channel(size)
    answers=['选难度相近的材料，控制学习时长。','隔几天再测一次，比较记忆效果。',
             '请两组使用同一份测验。','记录每次复习和测试之间的间隔。']
    seen=set()
    total=size*LAPS
    for n in range(total if full else 1):
        seat=str(speaker(size,n)+1)
        result=answers[(n-1)%len(answers)]
        if n==0:result='怎样检验复习方法的效果？'
        if n==total-1:result='交换材料重复测试，检查结果是否稳定。'
        # One disposable avatar at a time, independent of the roster size.
        with avatar(path,seat,identity) as proc:
            text=channel.prompt()
            send(proc,{'text':text})
            check(receive(proc)==dict(kind='model',text=text,tools=0,isolated=True),'请求隔离失败')
            send(proc,{'kind':'answer','text':result})
            done=receive(proc)
            audit=done['audit']
            check(done['kind']=='done' and done['answer']==result and audit['requests']==1 and
                  audit['isolated'] and audit['tools']==0 and audit['session'] not in seen,'回答验收失败')
            channel.exchange(n,text,done['answer'])
            seen.add(audit['session'])
            print('模拟通过',n+1,'席位',seat,result,'独立会话，零工具',flush=True)

def save(name,data):
    with tempfile.NamedTemporaryFile(mode='w',dir=ROOT,delete=False) as f:
        json.dump(data,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,ROOT/name)

def state():
    path=ROOT/'state.json'
    check(path.is_file() and not path.is_symlink() and path.stat().st_size<16384,'状态缺失或异常')
    rec=json.loads(path.read_text(),object_pairs_hook=unique_fields)
    check(rec.get('format')==2 and rec.get('app')=='orca-social','请用独立新目录安装')
    return rec


def dispatch(a,arch):
    rec=state()
    old=rec['active']
    action=a.action
    if action=='uninstall':
        save('state.json',dict(rec,active=None,previous=None))
        print('实例已停用，保留轮次、维护 Skill 和本地镜像')
        return
    if action=='auth':
        print('本人按 Skill 的 references/gateway.md 独立授权，不向聊天提供密钥')
        return
    source=build.fingerprint(arch)
    meta=old
    if action in ('install','upgrade'):
        if action=='upgrade':check(old,'请先安装')
        if old and source!=old['source']:
            check(action=='upgrade' and old['platform']=='linux/'+arch,'不同版本或架构，请检查升级')
        if not old or source!=old['source']:
            meta=build.build(docker,arch,a.archives)
    elif action=='rollback':
        meta=rec['previous']
    check(meta,'没有可用版本')
    check(meta['source']==source and meta['platform']=='linux/'+arch,'请使用匹配版本 Skill 或 upgrade')
    check(re.fullmatch('orca-social-local:'+arch+'-[0-9a-f]{32}',meta['tag']),'镜像标签异常')
    image=json.loads(docker('image','inspect',meta['tag']))[0]
    check(image['Id']==meta['image'] and image['RootFS']['Layers']==meta['layers']
          and image['Os']+'/'+image['Architecture']==meta['platform'],'镜像冲突，已停止')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        build.compose(path,meta)
        if action in ('gateway','gateway-check'):
            import gateway
            gateway.run(sys.modules[__name__],path,meta['image'],action)
            return
        simulate(path,meta['image'],action=='demo',a.members or 3)
    if old!=meta:save('state.json',dict(rec,active=meta,previous=old))
    print(action,'OK',build.VERSION,'已停止临时容器',flush=True)


def run(a):
    os.umask(0o077)
    if a.members is not None:
        check(a.action=='demo','仅 demo 可指定人数')
        position(a.members,0)
    if a.action=='round-id':
        import secrets
        print(secrets.token_hex(16))
        return
    check(not ROOT.is_symlink(),'拒绝状态目录链接')
    if a.action=='uninstall' and not ROOT.exists():return
    arch=None
    if a.action!='uninstall':
        arch=preflight().split('/')[1]
        if a.emulate:
            check(arch=='arm64' and a.action not in ('gateway','gateway-check','upgrade'),'仅在 arm64 离线仿真 amd64')
            arch='amd64'
            ENV['SOCIAL_EMULATED']='1'
        if a.action in ('check','install','upgrade'):
            check(shutil.which('curl') and shutil.disk_usage(tempfile.gettempdir()).free>2*1024**3,
                  '需要 curl 和至少 2 GiB 临时空间')
            docker('buildx','version')
            build.fingerprint(arch)
            print('校验通过 linux/'+arch,build.VERSION,flush=True)
            if a.action=='check':return
    if not ROOT.exists():
        check(a.action=='install','请先安装')
        ROOT.mkdir(mode=0o700)
        save('state.json',dict(format=2,app='orca-social',active=None,previous=None))
    check(ROOT.is_dir() and ROOT.stat().st_uid==os.getuid() and not ROOT.stat().st_mode&0o077,'检查实例权限')
    fd=os.open(ROOT,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        dispatch(a,arch)
    finally:os.close(fd)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices='check install doctor demo auth round-id gateway-check gateway upgrade rollback uninstall'.split())
    p.add_argument('--members',type=int,help=f'离线演示人数 2–{MAX_MEMBERS}，默认三人')
    p.add_argument('--archives',help='可选，已下载的官方原始 tar.gz 所在目录')
    p.add_argument('--emulate',action='store_true',help='明确允许跨架构的本地模拟')
    try: run(p.parse_args())
    except (Exception,KeyboardInterrupt) as e:
        print('停止',str(e) if type(e)==Denied else '运行失败或超时',file=sys.stderr)
        sys.exit(1)
