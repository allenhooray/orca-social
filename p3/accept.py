"""Operate only in a new temporary directory, using final deliverables and local Docker."""
from pathlib import Path
import json, os, shutil, subprocess as sp, sys, tempfile, zipfile
from build import HERE,WORK,digest

def exercise(work):
    proj=work/'project'
    proj.mkdir()
    cfg=work/'home'
    cfg.mkdir()
    env=dict(HOME=str(cfg),PATH=os.environ['PATH'],DOCKER_CONFIG=os.environ['DOCKER_CONFIG'])
    with zipfile.ZipFile(HERE/'dist/orca-social-skill.zip') as z:z.extractall(proj)
    with zipfile.ZipFile(HERE/'dist/orca-social-3.0.0-linux-arm64.zip') as z:
        for name in z.namelist():
            if name.startswith('release/'):z.extract(name,proj)
            elif name.startswith('.agents/'):assert (proj/name).read_bytes()==z.read(name)
    skill=proj/'.agents/skills/orca-social'
    state=proj/'.orca-social'
    def call(*args,fail=None,env=env):
        done=sp.run([sys.executable,'-I','-B',skill/'scripts/social.py',*args],
                    cwd=proj,env=env,capture_output=True,text=True,timeout=190)
        print(args[0],done.returncode,(done.stdout+done.stderr).strip().splitlines()[-1],flush=True)
        if fail is None:assert done.returncode==0
        else:assert done.returncode and fail in done.stderr
    call('check')
    damaged=proj/'release/image.tar'
    with damaged.open('r+b') as f:
        b=f.read(1)
        f.seek(0)
        f.write(bytes([b[0]^1]))
    call('install',fail='校验失败')
    assert not state.exists()
    with damaged.open('r+b') as f:f.write(b)
    # The release candidate uses the same image and protocol but a different CPU setting.
    old=WORK/'arm64-3.0.0-rc1'
    call('install','--bundle',old,'--alias','study')
    active=state/'state.json'
    previous=active.read_bytes()
    settings=state/'identity.json'
    data=json.loads(settings.read_text())
    data.update(guild='1'*18,channel='2'*18,bot='3'*18,peer='4'*18,model='codex/gpt-6.2-sol')
    settings.write_text(json.dumps(data))
    expected=digest(settings)
    marker=state/'sample'
    marker.write_text('fixture')
    call('auth')
    call('install','--bundle',old)
    assert active.read_bytes()==previous and digest(settings)==expected
    # Fail only start of the new candidate. Everything else goes to the real local CLI.
    shim=work/'docker'
    shim.write_text('#!/bin/sh\nif [ "$1" = start ]; then exit 19; fi\nexec "'+shutil.which('docker')+'" "$@"\n')
    shim.chmod(0o700)
    call('upgrade',fail='分身退出',env=dict(env,PATH=str(work)+':'+env['PATH']))
    assert active.read_bytes()==previous
    call('doctor')
    call('upgrade')
    assert json.loads(active.read_text())['active']==digest(proj/'release/manifest.json')
    call('rollback')
    assert json.loads(active.read_text())['active']==json.loads(previous)['active']
    call('uninstall')
    call('uninstall')
    assert json.loads(active.read_text())['active'] is None and digest(settings)==expected
    assert marker.read_text()=='fixture' and not any(f.is_dir() for f in state.iterdir())
    print('PASS independent skill and lifecycle')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=WORK) as d:exercise(Path(d))
