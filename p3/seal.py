"""Sign only a local evaluation build. No persistent signing identity."""
from pathlib import Path
import hashlib,subprocess as sp

root=Path(__file__).resolve().parent/'dist'
def openssl(*args,data=None):
    return sp.run(['openssl',*args],cwd=root,check=True,capture_output=True,input=data).stdout

def write(name,b):
    with (root/name).open('xb') as f:f.write(b)

def sign():
    # Ephemeral test key, never written to disk or passed through arguments.
    key=openssl('genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:3072')
    public=openssl('pkey','-pubout',data=key)
    signed=openssl('dgst','-sha256','-sign','/dev/stdin','SHA256SUMS',data=key)
    del key
    write('evaluation.pub',public)
    write('SHA256SUMS.sig',signed)
    print('Public PEM SHA-256',hashlib.sha256(public).hexdigest())
    print(openssl('dgst','-sha256','-verify','evaluation.pub','-signature','SHA256SUMS.sig','SHA256SUMS').decode())

if __name__=='__main__':sign()
