"""Post-signing acceptance. All packages and harnesses are copied to a disposable macOS sandbox."""
import contextlib
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
import zipfile

HERE=Path(__file__).resolve().parent
SCRIPT='.agents/skills/orca-social/scripts/social.py'
ANSWER=['怎样检验间隔复习的效果？','对比同等学习时间下的两组材料。',
        '一周后用相同难度的试题进行复测。','交换两组材料再测试一次。']
NAMES=('first','second')
IDS=('1'*18,'2'*18)
GUILD='3'*18
CHANNEL='4'*18
MODELS=('codex/gpt-6.2-sol','codex/gpt-6-luna')
RUN=secrets.token_hex(16)
BASE='/api/v10/channels/'+CHANNEL
PY=[sys.executable,'-I','-B']

def profile(i):
    return dict(alias=NAMES[i],bot=IDS[i],peer=IDS[1-i],guild=GUILD,channel=CHANNEL,
                enabled=False,model=MODELS[i])

def config(i):
    return dict(online=True,role=('start','reply')[i],round=RUN,dns='doh',channel_name='study',
                bot_name=NAMES[i],peer_name=NAMES[1-i])

def author(i):return dict(bot=True,username=NAMES[i],id=IDS[i])

def command(project,*args,error=None,env=None):
    r=sp.run([*PY,SCRIPT,*args],cwd=project,capture_output=True,timeout=320,text=True,env=env)
    if error:
        assert r.returncode!=0 and error in r.stderr,(args[0],r.stderr)
    else:assert not r.returncode,(args[0],r.stderr)
    print('PASS',project.name,args[0],error or 'OK',flush=True)
    return r.stdout

def prepare(project,i):
    with zipfile.ZipFile(HERE/'arm64.zip') as z:z.extractall(project)
    command(project,'install')
    state=project/'.orca-social'
    command(project,'gateway',error='gateway.json')
    path=state/'gateway.json'
    path.write_text(json.dumps(config(i)))
    command(project,'gateway-check',error='需要完整独立身份')
    (state/'identity.json').write_text(json.dumps(profile(i)))
    for bad in [dict(online=False),dict(url='http://localhost'),dict(round='../'),dict(role='other')]:
        path.write_text(json.dumps({**config(i),**bad}))
        command(project,'gateway-check',error='配置格式错误')
    path.write_text(json.dumps(config(i)))
    command(project,'gateway-check')
    command(project,'gateway',error='交互终端')
    assert not list(state.glob('once-*'))

class Endpoint(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def respond(self,obj):
        buf=json.dumps(obj).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(buf)))
        self.end_headers()
        self.wfile.write(buf)
    def who(self):return NAMES.index(self.headers['Authorization'].removeprefix('Bot fixture-'))
    def do_GET(self):
        if self.path=='/api/v10/gateway':
            assert not self.headers.get('Authorization')
            return self.respond(dict(url='wss://gateway.discord.gg'))
        i=self.who()
        if self.path=='/api/v10/users/@me':return self.respond(author(i))
        assert self.path==BASE
        self.respond(dict(type=0,id=CHANNEL,guild_id=GUILD,name='study'))
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        slot=len(posts)
        i=slot%2
        assert slot<4
        if self.path=='/v1/responses':
            assert not self.headers.get('Authorization') and len(models)==slot
            assert payload==safety.build(MODELS[i],slot,ANSWER[slot-1] if slot else '')
            assert not any(k in str(payload) for k in (*IDS,GUILD,CHANNEL,RUN,'fixture-','P1Q_','@'))
            models.append(payload['model'])
            return self.respond(dict(status='completed',model=MODELS[i],
                    output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=ANSWER[slot])])]))
        assert self.path==BASE+'/messages' and self.who()==i and len(models)==slot+1
        parent=posts[-1]['id'] if posts else None
        assert payload==safety.payload({**profile(i),**config(i)},slot,ANSWER[slot],parent)
        mid=str((int(time.time()*1000)-1420070400000)<<22)
        msg=dict(id=mid,channel_id=CHANNEL,guild_id=GUILD,author=author(i),type=19 if slot else 0,
                 content=payload['content'],mentions=[author(1-i)],attachments=[],embeds=[],
                 message_reference=payload.get('message_reference',{}))
        if i:msg['nonce']=payload['nonce']
        posts.append(msg)
        stamps.append(time.monotonic())
        if fault:
            self.close_connection=True
            return
        streams[1-i].put(msg)
        return self.respond(msg)

