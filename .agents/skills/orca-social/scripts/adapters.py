"""Platform configuration stays here. Runtime implementations live in the service definition."""
import re
from safety import check, marker
import transport

def secret(value):
    check(re.fullmatch(r'[!-~]{12,512}',value),'凭据缺失或格式错误')
    return value


class Discord:
    def __init__(self,env):
        fields=('BOT_ID','PEER_ID','GUILD_ID','CHANNEL_ID','BOT_NAME','PEER_NAME','CHANNEL_NAME')
        p={k:env.get('DISCORD_'+k,'') for k in fields}
        ids=[p[k] for k in fields[:4]]
        check(len(set(ids))==4 and all(re.fullmatch('[0-9]{17,20}',x) for x in ids),'频道或身份无效')
        check(all(re.fullmatch(r'[a-zA-Z0-9_.-]{2,32}',p[k]) for k in fields[4:6])
              and p['PEER_NAME'].casefold()!=p['BOT_NAME'].casefold()
              and re.fullmatch(r'[a-z0-9_\u4e00-\u9fff-]{1,100}',p['CHANNEL_NAME']),'名称无效')
        self.identity=dict(self=ids[0],peer=ids[1],scope='/'.join(ids[2:]))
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
    public={}
    identity=dict(self='local',peer='remote',scope='practice')
    def __init__(self,env):
        check(not any(k.startswith('DISCORD_') for k in env),'模拟渠道不需要平台凭据')

    def runtime(self,cfg):
        return {}


REGISTRY={'discord':Discord,'memory':Memory}
