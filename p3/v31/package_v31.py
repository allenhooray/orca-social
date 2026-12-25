"""Re-use the signed 3.0.0 runtime, add verified host components. Never replace a release."""
from pathlib import Path
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from package import archive, write, digest, release
import seal
SKILL=BASE.parent/'.agents/skills/orca-social'
FILES=['SKILL.md','agents/openai.yaml','references/gateway.md']
HOST=['channel.py','social.py','discord_host.py','gateway.py','magpie.py','safety.py',
      'transport.py','vendor/websockets-15.0.1-py3-none-any.whl','vendor/websockets-LICENSE']
OLD={'arm64':'d7e33874b4e9f10ad6f0b7f16da0e341f17ddd441e46c3a81f8612299dfdce05',
     'amd64':'9d207c6c160fb0c566f7667f22f23a1fdc013bf26c4669978d1451b6825418cf'}


def build():
    out=HERE/'dist'
    if out.exists():raise SystemExit('refusing existing output')
    scripts=SKILL/'scripts'
    pins={}
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        tmp=Path(d)
        stage=tmp/'dist'
        stage.mkdir()
        for arch,expected in OLD.items():
            source=BASE/'dist'/f'orca-social-3.0.0-linux-{arch}.zip'
            root=tmp/arch/'release'
            if '--from-build' in sys.argv:
                # Only consume the local build directory on explicit request.
                built,_=release(arch,'3.0.0')
                shutil.copytree(built,root)
            else:
                if digest(source)!=expected:raise ValueError('old archive mismatch')
                with zipfile.ZipFile(source) as z:
                    for name in z.namelist():
                        if name.startswith('release/'):z.extract(name,tmp/arch)
            manifest=root/'manifest.json'
            pins[digest(manifest)]=[arch,'3.0.0']
            lock=json.loads((root/'lock.json').read_text())
            lock.update(version='3.1.0',host_gateway='3.1.0',websockets='15.0.1')
            write(root/'lock.json',lock)
            write(root/'host.json',{f:digest(scripts/f) for f in HOST})
            shutil.copyfile(HERE/'NOTICE.md',root/'NOTICE.md')
            write(manifest,{f.name:dict(bytes=f.stat().st_size,sha256=digest(f))
                            for f in root.iterdir() if f!=manifest})
            pins[digest(manifest)]=[arch,'3.1.0']
        write(scripts/'pins.json',pins)
        names=FILES+['scripts/'+name for name in [*HOST,'pins.json']]
        files=[('.agents/skills/orca-social/'+name,SKILL/name) for name in names]
        archive(stage/'orca-social-skill.zip',files)
        guide=tmp/'QUICKSTART.md'
        guide.write_text((HERE/'QUICKSTART.md').read_text().replace('](../../.agents/skills/','](.agents/skills/'))
        for arch in OLD:
            root=tmp/arch/'release'
            archive(stage/f'orca-social-3.1.0-linux-{arch}.zip',files+
                    [('release/'+f.name,f) for f in root.iterdir()]+[('QUICKSTART.md',guide)])
        (stage/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(stage.glob('*.zip'))))
        seal.root=stage
        seal.sign()
        os.rename(stage,out)

if __name__=='__main__':build()
