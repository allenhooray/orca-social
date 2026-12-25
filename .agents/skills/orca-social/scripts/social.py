"""Local, one-shot maintenance for a verified project bundle. No agent or channel input."""
import argparse, contextlib, fcntl, hashlib, json, os, re, selectors, shutil
import subprocess as sp
import sys, tempfile, time, uuid
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from channel import Channel
from transport import unique_fields
from safety import Denied
ROOT=Path.cwd()/'.orca-social'
PINS=json.loads((HERE/'pins.json').read_text())
ENV={'PATH':os.environ['PATH'],'HOME':os.environ['HOME'],'COMPOSE_DISABLE_ENV_FILE':'1'}
if 'DOCKER_CONFIG' in os.environ: ENV['DOCKER_CONFIG']=os.environ['DOCKER_CONFIG']
def check(ok,reason):
    if not ok: raise ValueError(reason)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()

def docker(*cmd,side='a',optional=False,timeout=25):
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

def verify(path):
    check(path.is_dir() and not path.is_symlink(),'制品目录缺失或链接')
    listing=path/'manifest.json'
    check(listing.is_file() and not listing.is_symlink() and listing.stat().st_size<16384,'清单不可用')
    pin=digest(listing)
    check(pin in PINS,'清单未受信')
    files=json.loads(listing.read_text())
    check({x.name for x in path.iterdir()}==set(files)|{'manifest.json'},'制品文件集合异常')
    for name,expected in files.items():
        f=path/name
        check(re.fullmatch(r'[\w.-]+',name) and f.is_file() and not f.is_symlink() and
              f.stat().st_size==expected['bytes'] and digest(f)==expected['sha256'],'校验失败 '+name)
    return pin,json.loads((path/'lock.json').read_text())

def image(path,lock,load=False):
    tag=lock['tag']
    raw=docker('image','inspect',tag,optional=True)
    if raw is None and load:
        docker('image','load','-i',str(path/'image.tar'),timeout=240)
        raw=docker('image','inspect',tag)
        print('离线镜像已导入',flush=True)
    check(raw,'镜像缺失，使用原包重新安装')
    m=json.loads(raw)[0]
    check(m['Id'] in (lock['image'],lock['config']) and m['RootFS']['Layers']==lock['layers'] and
          m['Os']+'/'+m['Architecture']==lock['platform'],'镜像冲突，未覆盖')
    return m['Id']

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
    # A fresh project name and a known container ID limit cleanup to this invocation.
    docker(*args,'create','--pull','never','--no-build','avatar',side=side,timeout=55)
    cid=docker(*args,'ps','-a','-q','avatar',side=side)
    check(re.fullmatch('[0-9a-f]{12,64}',cid),'无法确认容器')
    info=json.loads(docker('inspect',cid))[0]
    check(info['Config']['Labels']['com.docker.compose.project']==name,'项目冲突')
    p=None
    try:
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
        docker('rm','-f',cid)
        if p:
            p.wait(timeout=10)
            p.stdin.close()
            p.stdout.close()

def simulate(path,identity,full,cfg):
    channel=Channel(cfg)
    answers=['怎样检验复习方法的效果？','选难度相近的材料，控制学习时长。','隔几天再测一次，比较记忆效果。','交换材料重复测试，检查结果是否稳定。']
    seen=set()
    with contextlib.ExitStack() as stack:
        actors=[stack.enter_context(avatar(path,s,identity)) for s in ('ab' if full else 'a')]
        for n,result in enumerate(answers if full else answers[:1]):
            proc=actors[n%2]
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
            print('模拟通过',n+1,'独立会话，零工具',flush=True)

def save(name,data):
    with tempfile.NamedTemporaryFile(mode='w',dir=ROOT,delete=False) as f:
        json.dump(data,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,ROOT/name)

def state():
    path=ROOT/'state.json'
    check(not path.is_symlink(),'状态链接异常')
    rec=json.loads(path.read_text())
    check(rec.get('format')==1 and rec.get('app')=='orca-social','未知状态')
    for k in ('active','previous'):
        check(rec[k] is None or rec[k] in PINS,'未知版本')
    return rec

def profile():
    f=ROOT/'identity.json'
    check(f.is_file() and not f.is_symlink() and f.stat().st_size<=4096 and f.stat().st_mode&0o077==0,'身份文件权限需为 600')
    check(f.stat().st_uid==os.getuid() and f.stat().st_mode&0o777==0o600,'身份文件权限需为 600')
    cfg=json.loads(f.read_text(),object_pairs_hook=unique_fields)
    check(set(cfg)=={'alias','bot','peer','guild','channel','model','enabled'} and cfg['enabled'] is False,'禁止附加字段或启用发送')
    check(re.fullmatch('[a-z][a-z0-9-]{0,31}',cfg['alias']) and cfg['model'] in
          ('','codex/gpt-6.2-sol','codex/gpt-6-luna'),'身份或模型无效')
    ids=[cfg[k] for k in ('bot','peer','guild','channel')]
    if any(ids):
        check(len(set(ids))==4 and all(re.fullmatch('[0-9]{17,20}',x) for x in ids) and cfg['model'],'请补齐独立身份')
    print('身份结构已核对，未登录、未启用收发' if any(ids) else '模拟身份，未启用收发')

    return cfg