def ws_server(ws):
    assert ws.request.path=='/?v=10&encoding=json'
    def send(op,d,**kw):ws.send(json.dumps(dict(op=op,d=d,**kw)))
    send(10,{'heartbeat_interval':2500})
    hello=json.loads(ws.recv(timeout=10))
    assert hello['op']==2 and hello['d']['intents']==512
    who=NAMES.index(hello['d']['token'].removeprefix('fixture-'))
    send(0,dict(user=author(who)),s=1,t='READY')
    # Out-of-scope event with the expected author must never reach the model.
    send(0,dict(author=author(1-who),guild_id=GUILD,channel_id='5'*18),s=2,t='MESSAGE_CREATE')
    seq=2
    try:
        while True:
            try:
                beat=json.loads(ws.recv(timeout=.1))
                assert beat['op']==1
                send(11,None)
                beats.add(who)
            except TimeoutError:pass
            if not streams[who].empty():
                seq+=1
                send(0,streams[who].get(),s=seq,t='MESSAGE_CREATE')
    except ConnectionClosed:
        disconnected.add(who)

def rejects(fn,*args,**kw):
    try:fn(*args,**kw)
    except (ValueError,KeyError,TypeError):return
    raise AssertionError('accepted invalid input')

def negative():
    import gateway,transport
    cfg={**config(1),**profile(1)}
    msg=posts[0]
    for patch in (dict(content='<@'+IDS[1]+'> 无关消息'),dict(author=author(1)),dict(channel_id='0'*18),
                  dict(mentions=[author(1),author(0)]),dict(attachments=[1]),dict(guild_id='0'*18),
                  dict(message_reference=dict(message_id=msg['id'])),dict(mention_everyone=True)):
        rejects(safety.inspect_message,cfg,0,None,{**msg,**patch},0)
    for text in ('密码不能公开','https://example.org','@其他人','长'*47):rejects(safety.plain,text)
    rejects(safety.mine,cfg,4)
    rejects(safety.payload,cfg,0,ANSWER[0],None)
    rejects(safety.validate,dict(model='other'),MODELS[0])
    rejects(safety.validate,dict(model=MODELS[0],status='completed',output=[dict(type='function_call')]),MODELS[0])
    for ip in ('127.0.0.1','192.168.1.1','198.18.1.1','169.254.169.254','::1'):rejects(transport.public,ip)
    rejects(transport._https,'discord.com','127.0.0.1',BASE+'/messages',200,auth='fiction',channel=CHANNEL)
    rejects(transport._https,'other','127.0.0.1',BASE,200,auth='fiction',channel=CHANNEL)
    b=gateway.Brokers()
    b.deadline=0
    rejects(b.gate)
    assert len(posts)==4 and len(models)==4 and len({x['id'] for x in posts})==4
    assert all(b-a>=1.9 for a,b in zip(stamps,stamps[1:]))
    assert disconnected==beats=={0,1}
    print('PASS rejection tests, bounded sequence, rate, heartbeat and disconnect',flush=True)

