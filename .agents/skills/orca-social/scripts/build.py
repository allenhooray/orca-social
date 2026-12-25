"""Local source build. No private repository, release package or registry login."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from safety import check

HERE=Path(__file__).resolve().parent
VERSION='5.0.0'
RUNTIME=['Dockerfile','avatar.cjs','entry.cjs','model.cjs','stream.cjs','wire.cjs']
PINS=json.loads((HERE/'pins.json').read_text())

def services(lock):
    # JSON is Compose syntax. Only variable names enter the file. No bind mounts or local builds.
    result={}
    for name,modules,fields in [
        ('channel',['discord','memory','channel'],
         'SOCIAL_CHANNEL SOCIAL_MARKER SOCIAL_ROUND DISCORD_BOT_ID DISCORD_PEER_ID DISCORD_TOKEN '
         'DISCORD_GUILD_ID DISCORD_CHANNEL_ID DISCORD_CHANNEL_NAME DISCORD_BOT_NAME DISCORD_PEER_NAME '
         'DISCORD_IP DISCORD_WS_IP'),
        ('model',['model'],'LLM_API_URL LLM_API_KEY LLM_MODEL LLM_IP')]:
        src='\n'.join((HERE/'services'/(mod+'.cjs')).read_text() for mod in ['common','transport',*modules])
        result[name]={'image':lock['tag'],'platform':lock['platform'],'pull_policy':'never',
            'command':['node','-e',src.replace('$','$$')],'environment':['SOCIAL_ROLE',*fields.split()],
            'network_mode':'${SOCIAL_NETWORK:-none}','user':'10001:10001','init':True,'read_only':True,'stdin_open':True,
            'restart':'no','cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],
            'pids_limit':48,'mem_limit':'192m','cpus':1,'logging':{'driver':'none'}}
    result['memory']=dict(result['channel'],environment=['SOCIAL_ROLE','SOCIAL_CHANNEL'])
    return {'services':result}


def sha(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        while chunk:=f.read(1048576):h.update(chunk)
    return h.hexdigest()


def fingerprint(arch):
    files=['pins.json','compose.yaml','build.py','social.py','safety.py','transport.py',
           'adapters.py','brokers.py','gateway.py','channel.py']
    files+=['runtime/'+n for n in RUNTIME]
    files+=['services/'+n+'.cjs' for n in ['common','channel','transport','model','memory','discord']]
    for name in files:
        p=HERE/name
        check(p.is_file() and not p.is_symlink() and not p.parent.is_symlink(),'Skill 文件缺失或链接')
    return hashlib.sha256((arch+''.join(sha(HERE/f) for f in files)).encode()).hexdigest()


def fetch(url,file):
    """Bound connection count and verify the assembled bytes before passing anything to Docker."""
    def curl(*args):
        for attempt in range(4):
            if attempt:time.sleep(attempt*2)
            r=subprocess.run(['curl','-qfsSL','--proto','=https','--proto-redir','=https',
                              '--connect-timeout','25','--speed-limit','1024','--speed-time','30','--max-time','180',*args,url],
                             env={'PATH':os.environ['PATH']},
                             stdin=subprocess.DEVNULL,capture_output=True,timeout=200)
            if not r.returncode:return r.stdout
            if r.returncode in (51,60,63):break
        check(False,'下载失败，请检查 GitHub Releases 连接或预下载官方归档')
    headers=curl('-I').lower().split(b'http/')[-1]
    size=re.search(rb'content-length:\s*(\d+)',headers)
    if not size or b'accept-ranges: bytes' not in headers:
        curl('--max-filesize',str(200*1024**2),'-o',str(file))
        return
    length=int(size[1])
    check(0<length<200*1024**2,'归档长度错误')
    chunk=4*1024**2
    def part(start):
        end=min(length,start+chunk)
        data=curl('--max-filesize',str(end-start),'--range',f'{start}-{end-1}')
        check(len(data)==end-start,'归档分段长度异常')
        return data
    with ThreadPoolExecutor(max_workers=3) as pool,file.open('xb') as out:
        for data in pool.map(part,range(0,length,chunk)):out.write(data)


def download(pin,file,archives):
    name=pin['url'].split('/')[-1]
    if archives:
        src=Path(archives)/name
        check(src.is_file() and not src.is_symlink(),'缺少指定的官方原始归档')
        shutil.copyfile(src,file)
    else:
        check(pin['url'].startswith(('https://github.com/stablyai/orca/releases/download/',
                                     'https://github.com/earendil-works/pi/releases/download/')),'来源异常')
        fetch(pin['url'],file)
    check(sha(file)==pin['sha256'],'官方归档校验失败，未构建')
    print('SHA-256 通过',name,flush=True)


def build(docker,arch,archives):
    pins=PINS[arch]
    tag='orca-social-local:'+arch+'-'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        context=Path(tmp)/'context'
        context.mkdir()
        for name in RUNTIME:shutil.copyfile(HERE/'runtime'/name,context/name)
        print('准备官方依赖',arch,flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks=[pool.submit(download,pins[n],context/(n+'.tgz'),archives) for n in ('pi','orca')]
            for task in tasks:task.result()
        check({p.name for p in context.iterdir()}==set(RUNTIME)|{'orca.tgz','pi.tgz'},'构建上下文异常')
        iid=Path(tmp)/'iid'
        docker('build','--platform','linux/'+arch,'--network=none','--provenance=false','--load',
               '--build-arg','BASE='+pins['debian'],'--build-arg','SOURCE_DATE_EPOCH=1704067200',
               '--iidfile',str(iid),'-t',tag,str(context),timeout=600)
        info=json.loads(docker('image','inspect',tag))[0]
        check(iid.read_text().strip() in (info['Id'],info.get('Descriptor',{}).get('digest'))
              and info['Os']=='linux' and info['Architecture']==arch,'构建身份异常')
        return dict(tag=tag,platform='linux/'+arch,image=info['Id'],layers=info['RootFS']['Layers'],
                    version=VERSION,source=fingerprint(arch))


def compose(path,meta):
    arch=meta['platform'].split('/')[1]
    check(re.fullmatch('orca-social-local:'+arch+'-[a-f0-9]{32}',meta['tag']),'本地标签异常')
    template=(HERE/'compose.yaml').read_text()
    (path/'compose.yaml').write_text(template.replace('@ARCH@',arch).replace('@IMAGE@',meta['tag']))
    (path/'services.json').write_text(json.dumps(services(meta)))