def run(a):
    os.umask(0o077)
    action=a.action
    if action=='uninstall' and not ROOT.exists(): return
    if action=='round-id':
        import secrets
        print(secrets.token_hex(16))
        return
    platform=preflight() if action!='uninstall' else None
    if a.emulate: ENV['SOCIAL_EMULATED']='1'
    src=Path(a.bundle)
    if action in ('check','install','upgrade'):
        pin,meta=verify(src)
        check(meta['platform']==platform or (a.emulate and action!='upgrade'),'架构不匹配')
        check(shutil.disk_usage(Path.cwd()).free>1024**3,'预留至少 1 GiB 工作空间')
        print('校验通过',meta['platform'],meta['version'],'目标',ROOT.name,flush=True)
        if action=='check': return
    check(not ROOT.is_symlink(),'拒绝符号链接')
    if not ROOT.exists():
        check(action=='install','请先安装')
        ROOT.mkdir(mode=0o700)
        save('state.json',dict(format=1,app='orca-social',active=None,previous=None))
        save('identity.json',dict(alias=a.alias,bot='',peer='',guild='',channel='',model='',enabled=False))
    check(ROOT.is_dir() and ROOT.stat().st_uid==os.getuid() and not ROOT.stat().st_mode&0o077,'检查实例权限')
    with contextlib.ExitStack() as stack:
        fd=os.open(ROOT,os.O_RDONLY)
        stack.callback(os.close,fd)
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rec=state()
        old=rec['active']
        if action=='uninstall':
            save('state.json',dict(rec,active=None,previous=None))
            for item in {old,rec['previous']}-{None}:
                path=ROOT/item
                if path.is_dir() and not path.is_symlink() and verify(path)[0]==item: shutil.rmtree(path)
            print('已卸载实例，保留身份、数据、共享镜像及项目维护 Skill')
            return
        cfg=profile()
        if action=='auth':
            print('由本人独立配置本机 Magpie 和系统钥匙串。请阅读快速指南，不向聊天提供密钥。')
            return
        if action=='rollback':
            pin=rec['previous']
            check(pin,'没有兼容的前版')
        elif action in ('doctor','demo','gateway','gateway-check'):
            pin=old
            check(pin,'实例未安装')
        if action=='install': check(not old or old==pin,'已安装其他版本，请使用 upgrade')
        if action=='upgrade':
            check(old,'尚未安装')
            check(PINS[pin][0]==PINS[old][0],'禁止跨架构切换')
            def rank(key):
                base,_,rc=PINS[key][1].partition('-rc')
                return (*map(int,base.split('.')),not rc,int(rc or 0))
            check(pin==old or rank(pin)>rank(old),'请检查升级方向')
        path=ROOT/pin
        fresh=False
        if not path.exists():
            check(action in ('install','upgrade'),'制品缺失')
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage=Path(tmp)/'new'
                shutil.copytree(src,stage,symlinks=True)
                check(verify(stage)[0]==pin,'暂存校验失败')
                stage.rename(path)
                fresh=True
        try:
            actual,meta=verify(path)
            check(actual==pin and meta['state']==1 and meta['protocol']==1,'不兼容')
            check(meta['platform']==platform or a.emulate,'架构不匹配')
            img=image(path,meta,action in ('install','upgrade','rollback'))
            if action in ('gateway','gateway-check'):
                check(meta['version']=='3.1.0' and not a.emulate,'仅支持当前原生版本')
                for name,sha in json.loads((path/'host.json').read_text()).items():
                    file=HERE/name
                    check(not file.is_symlink() and digest(file)==sha,'宿主组件不匹配')
                import gateway
                gateway.run(sys.modules[__name__],cfg,path,img,action)
                return
            simulate(path,img,action=='demo',cfg)
            if pin!=old:
                save('state.json',dict(rec,active=pin,previous=old))
            print(action,'OK',meta['version'],'已停止临时容器',flush=True)
        except BaseException:
            if fresh and old!=pin: shutil.rmtree(path)
            if old and old!=pin: print('候选未生效，保留原版',flush=True)
            raise

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices='check install doctor demo auth round-id gateway-check gateway upgrade rollback uninstall'.split())
    p.add_argument('--bundle',default='release')
    p.add_argument('--alias',default='local',type=lambda s:s if re.fullmatch('[a-z][a-z0-9-]{0,31}',s) else p.error('无效别名'))
    p.add_argument('--emulate',action='store_true',help='明确允许跨架构的本地模拟')
    try: run(p.parse_args())
    except (Exception,KeyboardInterrupt) as e:
        print('停止',str(e) if type(e) in (ValueError,Denied) else type(e).__name__,file=sys.stderr)
        sys.exit(1)
