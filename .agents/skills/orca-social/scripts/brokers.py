"""One disposable Docker project per authority. Only create inherits that service's credentials."""
import contextlib
import json
import os
import re
import subprocess as sp
import time
import uuid
from safety import check, receive_timeout

def close_client(proc):
    """Reap docker start -ai even if container removal failed."""
    if proc is None:return
    with proc.stdout,proc.stdin:
        try:
            proc.wait(timeout=10)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


@contextlib.contextmanager
def service(host,path,image,name,values,offline):
    project='social-'+uuid.uuid4().hex[:16]
    args=['compose','--env-file',os.devnull,'-p',project,'-f',str(path/'services.json')]
    proc=None
    try:
        r=sp.run(['docker',*args,'create','--pull','never','--no-build',name],
                 env={**host.ENV,**values,'SOCIAL_NETWORK':'none' if offline else 'bridge'},stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=45)
        check(not r.returncode,'服务创建失败')
        cid=host.docker(*args,'ps','-a','-q',name)
        check(re.fullmatch('[0-9a-f]{12,64}',cid),'容器确认失败')
        # Inspect only nonsecret metadata. Never render Config.Env or Compose config.
        names=host.docker('inspect','--format','{{range .Config.Env}}{{println (index (split . "=") 0)}}{{end}}',cid)
        check(set(names.splitlines())==set(values)|{'PATH','PI_SKIP_VERSION_CHECK','HOME'},'服务环境不匹配')
        fields=['Image','Config.User','Config.Labels','Mounts','HostConfig']
        raw=host.docker('inspect','--format',' '.join('{{json .'+k+'}}' for k in fields)
                        .replace('}} {{','}}\n{{'),cid)
        img,user,labels,mounts,h=map(json.loads,raw.splitlines())
        check(labels['com.docker.compose.project']==project and img==image and user=='10001:10001'
              and not mounts and not h['Binds'] and not h['PortBindings'] and h['ReadonlyRootfs']
              and not h['Privileged'] and not h['CapAdd'] and 'ALL' in h['CapDrop']
              and h['RestartPolicy']['Name']=='no' and h['LogConfig']['Type']=='none'
              and any('no-new-privileges' in x for x in h['SecurityOpt'])
              and h['NetworkMode']==('none' if offline else 'bridge'),'服务隔离失败')
        proc=sp.Popen(['docker','start','-ai',cid],env=host.ENV,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
        yield proc
    finally:
        try:
            host.docker(*args,'down','--timeout','1',timeout=35)
        finally:
            close_client(proc)


class Brokers(contextlib.ExitStack):
    def __init__(self,host,path,image,cfg):
        super().__init__()
        self.host,self.path,self.image=host,path,image
        size=cfg['size']
        self.deadline=time.monotonic()+120+60*size+receive_timeout(size,0)
        self.cfg=cfg
        self.channels={}

    def remaining(self,timeout):
        left=self.deadline-time.monotonic()
        check(left>0,'总超时')
        return min(timeout,left)

    def start(self):
        cfg=self.cfg
        for name in ('model','channel'):
            values=cfg[name]
            offline=cfg['offline'] or (name=='channel' and cfg['kind']=='memory')
            service_name='memory' if name=='channel' and cfg['kind']=='memory' else name
            proc=self.enter_context(service(self.host,self.path,self.image,service_name,values,offline))
            self.channels[name]=proc
            expected=dict(ready=True)
            if name=='channel':expected['identity']=cfg['adapter'].identity
            check(self.host.receive(proc,self.remaining(55))==expected,'服务未就绪')

    def call(self,name,timeout,**kw):
        self.remaining(timeout)
        if name=='model':
            check(self.channels['channel'].poll() is None,'渠道断开')
        self.host.send(self.channels[name],kw)
        result=self.host.receive(self.channels[name],self.remaining(timeout))
        self.remaining(timeout)
        return result
