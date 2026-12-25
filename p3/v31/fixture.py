"""Test-only process. Swap transport seams below policy and isolate both host projects."""
import argparse
import builtins
import http.client
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path.cwd()/'.agents/skills/orca-social/scripts'))
import social, gateway, magpie, discord_host, safety, transport

def fake_worker(service,pipe,cfg):
    port,ws,alias=sys.argv[1:4]
    if service=='discord':
        assert 'model' not in cfg and cfg['alias']==alias
        discord_host.vendor()
        from websockets.sync.client import connect
        def local(host,address,path,status,*,method,auth,data,channel):
            assert host=='discord.com' and address=='local' and channel==cfg['channel']
            c=http.client.HTTPConnection('127.0.0.1',int(port),timeout=6)
            try:
                c.request(method,path,None if data is None else json.dumps(data),
                          {} if not auth else {'Authorization':auth})
                return transport.read_response(c.getresponse(),status,False)
            finally:c.close()
        discord_host._https=local
        discord_host.pin=lambda *args,**kw:'local'
        discord_host.credential=lambda name:'fixture-'+name if name==alias else None
        discord_host.connect=lambda dns:connect('ws://127.0.0.1:'+ws+'/?v=10&encoding=json',
                                                proxy=None,compression=None,close_timeout=1)
    else:
        assert set(cfg)=={'model','role'}
        magpie.ENDPOINT=('127.0.0.1',int(port))
        magpie.preflight=lambda name:42
        magpie.listener=lambda:42
    original(service,pipe,cfg)

original=gateway.process
if __name__=='__main__':
    assert sys.argv[3] in ('first','second')
    gateway.process=fake_worker
    sys.stdin.isatty=lambda:True
    sys.stdout.isatty=lambda:True
    builtins.input=lambda hint:safety.marker(json.loads((social.ROOT/'gateway.json').read_text()))
    social.run(argparse.Namespace(action='gateway',emulate=False,bundle='release'))
