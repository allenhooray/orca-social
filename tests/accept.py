"""Isolated source checks. No production credentials or production network paths."""
import contextlib, json, os, secrets, subprocess as sp, sys, tempfile
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
S=Path('.agents/skills/orca-social/scripts')
ROOT=Path('.orca-social')
SAFE={k:os.environ[k] for k in ('PATH','HOME')}
ARCH=sys.argv[1]
assert ARCH in ('arm64','amd64')
EMU=['--emulate'] if ARCH=='amd64' and os.uname().machine in ('aarch64','arm64') else []
BASE=sys.argv[2]
values=dict(SOCIAL_ROUND=secrets.token_hex(16),SOCIAL_CHANNEL='discord',
    LLM_API_URL='https://fixture.invalid/v1/chat/completions',LLM_API_KEY=secrets.token_hex(24),
    LLM_MODEL='mock-only',DISCORD_TOKEN=secrets.token_hex(25),DISCORD_BOT_ID='1'*18,
    DISCORD_MEMBERS=','.join(str(i)*18+':bot'+str(i) for i in (1,2,5,6,7,8)),DISCORD_GUILD_ID='3'*18,DISCORD_CHANNEL_ID='4'*18,
    DISCORD_CHANNEL_NAME='study')
def safe(data):
    for k in ['LLM_API_KEY','DISCORD_TOKEN']:
        assert values[k].encode() not in data

def cli(*args,error=False,env=None):
    r=sp.run([sys.executable,'-I','-B',str(S/'social.py'),*args,*EMU],env=env or SAFE,
             capture_output=True,timeout=800)
    safe(r.stdout+r.stderr)
    assert bool(r.returncode)==error,(args[0],r.stderr.decode()[:80])
    print('PASS',args[0],'rejected' if error else 'ok',flush=True)
    return r.stdout

def endpoint_test(kind,seat,fault='',size=3):
    import gateway,transport,social,safety,brokers
    # Use actual shipped scripts and Docker policies. Add loopback TLS fixtures ONLY to a test
    # copy of the Compose command, after normal verification. No production bypass switch.
    plan=json.loads((path/'services.json').read_text())
    fixture=(HERE/'fixture.cjs').read_text().replace('$','$$')
    for name,service in plan['services'].items():
        code=service['command'][2]
        assert code.count('run().then(')==1
        service['command'][2]=code.replace('run().then(',fixture+'\nfixture().then(run).then(')
    f=Path('fixture')
    f.mkdir(exist_ok=True)
    (f/'services.json').write_text(json.dumps(plan))
    (f/'compose.yaml').write_bytes((path/'compose.yaml').read_bytes())
    info={**values,'SOCIAL_CHANNEL':kind,'SOCIAL_ROUND':secrets.token_hex(16)}
    if kind=='memory':
        info={k:v for k,v in info.items() if not k.startswith('DISCORD_')}
        info.update(SOCIAL_SIZE=str(size),SOCIAL_SEAT=str(seat))
    else:
        members=values['DISCORD_MEMBERS'].split(',')[:size]
        info.update(DISCORD_MEMBERS=','.join(members),DISCORD_BOT_ID=members[seat-1].split(':')[0])
    cfg=gateway.configuration(info)
    cfg['offline']=True
    with patch.object(transport,'address',return_value='127.0.0.2'):
        cfg['channel'].update(cfg['adapter'].runtime(cfg))
    cfg['model']['LLM_IP']='127.0.0.2'
    context=sp.check_output(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout','/dev/stdout',
        '-out','/dev/stdout','-subj','/CN=fixture.invalid','-addext',
        'subjectAltName=DNS:fixture.invalid,DNS:discord.com,DNS:gateway.discord.gg'],stderr=sp.DEVNULL).decode()
    key,cert=context.split('-----BEGIN CERTIFICATE-----')
    orig=brokers.service
    @contextlib.contextmanager
    def service(*args):
        with orig(*args) as proc:
            social.send(proc,dict(key=key,cert='-----BEGIN CERTIFICATE-----'+cert,fault=fault))
            yield proc
    book=ROOT/('once-'+info['SOCIAL_ROUND'])
    with patch.object(brokers,'service',service):
        try: gateway.exchange(social,cfg,f,image)
        except safety.Denied as exc:
            assert str(exc)=='分身退出或协议异常',str(exc)
            assert fault and not (book/'complete').exists()
            if fault in ('tools','lost'):
                assert (book/'model-0').exists() and not (book/'receipt-0').exists()
                assert (book/'intent-0').exists()==(fault=='lost')
            else:
                assert not list(book.glob('model-*'))
                if fault=='parent':assert (book/'receipt-0').exists()
                assert not (book/'receipt-1').exists()
        else:
            assert not fault and (book/'complete').exists() and len(list(book.glob('receipt-*')))==size*2
            assert json.loads((book/'complete').read_text())==dict(confirmed=size*2,local=2)
            assert {p.name for p in book.glob('intent-*')}=={'intent-'+str(i) for i in (seat-1,seat-1+size)}
    for record in book.iterdir():safe(record.read_bytes())
    try:gateway.reserve(ROOT,cfg)
    except safety.Denied:pass
    else:raise AssertionError('replay')
    print('PASS',kind,size,seat,fault or 'complete','ledger replay blocked',flush=True)

