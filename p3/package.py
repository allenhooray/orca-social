"""Assemble local evaluation artifacts from previously verified Docker builds."""
from pathlib import Path
import hashlib, json, shutil, tarfile, zipfile, sys
from build import HERE, WORK, PINS, digest

SKILL=HERE/'skill-3.0.0'
OUT=HERE/'dist'
def write(f,obj):
    f.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')

def release(arch,version):
    src=WORK/arch
    dst=WORK/(arch+'-'+version)
    dst.mkdir(exist_ok=True)
    lock=json.loads((src/'lock.json').read_text())
    lock['version']=version
    image=dst/'image.tar'
    if not image.exists(): image.hardlink_to(src/'image.tar')
    with tarfile.open(image) as tar:
        m=json.load(tar.extractfile('manifest.json'))
        assert len(m)==1 and m[0]['RepoTags']==[lock['tag']]
        lock['config']='sha256:'+m[0]['Config'].split('/')[-1]
    write(dst/'lock.json',lock)
    compose=(HERE/'compose.yaml').read_text().replace('@ARCH@',arch).replace('@IMAGE@',lock['tag'])
    if version.endswith('rc1'): compose=compose.replace('cpus: 2.0','cpus: 1.5')
    (dst/'compose.yaml').write_text(compose)
    for f in (HERE/'licenses').iterdir(): shutil.copyfile(f,dst/f.name)
    for f in ['NOTICE.md','sbom-'+arch+'.txt']:
        if (HERE/f).is_file(): shutil.copyfile(HERE/f,dst/f)
    manifest=dst/'manifest.json'
    write(manifest,{p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in dst.iterdir() if p!=manifest})
    return dst,digest(manifest)

def archive(path,items):
    with zipfile.ZipFile(path,'w') as z:
        for arc,p in sorted(items):
            info=zipfile.ZipInfo(arc,(2024,1,1,0,0,0))
            info.external_attr=0o100644<<16
            with z.open(info,'w') as out,p.open('rb') as f: shutil.copyfileobj(f,out,1<<20)
    print(path.name,path.stat().st_size,digest(path),flush=True)

def main():
    pins={}
    targets={}
    for a in PINS:
        for v in ['3.0.0-rc1','3.0.0']:
            root,pin=release(a,v)
            pins[pin]=[a,v]
            targets[a,v]=root
    write(SKILL/'scripts/pins.json',pins)
    if '--prepare' in sys.argv:return
    OUT.mkdir(exist_ok=True)
    files=[('.agents/skills/orca-social/'+name,SKILL/name) for name in
           ['SKILL.md','agents/openai.yaml','scripts/pins.json','scripts/social.py','scripts/channel.py']]
    archive(OUT/'orca-social-skill.zip',files)
    for a in PINS:
        root=targets[a,'3.0.0']
        archive(OUT/f'orca-social-3.0.0-linux-{a}.zip',files+[('release/'+f.name,f) for f in root.iterdir()]+[('QUICKSTART.md',HERE/'QUICKSTART.md')])
    (OUT/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(OUT.glob('*.zip'))))

if __name__=='__main__': main()
