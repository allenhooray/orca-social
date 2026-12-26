"""Inspect only the candidate tree. Never print a match or an environment value."""
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as xml


def git(*args):
    return subprocess.check_output(['git',*args])


def check(ok,reason):
    if not ok:raise SystemExit(reason)


skill='.agents/skills/orca-social/'
expected={'README.md','architecture.svg','message.svg','.gitignore',
          'tests/source.py','tests/group.py','tests/accept.py','tests/invoke.py','tests/fixture.cjs'}
expected.update(skill+n for n in ('SKILL.md','agents/openai.yaml','references/gateway.md'))
scripts=skill+'scripts/'
expected.update(scripts+n+'.py' for n in 'adapters brokers build channel gateway safety social transport'.split())
expected.update(scripts+n for n in ('compose.yaml','pins.json','runtime/Dockerfile'))
for part,names in (('runtime','avatar entry model stream wire'),('services','channel common discord memory model transport')):
    expected.update(scripts+part+'/'+n+'.cjs' for n in names.split())
names=set(git('ls-files','-z').decode().strip('\0').split('\0'))
check(names==expected,'unexpected or missing tracked paths')
sensitive=[
    r'orca-social-(?:multiparty|standalone)',
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----',r'(?<![\w])\d{17,20}(?![\w])',
    r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b',r'/(?:Users|home)/[\w.-]+/',
    r'\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}',r'\bGOCSPX-[\w-]{12,}',
    r'\b[a-z0-9_-]{23,30}\.[a-z0-9_-]{6}\.[a-z0-9_-]{25,}\b',
    r'\b(?:LLM_API_KEY|DISCORD_TOKEN)=(?!secrets\.token_hex\()["\x27]?[^\s,$\x27"]{12,}',
]
for name in sorted(names):
    path=Path(name)
    data=git('show',':'+name)
    check(len(data)<65536 and b'\x00' not in data and not path.is_symlink()
          and data==path.read_bytes(),'unexpected file type, size or local changes')
    text=data.decode('utf-8')
    for i,pattern in enumerate(sensitive):
        check(not re.search(pattern,text,re.I),f'sensitive pattern {i} in {name}')
    if name.endswith('.md'):
        for target in re.findall(r'\]\(([^)]+)\)',text):
            if not target.startswith('https://'):
                check(str(path.parent/target) in names,'invalid local link')
    if name.endswith('.svg'):
        check(xml.fromstring(data).tag.endswith('}svg'),'invalid SVG')
    if name.endswith('.py'):compile(text,name,'exec')
pins=json.loads(Path(scripts+'pins.json').read_text())
check(set(pins)=={'arm64','amd64'},'platforms')
for arch,entry in pins.items():
    suffix='x64' if arch=='amd64' else arch
    for name,link in [('pi','earendil-works/pi/releases/download/v1.11.0/pi-linux-'),
                      ('orca','stablyai/orca/releases/download/v1.4.322/orca-server-linux-')]:
        check(entry[name]['url']=='https://github.com/'+link+suffix+'.tar.gz','unexpected source')
        check(re.fullmatch('[a-f0-9]{64}',entry[name]['sha256']),'missing digest')
    check(re.fullmatch('[a-f0-9]{64}',entry['debian']),'missing base digest')
print('PASS',len(names),'source files, index equality, local links, SVG, sensitive patterns, dependency pins')
