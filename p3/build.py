"""Build with pinned inputs only. Run from the local checkout."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
WORK=HERE/'.work'
P1=HERE.parent/'p1'
P2=HERE.parent/'p2'

def stage(dst):
    for name in ('entry.cjs','model.cjs'):
        shutil.copyfile(P2/name,dst/name)
    shutil.copyfile(P1/'wire.cjs',dst/'wire.cjs')
    # Reuse the already tested session lifecycle and stream encoder, not P1's fixture.
    avatar=(P1/'avatar.cjs').read_text()
    if avatar.count('fixture/fixture-model')!=1:raise ValueError('adapter-version')
    (dst/'avatar.cjs').write_text(avatar.replace('fixture/fixture-model','relay/public-text'))
    src=(P1/'model.cjs').read_text()
    encoder=src[src.index('function respond('):src.index('async function model(')]
    (dst/'stream.cjs').write_text(encoder.replace('fixture-model','public-text')+'\nmodule.exports={respond}\n')


VERSIONS={'orca':'1.4.322','pi':'1.11.0','base':'bookworm-slim'}
SOURCES={'orca':'stablyai/orca','pi':'earendil-works/pi'}
PINS={
'arm64':('arm64','898b9f95fe67a02cfcc6bf94ad4876c4294e434edc9052e858cb430c2af40ec5',
 '250682f2d22efd2d0e454f15f1cc9c43d8a182692d719c8c08a41aed422b91e4',
 'd13dfb0ea87bbac2b740b7a290e44aeded314aef8376a709cb01254528186ca9'),
'amd64':('x64','89752e4ca018819124905ecbc6990f385c0e2aab3b7cf7ccb104d7ad3fc5ab5b',
 'e7c4d8db8571d7b16382e9c9bb4c79ef839fc83189cf99311d5bd7aa49a071ee',
 '347e2f9f2a33eca08b60587e227ea9262772bf1f344708a9b7fc31f7d2bcb6ba')}
def digest(f):
    h=hashlib.sha256()
    with f.open('rb') as stream:
        for block in iter(lambda:stream.read(1<<20),b''): h.update(block)
    return h.hexdigest()

def build(arch):
    flavor,base,orca,pi=PINS[arch]
    out=WORK/arch
    out.mkdir(parents=True,exist_ok=True)
    lock=dict(platform='linux/'+arch,versions=VERSIONS,base='sha256:'+base,protocol=1,state=1,
              engine=subprocess.check_output(['docker','version','--format','{{.Server.Version}}'],text=True).strip(),
              builder=subprocess.check_output(['docker','buildx','version'],text=True).strip())
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        d=Path(temp)
        for name,value in [('orca',orca),('pi',pi)]:
            prefix='orca-server' if name=='orca' else 'pi'
            url=f'https://github.com/{SOURCES[name]}/releases/download/v{VERSIONS[name]}/{prefix}-linux-{flavor}.tar.gz'
            f=WORK/f'{name}-{flavor}.tgz'
            if not f.exists():
                subprocess.run(['curl','-qfsSL','--proto','=https','--retry','2','-o',str(f),url],check=True)
            if digest(f)!=value: raise ValueError(name)
            lock[name]=dict(url=url,sha256=value)
            shutil.copyfile(f,d/(name+'.tgz'))
        stage(d)
        if arch=='amd64':
            for name,changes in [('avatar.cjs',{'timeout:8000':'timeout:(process.env.SOCIAL_EMULATED==="1"?25000:8000)',
                         'timeout(26000)':'timeout(process.env.SOCIAL_EMULATED==="1"?105000:26000)'}),
                       ('entry.cjs',{'timeout(30000)':'timeout(process.env.SOCIAL_EMULATED==="1"?110000:30000)'})]:
                source=d/name
                text=source.read_text()
                for old,new in changes.items():
                    if text.count(old)!=1: raise ValueError('source drift')
                    text=text.replace(old,new)
                source.write_text(text)
        shutil.copyfile(HERE/'Dockerfile',d/'Dockerfile')
        lock['sources']={f.name:digest(f) for f in d.iterdir() if f.suffix!='.tgz'}
        tag='orca-social-local:'+arch+'-'+hashlib.sha256(json.dumps(lock,sort_keys=True).encode()).hexdigest()[:16]
        lock['tag']=tag
        if subprocess.run(['docker','image','inspect',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
            raise RuntimeError('existing tag, inspect before rebuilding')
        subprocess.run(['docker','build','--platform','linux/'+arch,'--network=none','--provenance=false',
            '--build-arg','BASE=sha256:'+base,'--build-arg','FLAVOR='+flavor,
            '--build-arg','SOURCE_DATE_EPOCH=1704067200','-t',tag,temp],check=True)
    meta=json.loads(subprocess.check_output(['docker','image','inspect',tag]))[0]
    if meta['Architecture']!=arch or meta['Os']!='linux': raise ValueError('arch')
    lock['image']=meta['Id']
    lock['layers']=meta['RootFS']['Layers']
    lock['size']=meta['Size']
    (out/'lock.json').write_text(json.dumps(lock,indent=2,sort_keys=True)+'\n')
    subprocess.run(['docker','image','save','-o',out/'image.tar',tag],check=True)
    print(tag,meta['Id'],meta['Size'])

if __name__=='__main__':
    for arch in sys.argv[1:] or PINS: build(arch)
