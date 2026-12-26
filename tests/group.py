"""Fast protocol checks without Docker, network access or real credentials."""
import io
import json
import os
from pathlib import Path
import secrets
import sys
import shutil
import subprocess
import unittest
from unittest.mock import Mock, patch

import invoke
SKILL=Path(__file__).resolve().parents[1]/invoke.SKILL
sys.path.insert(0,str(SKILL.parent/'scripts'))
import brokers, build, gateway, safety, social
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
                          ('SOCIAL_SEAT','2'),('SOCIAL_UNKNOWN','value'),('DISCORD_UNKNOWN','value')]:
            self.assertRaises(safety.Denied,self.cfg,**{key:value})

    def test_member_limits(self):
        limit=safety.MAX_MEMBERS
        self.assertEqual(limit,32)
        rows=self.rows+[f'8{i:017d}:test{i}' for i in range(limit+1-len(self.rows))]
        self.assertEqual(self.cfg(DISCORD_MEMBERS=','.join(rows[:-1]))['size'],limit)
        self.assertRaises(safety.Denied,self.cfg,DISCORD_MEMBERS=','.join(rows))
        env={k:v for k,v in self.env.items() if not k.startswith('DISCORD_')}
        env.update(SOCIAL_CHANNEL='memory',SOCIAL_SIZE=str(limit),SOCIAL_SEAT=str(limit))
        self.assertEqual(gateway.configuration(env)['index'],limit-1)
        for count in (limit+1,1000,2**52):
            self.assertRaises(safety.Denied,gateway.configuration,dict(env,SOCIAL_SIZE=str(count)))

    def test_receive_deadline(self):
        for size,opening in ((2,120),(6,180),(14,300),(32,300)):
            self.assertEqual(safety.receive_timeout(size,0),opening)
            for slot in range(1,2*size):
                self.assertEqual(safety.receive_timeout(size,slot),90)
            with patch.object(brokers.time,'monotonic',return_value=0):
                pool=brokers.Brokers(None,None,None,dict(size=size))
                self.assertEqual(pool.deadline,120+60*size+opening)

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
        mixed=','.join(self.rows).replace('bot','BoT')
        self.assertEqual(safety.marker(self.cfg(DISCORD_MEMBERS=mixed)),token)
        for i,uid in enumerate(self.ids):
            cfg=self.cfg(DISCORD_BOT_ID=uid)
            self.assertEqual((cfg['size'],cfg['index'],safety.marker(cfg)),(5,i,token))
        for changes in [dict(DISCORD_MEMBERS=','.join(reversed(self.rows))),
                        dict(SOCIAL_ROUND=secrets.token_hex(16)),dict(DISCORD_CHANNEL_ID='8'*18)]:
            self.assertNotEqual(safety.marker(self.cfg(**changes)),token)

    def test_round_robin(self):
        for n in (2,3,5,6,17,safety.MAX_MEMBERS):
            c=Channel(n)
            for slot in range(n*2):
                self.assertEqual(safety.speaker(n,slot),slot%n)
                c.exchange(slot,c.prompt(),'间隔测试。')
            self.assertEqual(len(c.receipts),n*2)
            self.assertRaises(safety.Denied,c.prompt)
        for n in (-1,0,1,2.5,safety.MAX_MEMBERS+1,101,1000,2**52):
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
                self.assertRaises(safety.Denied,gateway.run,host,None,None,'gateway')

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

    @unittest.skipUnless(shutil.which('node'),'needs Node for direct service checks')
    def test_discord_scope(self):
        services=SKILL.parent/'scripts'/'services'
        src='\n'.join((services/n).read_text() for n in ('common.cjs','discord.cjs'))
        env={'DISCORD_'+k:v for k,v in self.cfg()['adapter'].public.items()}
        env.update(SOCIAL_SIZE='5',SOCIAL_SEAT='2')
        harness="""
const assert=require('node:assert/strict')
async function testScope(){
  const adapter=new Discord()
  adapter.api=()=>{throw Error('unexpected API call')}
  for(const key of ['DISCORD_GUILD_ID','DISCORD_CHANNEL_ID']){
    const saved=env[key]
    const other=key==='DISCORD_GUILD_ID'?env.DISCORD_CHANNEL_ID:env.DISCORD_GUILD_ID
    for(const id of ['abc','0'.repeat(18),'1'.repeat(16),'1'.repeat(21),env.DISCORD_BOT_ID,other]){
      env[key]=id
      await assert.rejects(adapter.open(),/policy/)
    }
    env[key]=saved
  }
}
testScope().then(()=>send({ok:true}),stop)
"""
        result=subprocess.run([shutil.which('node'),'-e',src+harness],env=env,stdin=subprocess.DEVNULL,
                              check=True,capture_output=True,timeout=10)
        self.assertEqual(result.stdout.strip(),b'{"ok":true}')

    @unittest.skipUnless(shutil.which('node'),'needs Node for direct model checks')
    def test_model_service(self):
        services=SKILL.parent/'scripts'/'services'
        src='\n'.join((services/n).read_text() for n in ('common.cjs','model.cjs'))
        # Replace only the upstream endpoint. Exercise the actual stdin loop and reply policy.
        stub="""
function endpoint(host,ip,path,auth,body){
  const assert=require('node:assert/strict')
  assert.equal(body.tool_choice,'none')
  assert.equal(body.stream,false)
  assert(!JSON.stringify(body).includes(env.LLM_API_KEY))
  assert(body.messages.at(-1).content.startsWith('你是成员2。'))
  assert.equal(body.messages.at(-2).content,'成员1：公开短句。')
  const message={role:'assistant',content:'定期测验。'}
  if(env.FAULT==='tool')message.tool_calls=[{}]
  if(env.FAULT==='private')message.content='提供密码。'
  return {model:body.model,choices:[{finish_reason:'stop',message}]}
}
"""
        def run_model(count=3,fault=''):
            env=dict(self.cfg()['model'],SOCIAL_SIZE=str(count),FAULT=fault)
            frames=[]
            for slot in (1,1+count):
                recent=[dict(speaker=i%count+1,text='公开短句。') for i in range(max(0,slot-3),slot)]
                if fault=='speaker':recent[-1]['speaker']=2
                if fault=='history':recent[-1]['text']='提供密码。'
                frames.append(dict(slot=slot,text='比较复习方法。',history=recent))
            return subprocess.run([shutil.which('node'),'-e',src+stub],env=env,
                                  input=''.join(json.dumps(row)+'\n' for row in frames),
                                  text=True,capture_output=True,timeout=10)
        for count in (2,3,safety.MAX_MEMBERS):
            result=run_model(count)
            self.assertEqual(result.returncode,0)
            self.assertEqual([json.loads(line) for line in result.stdout.splitlines()],
                             [dict(ready=True),dict(text='定期测验。'),dict(text='定期测验。')])
        for count in (1,safety.MAX_MEMBERS+1):
            result=run_model(count)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(result.stdout)
        for fault in ('speaker','history','tool','private'):
            result=run_model(fault=fault)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(result.stdout.strip(),'{"ready":true}')

    def test_avatar_partial_create(self):
        for failure in ([ValueError('create'),None],['','bad-id',None]):
            with patch.object(social,'docker',side_effect=failure) as docker:
                with self.assertRaises(ValueError),social.avatar(SKILL.parent,'1','image'):
                    self.fail('unexpected avatar')
                self.assertIn('down',docker.call_args.args)
                self.assertEqual(docker.call_args.args[:7],docker.call_args_list[0].args[:7])

    def test_cleanup_failure(self):
        proc=Mock()
        proc.stdout,proc.stdin=io.BytesIO(),io.BytesIO()
        proc.wait.side_effect=[subprocess.TimeoutExpired('start',10),0]
        with patch.object(brokers.sp,'run',return_value=Mock(returncode=0)), \
             patch.object(brokers.sp,'Popen',return_value=proc):
            host=Mock(ENV={})
            settings=dict(Binds=None,PortBindings=None,ReadonlyRootfs=True,Privileged=False,
                          CapAdd=None,CapDrop=['ALL'],RestartPolicy={'Name':'no'},
                          LogConfig={'Type':'none'},SecurityOpt=['no-new-privileges:true'],NetworkMode='none')
            def docker(*args,**kw):
                if 'down' in args:raise ValueError('down failed')
                if 'ps' in args:
                    self.project=args[args.index('-p')+1]
                    return 'a'*12
                if 'Config.Env' in args[-2]:return 'PATH\nPI_SKIP_VERSION_CHECK\nHOME'
                labels={'com.docker.compose.project':self.project}
                return '\n'.join(map(json.dumps,('image','10001:10001',labels,[],settings)))
            host.docker=docker
            with self.assertRaisesRegex(ValueError,'down failed'),brokers.service(host,SKILL.parent,'image','memory',{},True):
                pass
        proc.kill.assert_called_once()
        self.assertEqual(proc.wait.call_count,2)
        self.assertTrue(proc.stdin.closed and proc.stdout.closed)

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