if __name__=='__main__':
    import shutil
    os.umask(0o077)
    archives=Path(BASE).resolve()
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,SAFE,clear=True):
        os.chdir(tmp)
        shutil.copytree(HERE.parent/S.parent,S.parent)
        sys.path.insert(0,str(S.absolute()))
        import social,gateway,transport,safety,build
        cli('check')
        # Digest mismatch must be rejected before Docker build is reached.
        bad=Path('invalid')
        bad.mkdir()
        for pin in ('pi','orca'):
            (bad/build.PINS[ARCH][pin]['url'].split('/')[-1]).write_bytes(b'broken')
        try:build.build(lambda *a,**kw:sys.exit('unexpected build'),ARCH,bad)
        except safety.Denied:pass
        else:raise AssertionError('corrupted input')
        print('PASS tampered archives rejected before build',flush=True)
        cli('install','--archives',str(archives))
        cli('doctor')
        assert cli('demo').count('独立会话，零工具'.encode())==6
        assert cli('demo','--members','2').count('独立会话，零工具'.encode())==4
        cli('demo','--members','1',error=True)
        cli('demo','--members',str(safety.MAX_MEMBERS+1),error=True)
        meta=social.state()['active']
        image=meta['image']
        path=Path('verified')
        path.mkdir()
        build.compose(path,meta)
        if not EMU:
            cli('gateway-check',env={**SAFE,**values})
            cli('gateway',env={**SAFE,**values},error=True)
            for k,v in [('SOCIAL_CHANNEL','other'),('LLM_API_KEY',''),('DISCORD_TOKEN',''),
                        ('LLM_API_URL','http://localhost'),('LLM_API_URL','https://127.0.0.1/chat/completions'),
                        ('DISCORD_BOT_ID','9'*18),('SOCIAL_ROUND','bad')]:
                try:gateway.configuration({**values,k:v})
                except safety.Denied:pass
                else:raise AssertionError(k)
            for address in ('127.0.0.1','10.0.0.1','198.18.0.5','169.254.169.254','::1'):
                try:transport.public(address)
                except safety.Denied:pass
                else:raise AssertionError('nonpublic')
            print('PASS 7 negative config, 5 blocked IP')
            endpoint_test('discord',1)
            endpoint_test('discord',3)
            endpoint_test('discord',2,size=2)
            endpoint_test('discord',6,size=6)
            endpoint_test('memory',2,size=5)
            for fault in ('tools','lost'):endpoint_test('discord',1,fault)
            for fault in ('order','replay','marker','parent'):endpoint_test('discord',3,fault)
        cli('uninstall')
        assert social.state()['active'] is None and (EMU or len(list(ROOT.glob('once-*')))==11)
        social.docker('image','rm',meta['tag'])
        print('PASS data retained',ARCH)
        os.chdir(HERE)