def dual():
    global streams,models,posts,stamps,disconnected,beats,safety,ConnectionClosed,RUN,fault
    fault=False
    projects=[HERE/n for n in NAMES]
    for i,p in enumerate(projects):prepare(p,i)
    sys.path.insert(0,str((projects[0]/SCRIPT).parent))
    import discord_host,safety
    discord_host.vendor()
    from websockets.sync.server import serve
    from websockets.exceptions import ConnectionClosed
    streams=[queue.Queue(),queue.Queue()]
    models,posts,stamps,disconnected,beats=[],[],[],set(),set()
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Endpoint) as api,serve(
            ws_server,'127.0.0.1',0,compression=None,close_timeout=1) as ws,contextlib.ExitStack() as stack:
        for service in (api,ws):
            threading.Thread(target=service.serve_forever,daemon=True).start()
            stack.callback(service.shutdown)
        args=[*PY,str(HERE/'fixture.py'),str(api.server_port),str(ws.socket.getsockname()[1])]
        procs=[]
        for i in (1,0):
            p=projects[i]
            env=dict(os.environ,HOME=str(p.parent/('home-'+p.name)))
            Path(env['HOME']).mkdir()
            proc=stack.enter_context(sp.Popen([*args,p.name],cwd=p,env=env,stdout=sp.PIPE,text=True))
            procs.append(proc)
            stack.callback(lambda child:child.terminate() if child.poll() is None else None,proc)
            for line in proc.stdout:
                if line.startswith('READY'):break
            else:raise AssertionError('not ready')
            if i==1:command(p,'gateway-check',error='BlockingIOError')
        for proc in procs:
            text=proc.communicate(timeout=245)[0]
            assert proc.returncode==0 and text.count('独立会话，零工具')==2 and '已断开' in text,text
        for p in projects:
            command(p,'gateway-check',error='本轮已使用')
            book=p/'.orca-social'/('once-'+RUN)
            assert json.loads((book/'complete').read_text())==dict(confirmed=4,local=2)
            assert len(list(book.glob('intent-*')))==2 and len(list(book.glob('receipt-*')))==4
            assert not any('fixture-' in f.read_text() or '学习' in f.read_text() for f in book.iterdir())
        negative()
        fault=True
        RUN=secrets.token_hex(16)
        posts.clear()
        models.clear()
        disconnected.clear()
        p=projects[0]
        (p/'.orca-social/gateway.json').write_text(json.dumps(config(0)))
        failure=sp.run([*args,p.name],cwd=p,capture_output=True,text=True,timeout=120)
        assert failure.returncode and 'discord-unavailable' in failure.stderr and 'READY' in failure.stdout
        assert len(posts)==len(models)==1 and disconnected=={0}
        book=p/'.orca-social'/('once-'+RUN)
        assert (book/'intent-0').exists() and not (book/'receipt-0').exists()
        command(p,'gateway-check',error='本轮已使用')
        assert len(posts)==1
        print('PASS lost receipt: one mock POST, no replay or later turn, stream closed')
    print('PASS two projects, four real isolated Orca + Pi sessions, mock HTTP and WebSocket only',flush=True)

