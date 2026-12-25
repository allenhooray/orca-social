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
values=dict(SOCIAL_ROLE='start',SOCIAL_ROUND=secrets.token_hex(16),SOCIAL_CHANNEL='discord',
    LLM_API_URL='https://fixture.invalid/v1/chat/completions',LLM_API_KEY=secrets.token_hex(24),
    LLM_MODEL='mock-only',DISCORD_TOKEN=secrets.token_hex(25),DISCORD_BOT_ID='1'*18,DISCORD_BOT_NAME='first',
    DISCORD_PEER_ID='2'*18,DISCORD_PEER_NAME='second',DISCORD_GUILD_ID='3'*18,DISCORD_CHANNEL_ID='4'*18,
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

def endpoint_test(kind,role,fault=''):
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
    info={**values,'SOCIAL_ROLE':role,'SOCIAL_CHANNEL':kind,'SOCIAL_ROUND':secrets.token_hex(16)}
    if kind=='memory':info={k:v for k,v in info.items() if not k.startswith('DISCORD_')}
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
        except (ValueError,BrokenPipeError):
            assert fault and (book/'model-0').exists() and not (book/'receipt-0').exists()
            assert (book/'intent-0').exists()==(fault=='lost')
        else: assert not fault and (book/'complete').exists() and len(list(book.glob('receipt-*')))==4
    for record in book.iterdir():safe(record.read_bytes())
    try:gateway.reserve(ROOT,cfg)
    except safety.Denied:pass
    else:raise AssertionError('replay')
    print('PASS',kind,role,fault or '4 turns','replay blocked',flush=True)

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
        assert cli('demo').count('独立会话，零工具'.encode())==4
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
                        ('DISCORD_BOT_ID',values['DISCORD_PEER_ID']),('SOCIAL_ROUND','bad')]:
                try:gateway.configuration({**values,k:v})
                except safety.Denied:pass
                else:raise AssertionError(k)
            for address in ('127.0.0.1','10.0.0.1','198.18.0.5','169.254.169.254','::1'):
                try:transport.public(address)
                except safety.Denied:pass
                else:raise AssertionError('nonpublic')
            print('PASS 7 negative config, 5 blocked IP')
            endpoint_test('discord','start')
            endpoint_test('memory','reply')
            endpoint_test('discord','start','tools')
            endpoint_test('discord','start','lost')
        cli('uninstall')
        assert social.state()['active'] is None and (EMU or len(list(ROOT.glob('once-*')))==4)
        social.docker('image','rm',meta['tag'])
        print('PASS data retained',ARCH)
        os.chdir(HERE)
