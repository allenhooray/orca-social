"""Bounded dialogue. Platform adapters own all external identities and wire formats."""
from collections import deque
import json
import os
import re
import signal
import sys
import transport
from adapters import REGISTRY,secret
from brokers import Brokers
from safety import check, speaker, prompt, plain, marker, history, WINDOW, LAPS, receive_timeout


def configuration(env):
    kind=env.get('SOCIAL_CHANNEL')
    run_id=env.get('SOCIAL_ROUND','')
    dns=env.get('SOCIAL_DNS','system')
    check(kind in REGISTRY and dns in ('system','doh')
          and re.fullmatch('[a-f0-9]{32}',run_id),'渠道、成员、轮次或解析配置错误')
    url=env.get('LLM_API_URL','')
    match=re.fullmatch(r'https://((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})/(?:[\w-]+/)*chat/completions',url,re.ASCII)
    check(match and len(url)<=256 and not match[1].endswith(('.local','.internal','.localhost','.lan'))
          and match[1] not in transport.HOST.values(),'只接受固定 HTTPS Chat Completions 地址')
    model=env.get('LLM_MODEL','')
    check(re.fullmatch(r'[\w./:-]{1,100}',model,re.ASCII),'模型无效')
    key=secret(env.get('LLM_API_KEY',''))
    adapter=REGISTRY[kind](env)
    allowed={'SOCIAL_CHANNEL','SOCIAL_ROUND','SOCIAL_DNS','SOCIAL_ALLOW'}
    if kind=='memory':allowed.update(('SOCIAL_SIZE','SOCIAL_SEAT'))
    if kind=='discord':allowed.update(adapter.env)
    check(all(k in allowed for k in env if k.startswith(('SOCIAL_','DISCORD_'))),'未知渠道或群聊配置')
    check(not any(v and v in str((url,model,adapter.public,run_id,adapter.identity)) for v in (key,env.get('DISCORD_TOKEN'))),
          '凭据不能用于公开字段')
    group=adapter.group
    routing=dict(SOCIAL_SIZE=str(group['size']),SOCIAL_SEAT=str(group['index']+1))
    return dict(**group,round=run_id,dns=dns,kind=kind,domain=match[1],adapter=adapter,offline=False,
                model=dict(**routing,LLM_API_URL=url,LLM_MODEL=model,LLM_API_KEY=key),
                channel=dict(**routing,SOCIAL_CHANNEL=kind))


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


def exchange(host,cfg,path,image):
    book=reserve(host.ROOT,cfg)
    recent=deque(maxlen=WINDOW)
    size=cfg['size']
    total=size*LAPS
    parent=None
    seen=set()
    ids=set()
    side=str(cfg['index']+1)
    with host.avatar(path,side,image) as avatar, Brokers(host,path,image,cfg) as brokers:
        brokers.start()
        print('READY 已核验本节点身份和频道，等待本轮',flush=True)
        for i in range(total):
            brokers.remaining(1)
            if speaker(size,i)==cfg['index']:
                text=prompt(size,i)
                host.send(avatar,{'text':text})
                check(host.receive(avatar,35)==dict(kind='model',text=text,tools=0,isolated=True),'请求隔离失败')
                record(book,'model-'+str(i),requested=True)
                result=brokers.call('model',18,slot=i,text=text,history=history(size,i,recent))
                reply=plain(result['text'])
                host.send(avatar,dict(kind='answer',text=reply))
                done=host.receive(avatar,35)
                audit=done['audit']
                check(done['kind']=='done' and done['answer']==reply and audit['session'] not in seen
                      and audit['requests']==1 and audit['tools']==0 and audit['isolated'] is True,'会话隔离失败')
                seen.add(audit['session'])
                record(book,'intent-'+str(i),tools=0,distinct=len(seen))
                receipt=brokers.call('channel',22,slot=i,parent=parent,text=reply)
                check(receipt['text']==reply,'回执异常')
                print('本节点已确认',i+1,'独立会话，零工具',flush=True)
            else:
                receipt=brokers.call('channel',receive_timeout(size,i),slot=i,parent=parent)
            parent=receipt['id']
            check(parent not in ids,'重复回执')
            ids.add(parent)
            recent.append(plain(receipt['text']))
            record(book,'receipt-'+str(i),confirmed=True)
        check(len(ids)==total and len(seen)==LAPS,'未完成')
        record(book,'complete',confirmed=total,local=LAPS)
    print(total,'条确认，本节点两条，已断开',flush=True)


def run(host,path,image,action):
    cfg=configuration(os.environ)
    check(not (host.ROOT/('once-'+cfg['round'])).exists(),'本轮已使用')
    if action=='gateway-check':
        print('配置结构通过，未联网、未登录、未验证权限')
        return
    check(action=='gateway' and os.getenv('SOCIAL_ALLOW')=='once' and sys.stdin.isatty()
          and sys.stdout.isatty(),'须在本人终端授权单轮')
    print('讨论复习方法，本节点最多两条，可能产生模型费用。请核对公开参数。')
    print(cfg['kind'],'席位',cfg['index']+1,'共',cfg['size'],'人，最多',cfg['size']*LAPS,'条，','身份和服务地址已隐藏，请对照本人的本轮配置')
    check(input('确认独立授权，请键入本轮标记 '+marker(cfg)+'（含逗号）\n')==marker(cfg),'取消')
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    cfg['model']['LLM_IP']=transport.address(cfg['domain'],cfg['dns'])
    cfg['channel'].update(cfg['adapter'].runtime(cfg))
    exchange(host,cfg,path,image)
