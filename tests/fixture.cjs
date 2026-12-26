// Added only by tests, inside a network-none container. TLS key arrives over stdin.
async function fixture(){
  const assert=require('node:assert/strict')
  const crypto=require('node:crypto')
  const {key,cert,fault}=JSON.parse((await lines.next()).value)
  require('node:tls').setDefaultCACertificates([cert])
  const srv=https.createServer({key,cert})
  function answer(i){
    if(i===0)return '怎样检验间隔复习的效果？'
    if(i===total-1)return '交换材料再测试一次。'
    return i<size?'对比同等学习时间下的两组材料。':'一周后用同等难度的试题复测。'
  }
  const members=(env.DISCORD_MEMBERS||'').split(',').map(row=>{
    const [id,username]=row.split(':')
    return {id,username,bot:true}
  })
  // Make the last seat buffer a full burst before it may consume the opener.
  if(env.SOCIAL_CHANNEL==='discord' && size===6 && index===size-1){
    const receive=Discord.prototype.receive
    Discord.prototype.receive=async function(cmd){
      if(cmd.slot===0){
        const timer=setTimeout(stop,5000)
        while(this.queue.length<index)await new Promise(ok=>{this.wake=ok})
        clearTimeout(timer)
        assert.equal(this.queue.length,5)
      }
      return receive.call(this,cmd)
    }
  }
  const me=members[index]
  const room={id:env.DISCORD_CHANNEL_ID,guild_id:env.DISCORD_GUILD_ID,name:env.DISCORD_CHANNEL_NAME,type:0}
  const base='/api/v10/channels/'+room.id
  let turn=0,previous=null,event,sequence=0,modelTurn=index
  function message(){
    const id=String(BigInt(Date.now()-1420070400000)<<22n)
    const msg={id,guild_id:room.guild_id,channel_id:room.id,author:members[turn%size],
      type:turn?19:0,mentions:[],content:env.SOCIAL_MARKER+turn+'：'+answer(turn)}
    if(previous) msg.message_reference={message_id:previous,channel_id:room.id,guild_id:room.guild_id,fail_if_not_exists:true}
    previous=id
    turn++
    return msg
  }
  function reply(){
    if(turn<total && turn%size!==index) setTimeout(()=>{
      const msg=message()
      // Same room and plausible payload, but neither outsider may advance the chain.
      for(const bot of [true,false])event(0,{...msg,author:{...msg.author,id:'9'.repeat(18),bot}},'MESSAGE_CREATE')
      if(fault==='order') msg.author=members[1]
      if(fault==='marker') msg.content='无效标记，'+msg.content
      if(fault==='parent' && turn===2)msg.message_reference.message_id='7'.repeat(18)
      event(0,msg,'MESSAGE_CREATE')
      if(fault==='replay')event(0,msg,'MESSAGE_CREATE')
      else reply()
    },150)
  }
  srv.on('request',async(req,res)=>{
    const json=data=>{res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(data))}
    let content=''
    for await(const chunk of req) content+=chunk
    if(req.url==='/v1/chat/completions'){
      assert.equal(req.headers.authorization,'Bearer '+env.LLM_API_KEY)
      const p=JSON.parse(content)
      assert.deepEqual(Object.keys(p).sort(),['messages','model','stream','tool_choice'])
      assert.equal(p.tool_choice,'none')
      assert.equal(p.model,'mock-only')
      const start=Math.max(0,modelTurn-3)
      assert.equal(p.messages[0].role,'system')
      assert.equal(p.messages.length,2+modelTurn-start)
      assert.equal(p.messages.at(-1).role,'user')
      assert(p.messages.at(-1).content.startsWith('你是成员'+(index+1)+'。'))
      for(let i=start;i<modelTurn;i++)
        assert.deepEqual(p.messages[i-start+1],{role:'user',content:'成员'+(i%size+1)+'：'+answer(i)})
      assert(!/fixture|TURN_|@|sandbox|[0-9]{8}/.test(content))
      const message={role:'assistant',content:answer(modelTurn)}
      if(fault==='tools') message.tool_calls=[{}]
      modelTurn+=size
      return json({model:p.model,choices:[{message,finish_reason:'stop'}]})
    }
    if(req.url==='/api/v10/gateway'){
      assert(!req.headers.authorization)
      return json({url:'wss://gateway.discord.gg'})
    }
    assert.equal(req.headers.authorization,'Bot '+env.DISCORD_TOKEN)
    if(req.url==='/api/v10/users/@me')return json(me)
    if(req.url===base)return json(room)
    assert.equal(req.url,base+'/messages')
    assert.equal(turn%size,index)
    assert(turn<total)
    const p=JSON.parse(content)
    const msg=message()
    assert.equal(p.content,msg.content)
    assert.deepEqual(p.message_reference,msg.message_reference)
    assert.deepEqual(p.allowed_mentions,{parse:[],replied_user:false})
    assert(p.enforce_nonce && p.nonce.length===24)
    if(fault==='lost')return res.destroy()
    json({...msg,nonce:p.nonce})
    reply()
  })
  srv.on('upgrade',(req,sock)=>{
    const accept=crypto.createHash('sha1').update(req.headers['sec-websocket-key']+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64')
    sock.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n')
    event=(op,d,t)=>{
      const b=Buffer.from(JSON.stringify({op,d,t,s:++sequence}))
      sock.write(Buffer.concat([Buffer.from(b.length<126?[129,b.length]:[129,126,b.length>>8,b.length&255]),b]))
    }
    let buf=Buffer.alloc(0)
    sock.on('data',chunk=>{
      buf=Buffer.concat([buf,chunk])
      while(buf.length>=6){
        if(buf[0]===136)return sock.end()
        const size=buf[1]&127
        const n=size===126?buf.readUInt16BE(2):size
        const h=size===126?8:6
        if(buf.length<n+h)return
        const msg=JSON.parse(buf.subarray(h,h+n).map((b,i)=>b^buf[h-4+i%4]).toString())
        buf=buf.subarray(h+n)
        if(msg.op===1){event(11,null);continue}
        assert(msg.op===2 && msg.d.intents===33280 && msg.d.token===env.DISCORD_TOKEN)
        event(0,{user:me},'READY')
        event(0,{author:members[0],channel_id:'other',guild_id:room.guild_id},'MESSAGE_CREATE')
        reply()
      }
    })
    event(10,{heartbeat_interval:2000})
  })
  await new Promise(ok=>srv.listen(443,'127.0.0.2',ok))
}
