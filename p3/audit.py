"""Local privacy checks. Print counts only. Scan the extracted release and its Docker layers."""
import re,sys,tarfile,hashlib
from pathlib import Path
patterns=re.compile(re.escape(str(Path.home()).encode()+b'/')+rb'|discord\.com/channels/[0-9]{17,20}/|(?:sk-proj-|ghp_|xoxb-)[a-zA-Z0-9_-]{25,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----\s+[A-Za-z0-9+/]{40,}|orca://pair\?[^ \x00"]{30,}')
badname=re.compile(r'(^|/)(\.env|\.ssh|\.live-.*|\.pi|\.orca|\.codex|\.git|auth\.json|history\.jsonl|pairing\.json)(/|$)')
def scan(f):
    # Only the exact official binaries are eligible for known public reference material.
    allowed={'a28310df0a36465608473face05bf89b87759804bd0df83b161d564b9804b3fc',
             '779b25d20249988bea2c1aa6bbeb218f5ae7ea8a9d30ce4f54ea37372965cc4b'}
    tail=b''
    h=hashlib.sha256()
    pem=session=False
    while block:=f.read(1<<20):
        h.update(block)
        buf=tail+block
        for hit in patterns.finditer(buf):
            if not hit[0].startswith(b'-----BEGIN'):raise ValueError('review flagged content')
            pem=True
        if re.search(rb'orca_session_id:[a-f0-9-]{36}',buf): session=True
        tail=buf[-180:]
    if pem and h.hexdigest() not in allowed: raise ValueError('PEM')
    if session and h.hexdigest()!='42c9d326466671d614b90373aeaebe66d06827a570c3b8d09bd886b000801630':
        raise ValueError('session')
    if pem or session: print('REVIEW pinned upstream file',h.hexdigest()[:12])
def inspect(root):
    layers=files=0
    for file in root.rglob('*'):
        if not file.is_file():continue
        if badname.search(str(file.relative_to(root))) or file.is_symlink():raise ValueError('path')
        if file.name!='image.tar':
            with file.open('rb') as f:scan(f)
            continue
        with tarfile.open(file) as t:
            for m in t:
                if not m.isfile():continue
                obj=t.extractfile(m)
                if obj.read(2)!=b'\x1f\x8b':
                    obj.seek(0)
                    scan(obj)
                    continue
                obj.seek(0)
                layers+=1
                with tarfile.open(fileobj=obj,mode='r|gz') as layer:
                    for member in layer:
                        if badname.search(member.name): raise ValueError('unsafe layer path')
                        if member.isfile():
                            files+=1
                            scan(layer.extractfile(member))
    if layers!=6:raise ValueError('layer count')
    print('PASS',layers,'layers',files,'regular entries')
if __name__=='__main__':
    for root in sys.argv[1:]:inspect(Path(root))
