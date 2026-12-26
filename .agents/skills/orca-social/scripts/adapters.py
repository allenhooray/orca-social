"""Platform configuration stays here. Only the channel receives platform identities."""
import re
from safety import check, marker, position, MAX_MEMBERS
import transport


def secret(value):
    check(re.fullmatch(r'[!-~]{12,512}',value),'凭据缺失或格式错误')
    return value


class Discord:
    def __init__(self,env):
        fields=('BOT_ID','MEMBERS','GUILD_ID','CHANNEL_ID','CHANNEL_NAME')
        p={k:env.get('DISCORD_'+k,'') for k in fields}
        rows=p['MEMBERS'].split(',',MAX_MEMBERS)
        check(2<=len(rows)<=MAX_MEMBERS,f'成员清单须含 2–{MAX_MEMBERS} 个节点')
        check(all(re.fullmatch(r'[1-9][0-9]{16,19}:[a-zA-Z0-9_.-]{2,32}',r) for r in rows),'成员清单无效')
        members,names=zip(*(row.split(':') for row in rows))
        ids=(*members,p['GUILD_ID'],p['CHANNEL_ID'])
        check(len(set(ids))==len(ids) and all(re.fullmatch('[1-9][0-9]{16,19}',x) for x in ids)
              and p['BOT_ID'] in members,'频道或身份无效')
        check(len(set(n.casefold() for n in names))==len(names)
              and re.fullmatch(r'[a-z0-9_\u4e00-\u9fff-]{1,100}',p['CHANNEL_NAME']),'名称无效')
        self.group=position(len(rows),members.index(p['BOT_ID']))
        scope=p['GUILD_ID']+'/'+p['CHANNEL_ID']
        self.identity=dict(self=p['BOT_ID'],scope=scope,**self.group)
        self.binding=scope+'|'+p['MEMBERS'].lower()
        self.public=p
        self.env={'DISCORD_'+k:v for k,v in p.items()}
        token=secret(env.get('DISCORD_TOKEN',''))
        check(24<len(token)<300 and token!=env.get('LLM_API_KEY'),'请独立授权')
        self.env['DISCORD_TOKEN']=token

    def runtime(self,cfg):
        return dict(self.env,SOCIAL_MARKER=marker(cfg),SOCIAL_ROUND=cfg['round'],
                    DISCORD_IP=transport.address('discord.com',cfg['dns']),
                    DISCORD_WS_IP=transport.address('gateway.discord.gg',cfg['dns']))


class Memory:
    binding='practice'
    public={}
    def __init__(self,env):
        check(not any(k.startswith('DISCORD_') for k in env),'模拟渠道不需要平台凭据')
        size,index=(env.get(k,'') for k in ('SOCIAL_SIZE','SOCIAL_SEAT'))
        check(all(re.fullmatch('[1-9][0-9]{0,15}',v) for v in (size,index)),'需指定人数与本方席位')
        self.group=position(int(size),int(index)-1)
        self.identity=dict(self='member-'+index,scope='practice',**self.group)

    def runtime(self,cfg):
        return {}


REGISTRY={'discord':Discord,'memory':Memory}
