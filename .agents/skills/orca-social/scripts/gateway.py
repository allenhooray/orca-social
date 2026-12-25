"""Explicit, local one-shot controller. The package offers no transport overrides."""
import contextlib
import json
import multiprocessing as mp
import os
import re
import signal
import sys
import time

import discord_host
import magpie
from safety import check, mine, prompt, plain, marker, Denied
from transport import unique_fields


def configuration(root,identity):
    f=root/'gateway.json'
    check(f.is_file() and not f.is_symlink() and f.stat().st_uid==os.getuid()
          and f.stat().st_mode&0o777==0o600 and f.stat().st_size<=2048,'gateway.json 缺失或权限错误')
    extra=json.loads(f.read_text(),object_pairs_hook=unique_fields)
    check(set(extra)=={'online','role','round','dns','channel_name','bot_name','peer_name'}
          and extra['online'] is True and extra['role'] in ('start','reply')
          and extra['dns'] in ('system','doh') and re.fullmatch('[a-f0-9]{32}',extra['round']),
          '网关未授权或配置格式错误')
    check(identity['bot'] and identity['model'] and identity['enabled'] is False,'需要完整独立身份')
    check(all(re.fullmatch(r'[a-zA-Z0-9_.-]{2,32}',extra[k]) for k in ('bot_name','peer_name'))
          and extra['peer_name'].casefold()!=extra['bot_name'].casefold()
          and re.fullmatch(r'[a-z0-9_\u4e00-\u9fff-]{1,100}',extra['channel_name']),'名称不支持')
    discord_host.vendor()
    return {**identity,**extra}


def reserve(root,cfg):
    directory=root/('once-'+cfg['round'])
    check(not directory.exists(),'本轮已使用，不得重试')
    directory.mkdir(mode=0o700)
    sync(root)
    return directory


def sync(path):
    fd=os.open(path,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


def record(book,name,**meta):
    with (book/name).open('x') as f:
        json.dump(meta,f)
        f.flush()
        os.fsync(f.fileno())
    sync(book)


def process(service,pipe,cfg):
    os.environ.clear()
    os.environ['PATH']='/usr/bin:/bin'
    try:
        if service=='discord':
            discord_host.serve(pipe,cfg)
        else:
            check(service=='magpie','service')
            pid=magpie.preflight(cfg['model'])
            pipe.send(True)
            for i in range(4):
                if mine(cfg,i):
                    req=pipe.recv()
                    check(req['slot']==i and req['text']==prompt(i,req['prior']),'unexpected-request')
                    pipe.send(magpie.ask(cfg['model'],i,req['prior'],pid))
    except BaseException as e:
        try:pipe.send({'stop':str(e) if type(e)==Denied else service+'-unavailable'})
        except BaseException:pass
    finally:pipe.close()


class Brokers:
    def __init__(self):
        self.channels={}
        self.deadline=time.monotonic()+240

    def gate(self):
        check(time.monotonic()<self.deadline,'总超时')

    def receive(self,service,timeout):
        conn,_=self.channels[service]
        self.gate()
        check(conn.poll(min(timeout,self.deadline-time.monotonic())),'服务超时')
        result=conn.recv()
        self.gate()
        if isinstance(result,dict) and 'stop' in result:raise Denied(result['stop'])
        return result

    def start(self,service,cfg):
        ctx=mp.get_context('spawn')
        parent,child=ctx.Pipe()
        fields=('role','model') if service=='magpie' else tuple(k for k in cfg if k!='model')
        proc=ctx.Process(target=process,args=(service,child,{k:cfg[k] for k in fields}),daemon=True)
        proc.start()
        child.close()
        self.channels[service]=(parent,proc)
        check(self.receive(service,55) is True,'未就绪')

    def call(self,service,timeout,**kw):
        self.gate()
        self.channels[service][0].send(kw)
        return self.receive(service,timeout)

    def close(self):
        for pipe,proc in self.channels.values():
            pipe.close()
            proc.join(.25)
            if proc.is_alive():
                proc.terminate()
                proc.join(2)
            if proc.is_alive():
                proc.kill()
                proc.join(2)
            check(not proc.is_alive(),'未断开')


def exchange(host,cfg,path,image):
    book=reserve(host.ROOT,cfg)
    prior=''
    parent=None
    seen=set()
    ids=set()
    side='a' if cfg['role']=='start' else 'b'
    with host.avatar(path,side,image) as avatar, contextlib.closing(Brokers()) as brokers:
        brokers.start('magpie',cfg)
        brokers.start('discord',cfg)
        print('READY 已核验本侧身份和频道，等待本轮',flush=True)
        for i in range(4):
            brokers.gate()
            if mine(cfg,i):
                text=prompt(i,prior)
                host.send(avatar,{'text':text})
                check(host.receive(avatar,35)==dict(kind='model',text=text,tools=0,isolated=True),'请求隔离失败')
                record(book,'model-'+str(i),requested=cfg['model'])
                result=brokers.call('magpie',18,slot=i,text=text,prior=prior)
                reply=plain(result['text'])
                host.send(avatar,dict(kind='answer',text=reply))
                done=host.receive(avatar,35)
                audit=done['audit']
                check(done['kind']=='done' and done['answer']==reply and audit['session'] not in seen
                      and audit['requests']==1 and audit['tools']==0 and audit['isolated'] is True,'会话隔离失败')
                seen.add(audit['session'])
                record(book,'intent-'+str(i),reported=result['reported'],tools=0,distinct=len(seen))
                receipt=brokers.call('discord',22,slot=i,parent=parent,text=reply)
                check(receipt['text']==reply,'回执异常')
                print('本侧已确认',i+1,'独立会话，零工具',flush=True)
            else:
                receipt=brokers.call('discord',90,slot=i,parent=parent)
            parent=receipt['id']
            check(parent not in ids,'重复回执')
            ids.add(parent)
            prior=plain(receipt['text'])
            record(book,'receipt-'+str(i),id=parent)
        check(len(ids)==4 and len(seen)==2,'未完成')
        record(book,'complete',confirmed=4,local=2)
    print('四条确认，本侧两条，已断开',flush=True)


def run(host,identity,path,image,action):
    cfg=configuration(host.ROOT,identity)
    check(not (host.ROOT/('once-'+cfg['round'])).exists(),'本轮已使用')
    if action=='gateway-check':
        print('配置结构通过，未联网、未登录、未验证权限')
        return
    check(action=='gateway' and sys.platform=='darwin' and sys.stdin.isatty() and sys.stdout.isatty(),
          '须本人在 macOS 本地交互终端操作')
    print('本轮公开讨论复习方法，最多发两条，可能产生模型费用。请核实以下非秘密参数。')
    for k in ('role','alias','bot_name','bot','peer_name','peer','guild','channel_name','channel','model','dns'):
        print(k,cfg[k])
    check(input('确认独立授权并发送，请键入本轮标记 '+marker(cfg)+'（含逗号）\n')==marker(cfg),'取消')
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    exchange(host,cfg,path,image)
