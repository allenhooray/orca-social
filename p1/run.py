"""Self-contained P1 demo / acceptance runner. Python standard library only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import uuid

from channel import Channel, require

HERE = Path(__file__).resolve().parent
PACKAGES = {
    'orca.tgz': ('https://github.com/stablyai/orca/releases/download/v1.4.322/orca-server-linux-arm64.tar.gz',
                 '250682f2d22efd2d0e454f15f1cc9c43d8a182692d719c8c08a41aed422b91e4'),
    'pi.tgz': ('https://github.com/earendil-works/pi/releases/download/v1.11.0/pi-linux-arm64.tar.gz',
               'd13dfb0ea87bbac2b740b7a290e44aeded314aef8376a709cb01254528186ca9'),
}


def package(directory, name, offline):
    url, expected = PACKAGES[name]
    dest = directory / name
    if offline:
        source = offline / name
        require(source.is_file() and not source.is_symlink(), 'missing official archive')
        shutil.copyfile(source, dest)
    else:
        subprocess.run(['curl','-q','-fsSL','--proto','=https','--retry','2','--max-time','480',
                        '-o',str(dest),url],check=True)
    digest = hashlib.sha256()
    with dest.open('rb') as stream:
        for block in iter(lambda:stream.read(1048576), b''):
            digest.update(block)
    require(digest.hexdigest()==expected,'digest mismatch: '+name)
    print('verified',name,expected,flush=True)


def docker(*args):
    return subprocess.check_output(['docker',*args],text=True).strip()


def main(args):
    require(not os.getenv('DOCKER_HOST') and not os.getenv('BUILDX_BUILDER') and
            docker('context','inspect','--format','{{.Endpoints.docker.Host}}').startswith('unix://'),
            'Use a local Docker context')
    require(docker('version','--format','{{.Server.Os}}/{{.Server.Arch}}')=='linux/arm64',
            'Native linux/arm64 required')
    project='social-p1-'+uuid.uuid4().hex[:12]
    compose=['docker','compose','--env-file',os.devnull,'-f',str(HERE/'compose.yaml'),'-p',project]
    tags=[]
    started=False
    print('project',project,flush=True)
    try:
        with tempfile.TemporaryDirectory(prefix='p1-',dir=HERE) as tmp:
            folder=Path(tmp)
            (folder/'build').mkdir()
            with ThreadPoolExecutor(2) as pool:
                jobs=[pool.submit(package,folder/'build',name,args.archives) for name in PACKAGES]
                for job in jobs:
                    job.result()
            for name in ['Dockerfile','.dockerignore','wire.cjs','client.cjs','gateway.cjs','avatar.cjs','model.cjs']:
                shutil.copyfile(HERE/name, folder/name)
            for target in ['avatar','gateway']:
                tag=project+'-'+target+':local'
                subprocess.run(['docker','build','--builder',docker('context','show'),'--network=none',
                                '--platform=linux/arm64','--target',target,'-q','-t',tag,str(folder)],check=True)
                tags.append(tag)
        started=True
        subprocess.run([*compose,'up','-d','--no-build','--pull','never'],check=True)
        time.sleep(1)
        channel=Channel(compose)
        demo=channel.demo(not args.demo)
        if not args.demo:
            channel.verify(*demo)
        print('P1 PASS',flush=True)
    finally:
        if started:
            subprocess.run([*compose,'down','-v','-t','5'],check=True)
        if tags:
            docker('image','rm',*tags)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--demo',action='store_true',help='only run two short conversations')
    parser.add_argument('--archives',type=Path,help='offline directory with orca.tgz and pi.tgz')
    main(parser.parse_args())
