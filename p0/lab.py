"""Linux arm64 only. Use a new local Docker container for each test."""
from pathlib import Path
import base64
import hashlib
import os
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
PACKAGES = {
    'orca.tgz': ('https://github.com/stablyai/orca/releases/download/v1.4.322/orca-server-linux-arm64.tar.gz',
                 'sha256', '250682f2d22efd2d0e454f15f1cc9c43d8a182692d719c8c08a41aed422b91e4'),
    'codex.tgz': ('https://registry.npmjs.org/@openai/codex/-/codex-0.180.0-linux-arm64.tgz',
                  'sha512', base64.b64decode('8biBqj5XLrjfB1PKB5/WlZjKUGhQ8koRBVi5CIRwg97ZXlcd039vizJ3gOfr/3z/0sUaI+9Rx8GVEtS+fsQ5sA==').hex()),
}
LIMITS = ['--platform=linux/arm64','--network=none','--read-only','--user=10001:10001',
          '--cap-drop=ALL','--security-opt=no-new-privileges','--cpus=2','--memory=2g',
          '--memory-swap=2g','--pids-limit=192','--log-driver=none','--init',
          '--tmpfs=/sandbox:rw,nosuid,nodev,noexec,size=256m,uid=10001,gid=10001,mode=0700',
          '--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777']

def docker(*args, timeout=120):
    return subprocess.check_output(['docker', *args], text=True, timeout=timeout).strip()

def build(directory, tag):
    endpoint=os.environ.get('DOCKER_HOST') or docker('context','inspect','--format','{{.Endpoints.docker.Host}}')
    if not endpoint.startswith('unix://') or os.environ.get('BUILDX_BUILDER'):
        raise RuntimeError('Use the local Docker engine and its built-in builder')
    if docker('version','--format','{{.Server.Os}}/{{.Server.Arch}}') != 'linux/arm64':
        raise RuntimeError('Requires native Linux arm64 engine')
    for name, (url, algorithm, expected) in PACKAGES.items():
        target = directory / name
        if not target.exists():
            subprocess.run(['curl','-q','-fsSL','--proto','=https','--retry','2',
                            '--max-time','600','-o',str(target),url],check=True)
        h = hashlib.new(algorithm)
        with target.open('rb') as stream:
            for part in iter(lambda: stream.read(1048576), b''):
                h.update(part)
        if h.hexdigest() != expected:
            raise ValueError('Digest mismatch: ' + name)
        print('verified', name, target.stat().st_size, flush=True)
    for part in ('Dockerfile','probe.cjs'):
        shutil.copyfile(HERE/part, directory/part)
    if {p.name for p in directory.iterdir()} != {*PACKAGES, 'Dockerfile','probe.cjs'}:
        raise ValueError('Unexpected context')
    docker('build','--builder='+docker('context','show'),'--network=none',
           '--platform=linux/arm64','-t',tag,str(directory),timeout=600)
    print(docker('image','inspect','--format','{{.Id}} {{.Size}} {{.Architecture}}',tag),flush=True)