def lifecycle():
    sys.path.insert(0,str(HERE))
    from audit import inspect,scan
    with zipfile.ZipFile(HERE/'skill.zip') as z:
        files={k:z.read(k) for k in z.namelist()}
        assert len(files)==13
        with zipfile.ZipFile(io.BytesIO(next(v for k,v in files.items() if k.endswith('.whl')))) as wheel:
            for k in wheel.namelist():scan(io.BytesIO(wheel.read(k)))
    for arch in ('arm64','amd64'):
        root=HERE/arch
        with zipfile.ZipFile(HERE/(arch+'.zip')) as z:
            assert {k:z.read(k) for k in z.namelist() if k.startswith('.agents/')}==files
            z.extractall(root)
        inspect(root)
        cfg=json.loads((root/'release/lock.json').read_text())
        assert cfg['platform']=='linux/'+arch and cfg['version']=='3.1.0'
        assert '目录' in (root/'QUICKSTART.md').read_text()
        opts=['--emulate'] if arch=='amd64' else []
        command(root,'check',*opts)
        if arch=='amd64':
            command(root,'check',error='架构不匹配')
            command(root,'install',*opts)
            assert command(root,'demo',*opts).count('独立会话，零工具')==4
            command(root,'uninstall')
    project=HERE/'standalone'
    with zipfile.ZipFile(HERE/'skill.zip') as z:z.extractall(project)
    # Reconstruct the legacy release from the exact, unchanged image and pinned metadata.
    prior=project/'release'
    shutil.copytree(HERE/'arm64/release',prior)
    (prior/'host.json').unlink()
    for name in ('lock.json','NOTICE.md'):shutil.copyfile(HERE/name,prior/name)
    files={f.name:dict(bytes=f.stat().st_size,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
           for f in prior.iterdir() if f.name!='manifest.json'}
    (prior/'manifest.json').write_text(json.dumps(files,sort_keys=True,indent=2)+'\n')
    command(project,'install')
    state=project/'.orca-social'
    marker=state/'marker'
    marker.write_text('sample')
    active=state/'state.json'
    old=active.read_bytes()
    identity=(state/'identity.json').read_bytes()
    command(project,'install')
    assert old==active.read_bytes()
    new=HERE/'arm64/release'
    candidate=['upgrade','--bundle',str(new)]
    part=new/'host.json'
    data=part.read_bytes()
    part.write_bytes(data+b'X')
    command(project,*candidate,error='校验失败')
    part.write_bytes(data)
    shim=HERE/'fault'
    shim.mkdir()
    (shim/'docker').write_text('#!/bin/sh\nif [ "$1" = start ]; then exit 19; fi\nexec "'+shutil.which('docker')+'" "$@"\n')
    (shim/'docker').chmod(0o700)
    command(project,*candidate,error='分身退出',env=dict(os.environ,PATH=str(shim)+':'+os.environ['PATH']))
    assert old==active.read_bytes()
    command(project,'doctor')
    command(project,*candidate)
    assert json.loads(active.read_text())['active']==hashlib.sha256((new/'manifest.json').read_bytes()).hexdigest()
    command(project,'rollback')
    assert json.loads(active.read_text())['active']==json.loads(old)['active']
    command(project,'gateway-check',error='仅支持当前原生版本')
    command(project,'uninstall')
    command(project,'uninstall')
    assert marker.read_text()=='sample' and (state/'identity.json').read_bytes()==identity
    print('PASS lifecycle, signed artifacts, layer scans and architecture checks')

def sandbox(mode):
    sys.path.insert(0,str(HERE))
    from verify import verify,DIST,BASE as source
    verify()
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='social-dual-') as tmp:
        root=Path(tmp)
        for f in ('fixture.py','test_v31.py'):shutil.copyfile(HERE/f,root/f)
        for arch in ('arm64','amd64'):
            shutil.copyfile(DIST/f'orca-social-3.1.0-linux-{arch}.zip',root/(arch+'.zip'))
        shutil.copyfile(DIST/'orca-social-skill.zip',root/'skill.zip')
        shutil.copyfile(source/'locks/arm64.json',root/'lock.json')
        shutil.copyfile(source/'NOTICE.md',root/'NOTICE.md')
        shutil.copyfile(source/'audit.py',root/'audit.py')
        sock=Path('/var/run/docker.sock').resolve()
        assert sock.is_socket()
        rules=f'''(version 1)(allow default)
        (deny network-outbound (remote ip "*:*"))
        (allow network-outbound (remote ip "localhost:*"))
        (deny file-read* file-write* (subpath "{Path.home()}"))
        (allow file-read* (literal "{sock}"))'''
        (root/'docker/cli-plugins').mkdir(parents=True)
        (root/'docker/cli-plugins/docker-compose').symlink_to('/Applications/Docker.app/Contents/Resources/cli-plugins/docker-compose')
        env=dict(HOME=tmp,TMPDIR=tmp,DOCKER_CONFIG=str(root/'docker'),
                 PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
        sp.run(['/usr/bin/sandbox-exec','-p',rules,*PY,'test_v31.py','--inner',mode],
               env=env,cwd=tmp,stdin=sp.DEVNULL,check=True,timeout=900)

if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='--inner':
        if sys.argv[2]=='dual':dual()
        else:lifecycle()
    else:sandbox(sys.argv[1])
