from pathlib import Path
import os,sys,hashlib,subprocess as sp,zipfile,json
HERE=Path(__file__).resolve().parent
DIST=HERE/'dist'
BASE=HERE.parent
sys.path.insert(0,str(BASE))
FINGERPRINT='4eb4646edd5ed7f7e02e3f9e57654f69d21250703f24128ecbbe8d2df5fbb27c'

def verify():
    if hashlib.sha256((DIST/'evaluation.pub').read_bytes()).hexdigest()!=FINGERPRINT:
        raise RuntimeError('unexpected evaluation public key')
    sp.run(['openssl','dgst','-sha256','-verify','evaluation.pub','-signature','SHA256SUMS.sig','SHA256SUMS'],cwd=DIST,check=True)
    sp.run(['shasum','-a','256','-c','SHA256SUMS'],cwd=DIST,check=True)
    invalid=sp.run(['openssl','dgst','-sha256','-verify','evaluation.pub','-signature','SHA256SUMS.sig'],
                   input=(DIST/'SHA256SUMS').read_bytes()+b'!',cwd=DIST,capture_output=True)
    assert invalid.returncode!=0
    with zipfile.ZipFile(DIST/'orca-social-skill.zip') as skill:
        for name in skill.namelist():
            assert (BASE.parent/name).read_bytes()==skill.read(name)
    for arch in ('amd64','arm64'):
        with zipfile.ZipFile(DIST/f'orca-social-3.1.0-linux-{arch}.zip') as new:
            manifest=new.read('release/manifest.json')
            pin=hashlib.sha256(manifest).hexdigest()
            pins=json.loads((BASE.parent/'.agents/skills/orca-social/scripts/pins.json').read_text())
            assert pins[pin]==[arch,'3.1.0']
            for name,meta in json.loads(manifest).items():
                with new.open('release/'+name) as f:
                    checksum=hashlib.sha256()
                    while chunk:=f.read(1048576):checksum.update(chunk)
                    assert checksum.hexdigest()==meta['sha256'] and f.tell()==meta['bytes']
            assert b'gateway.md' in new.read('QUICKSTART.md') and b'/trust' in new.read('QUICKSTART.md')
    print('PASS tampered signature input rejected, host source parity and pinned release manifests')
    return {line.split()[1]:line.split()[0] for line in (DIST/'SHA256SUMS').read_text().splitlines()}

if __name__=='__main__':
    os.umask(0o077)
    pins=verify()
    if '--invoke' in sys.argv:
        import verify_invocation as test
        test.DIST=DIST
        test.VERSION='3.1.0'
        if '--emulate' in sys.argv:
            test.ARCH='amd64'
            test.PROMPT+='明确同意跨架构模拟本次 amd64 包。'
        test.PIN=pins[f'orca-social-3.1.0-linux-{test.ARCH}.zip']
        test.PROMPT+='然后执行诊断和离线身份检查。'
        for trust in (False,True):test.run(BASE/'.work/pi.tgz',trust)
        print('PASS two clean Orca projects, named invocation and offline maintenance')
