"""Fast protocol checks without Docker, network access or real credentials."""
import os
from pathlib import Path
import secrets
import sys
import shutil
import subprocess
import unittest
from unittest.mock import patch

import invoke
SKILL=Path(__file__).resolve().parents[1]/invoke.SKILL
sys.path.insert(0,str(SKILL.parent/'scripts'))
import build, gateway, safety
from channel import Channel


class Group(unittest.TestCase):
    def setUp(self):
        self.ids=[str(i)*18 for i in range(1,6)]
        self.rows=[v+':bot'+str(i) for i,v in enumerate(self.ids)]
        self.env=dict(SOCIAL_CHANNEL='discord',SOCIAL_ROUND=secrets.token_hex(16),
            DISCORD_TOKEN=secrets.token_hex(24),DISCORD_BOT_ID=self.ids[1],
            DISCORD_MEMBERS=','.join(self.rows),DISCORD_CHANNEL_ID='6'*18,
            DISCORD_GUILD_ID='7'*18,DISCORD_CHANNEL_NAME='room',
            LLM_MODEL='fixture',LLM_API_KEY=secrets.token_hex(24),
            LLM_API_URL='https://fixture.invalid/v1/chat/completions')

    def cfg(self,**changes):
        return gateway.configuration({**self.env,**changes})

    def test_members(self):
        for rows in [[],self.rows[1:2],self.rows[:1]*2,self.rows+[self.rows[1]],
                     [self.rows[1],self.ids[2]+':BOT1'],self.rows+['bad:row'],
                     [self.rows[1],self.ids[1]+':new']]:
            self.assertRaises(safety.Denied,self.cfg,DISCORD_MEMBERS=','.join(rows))
        for key,value in [('DISCORD_BOT_ID','8'*18),('DISCORD_CHANNEL_ID',self.ids[3]),
                          ('SOCIAL_SEAT','2'),('SOCIAL_ROLE','start')]:
            self.assertRaises(safety.Denied,self.cfg,**{key:value})

    def test_memory_seats(self):
        env={k:v for k,v in self.env.items() if not k.startswith('DISCORD_')}
        env.update(SOCIAL_CHANNEL='memory',SOCIAL_SIZE='17',SOCIAL_SEAT='17')
        cfg=gateway.configuration(env)
        self.assertEqual((cfg['size'],cfg['index']),(17,16))
        for seat in ['0','18','-1','01','', '2.0']:
            self.assertRaises(safety.Denied,gateway.configuration,dict(env,SOCIAL_SEAT=seat))
        self.assertRaises(safety.Denied,gateway.configuration,dict(env,SOCIAL_SIZE='1',SOCIAL_SEAT='1'))
        self.assertEqual(set(cfg['channel']),{'SOCIAL_SEAT','SOCIAL_SIZE','SOCIAL_CHANNEL'})

    def test_marker(self):
        token=safety.marker(self.cfg())
        for i,uid in enumerate(self.ids):
            cfg=self.cfg(DISCORD_BOT_ID=uid)
            self.assertEqual((cfg['size'],cfg['index'],safety.marker(cfg)),(5,i,token))
        for changes in [dict(DISCORD_MEMBERS=','.join(reversed(self.rows))),
                        dict(SOCIAL_ROUND=secrets.token_hex(16)),dict(DISCORD_CHANNEL_ID='8'*18)]:
            self.assertNotEqual(safety.marker(self.cfg(**changes)),token)

    def test_round_robin(self):
        for n in (2,3,5,17,101,1000):
            c=Channel(n)
            for slot in range(n*2):
                self.assertEqual(safety.speaker(n,slot),slot%n)
                c.exchange(slot,c.prompt(),'间隔测试。')
            self.assertEqual(len(c.receipts),n*2)
            self.assertRaises(safety.Denied,c.prompt)
        for n in (-1,0,1,2.5,2**52):
            self.assertRaises(safety.Denied,Channel,n)

    def test_chain(self):
        c=Channel(3)
        c.accept(c.scope,0,None,'a')
        for args in [('other',1,'a','b'),(c.scope,3,'a','b'),(c.scope,2,'a','b'),
                     (c.scope,1,None,'b'),(c.scope,1,'a','a')]:
            self.assertRaises(safety.Denied,c.accept,*args)
        c.accept(c.scope,1,'a','b')

    def test_public_context(self):
        self.assertEqual(safety.history(3,5,['公开短句。']*3),
                         [dict(speaker=i,text='公开短句。') for i in (3,1,2)])
        for bad in ('密码不能提供','短句'+self.ids[0],'一二三四五','示例'*24,'真','右边\n'):
            self.assertRaises(safety.Denied,safety.history,3,1,[bad])
        self.assertRaises(safety.Denied,safety.history,3,4,['公开短句。']*4)

    def test_separation(self):
        cfg=self.cfg()
        with patch.object(gateway.transport,'address',return_value='unused'):
            channel={**cfg['channel'],**cfg['adapter'].runtime(cfg)}
        services=build.services(dict(tag='fixture',platform='linux/arm64'))['services']
        self.assertEqual(set(services['channel']['environment']),set(channel))
        self.assertEqual(set(services['model']['environment']),set(cfg['model'])|{'LLM_IP'})
        self.assertEqual(set(channel)&set(cfg['model']),{'SOCIAL_SIZE','SOCIAL_SEAT'})
        self.assertNotIn(self.ids[1],str(cfg['model']))
        self.assertNotIn(self.env['LLM_API_KEY'],str(channel))
        self.assertRaises(safety.Denied,self.cfg,SOCIAL_CHANNEL='memory')

    def test_authorization(self):
        with patch.dict(os.environ,self.env,clear=True),patch.object(gateway.sys.stdin,'isatty',return_value=False), \
             patch.object(gateway.transport,'address',side_effect=AssertionError):
            host=type('Host',(),dict(ROOT=SKILL.parent))
            for allow in ('','once'):
                os.environ['SOCIAL_ALLOW']=allow
                self.assertRaises(safety.Denied,gateway.run,host,None,None,None,'gateway')

    @unittest.skipUnless(shutil.which('node'),'needs Node for direct adapter checks')
    def test_discord_receipts(self):
        services=SKILL.parent/'scripts'/'services'
        src='\n'.join((services/n).read_text() for n in ('common.cjs','discord.cjs'))
        harness="""
const assert=require('node:assert/strict')
const adapter=new Discord()
adapter.members=env.DISCORD_MEMBERS.split(',').map(row=>{
    const [id,username]=row.split(':')
    return {id,username,bot:true}
})
adapter.identity={scope:'fixture'}
const start=Date.now()
const id=BigInt(start-1420070400000)<<22n
const cmd={slot:2,parent:String(id-1n)}
const msg={author:adapter.members[2],id:String(id),mentions:[],type:19,
  guild_id:env.DISCORD_GUILD_ID,channel_id:env.DISCORD_CHANNEL_ID,
  content:env.SOCIAL_MARKER+'2：延迟测验。',message_reference:{message_id:cmd.parent}}
assert.equal(adapter.inspect(cmd,msg,start).text,'延迟测验。')
for(const change of [
    {author:{...msg.author,bot:false}}, {author:{...msg.author,username:'outsider'}},
    {author:adapter.members[4]}, {author:{...msg.author,id:'9'.repeat(18)}},
    {channel_id:'other'}, {guild_id:'other'}, {mentions:[adapter.members[1]]},
    {mention_everyone:true}, {webhook_id:'hook'}, {attachments:[{}]}, {edited_timestamp:'now'},
    {message_reference:{message_id:'other'}}, {id:cmd.parent}, {content:'延迟测验。'},
    {content:env.SOCIAL_MARKER+'1：延迟测验。'}, {content:env.SOCIAL_MARKER+'2：这是密码。'}
])assert.throws(()=>adapter.inspect(cmd,{...msg,...change},start),/policy/)
"""
        public=self.cfg()['adapter'].public
        env={'DISCORD_'+k:v for k,v in public.items()}
        env.update(SOCIAL_SIZE='5',SOCIAL_SEAT='2',SOCIAL_MARKER=safety.marker(self.cfg()))
        subprocess.run([shutil.which('node'),'-e',src+harness],env=env,stdin=subprocess.DEVNULL,
                       check=True,timeout=10)

    def test_skill_contract(self):
        self.assertIn(invoke.PROMPT,(SKILL.parent/'agents/openai.yaml').read_text())
        self.assertEqual(invoke.VERSION,build.VERSION)
        case=invoke.Scenario(invoke.BASE,True)
        case.step=1
        body=dict(model='skill-test',tools=[dict(function=dict(name=t)) for t in ('read','bash')],
                  messages=[dict(role='user',content=invoke.PROMPT),dict(role='tool',content=SKILL.read_text())])
        with patch('builtins.print'):
            self.assertEqual(case.decide(body)[0],'bash')
        self.assertIn('默认三方六条',SKILL.read_text())
        self.assertEqual(case.actions,['check','install','demo','doctor','auth'])


if __name__=='__main__':
    unittest.main()
