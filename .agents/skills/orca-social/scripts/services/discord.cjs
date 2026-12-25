class Discord {
  api(path,body){
    check(['/api/v10/gateway','/api/v10/users/@me',this.base,this.base+'/messages'].includes(path))
    check(!!body===(path===this.base+'/messages'))
    return endpoint('discord.com',env.DISCORD_IP,path,path==='/api/v10/gateway'?null:'Bot '+env.DISCORD_TOKEN,body)
  }
  async open(){
    this.base='/api/v10/channels/'+env.DISCORD_CHANNEL_ID
    this.identity={self:env.DISCORD_BOT_ID,peer:env.DISCORD_PEER_ID,
      scope:env.DISCORD_GUILD_ID+'/'+env.DISCORD_CHANNEL_ID}
    check((await this.api('/api/v10/gateway')).url.replace(/\/$/,'')==='wss://gateway.discord.gg')
    this.author(await this.api('/api/v10/users/@me'),true)
    const room=await this.api(this.base)
    check(room.type===0 && room.id===env.DISCORD_CHANNEL_ID && room.guild_id===env.DISCORD_GUILD_ID &&
      room.name===env.DISCORD_CHANNEL_NAME)
    this.queue=[]
    this.start=Date.now()
    const ws=this.ws=socket(env.DISCORD_WS_IP)
    ws.onerror=stop
    ws.onclose=stop
    return new Promise(resolve=>{
      const timer=setTimeout(stop,18000)
      ws.onmessage=({data})=>{
        check(typeof data==='string' && data.length<=262144)
        const {op,d,t,s}=JSON.parse(data)
        if(op===10){
          check(!this.interval && d.heartbeat_interval>=1000 && d.heartbeat_interval<=90000)
          this.interval=d.heartbeat_interval
          this.beat=setTimeout(()=>this.heartbeat(),this.interval/2)
          ws.send(JSON.stringify({op:2,d:{token:env.DISCORD_TOKEN,intents:512,
            properties:{os:'linux',browser:'orca-social',device:'orca-social'}}}))
          return
        }
        check(this.interval)
        if(op===11){this.waiting=false;return}
        if(op===1){this.heartbeat();return}
        check(op===0 && Number.isSafeInteger(s) && (this.seq===undefined || s>this.seq))
        this.seq=s
        if(t==='READY'){
          this.author(d.user,true)
          check(!this.ready)
          this.ready=true
          clearTimeout(timer)
          resolve(this.identity)
        }else if(t==='MESSAGE_CREATE' && this.ready && d.guild_id===env.DISCORD_GUILD_ID &&
          d.channel_id===env.DISCORD_CHANNEL_ID && d.author?.id===this.identity.peer){
          check(this.queue.length<4)
          this.queue.push(d)
          this.wake?.()
        }
      }
    })
  }
  author(user,local){
    check(user.bot===true && user.id===(local?this.identity.self:this.identity.peer) &&
      user.username.toLowerCase()===(local?env.DISCORD_BOT_NAME:env.DISCORD_PEER_NAME).toLowerCase())
  }
  heartbeat(){
    check(!this.waiting)
    this.waiting=true
    clearTimeout(this.beat)
    this.ws.send(JSON.stringify({op:1,d:this.seq??null}))
    this.beat=setTimeout(()=>this.heartbeat(),this.interval)
  }
  async send(cmd){
    const {slot,parent,text}=cmd
    const peer=this.identity.peer
    const msg={content:'<@'+peer+'> '+plain((slot?'':env.SOCIAL_MARKER)+text),
      allowed_mentions:{parse:[],users:[peer],replied_user:false},flags:4,enforce_nonce:true,
      nonce:require('node:crypto').createHash('sha256').update([env.SOCIAL_ROUND,this.identity.self,slot].join('/')).digest('hex').slice(0,24)}
    if(parent) msg.message_reference={message_id:parent,channel_id:env.DISCORD_CHANNEL_ID,
      guild_id:env.DISCORD_GUILD_ID,fail_if_not_exists:true}
    const start=Date.now()
    const result=await this.api(this.base+'/messages',msg)
    return this.inspect(cmd,result,start,msg)
  }
  async receive(cmd){
    if(!this.queue.length) await new Promise(ok=>{this.wake=ok})
    this.wake=null
    return this.inspect(cmd,this.queue.shift(),this.start)
  }
  inspect({slot,parent},r,start,sent){
    const local=!!sent
    const target=local?this.identity.peer:this.identity.self
    this.author(r.author,local)
    check(typeof r.id==='string' && /^\d{17,20}$/.test(r.id) && (!parent||BigInt(r.id)>BigInt(parent)))
    const created=Number(BigInt(r.id)>>22n)+1420070400000
    check(created>=start-3000 && created<=Date.now()+3000 && (!local||Date.now()-start<=18000))
    check(r.channel_id===env.DISCORD_CHANNEL_ID &&
      (r.guild_id===env.DISCORD_GUILD_ID || (local && r.guild_id===undefined)))
    check(r.type===(slot?19:0) && r.mentions.length===1 && r.mentions[0].id===target &&
      !r.mention_everyone && !r.webhook_id && !r.poll && !r.edited_timestamp && !r.tts)
    for(const k of ['attachments','embeds','sticker_items','components','mention_roles','message_snapshots'])
      check(r[k]===undefined || (Array.isArray(r[k]) && !r[k].length))
    const ref=r.message_reference
    check(!parent?!ref:ref?.message_id===parent && (ref.channel_id??r.channel_id)===r.channel_id &&
      (ref.guild_id??env.DISCORD_GUILD_ID)===env.DISCORD_GUILD_ID && !ref.type)
    if(local)check(r.content===sent.content && (r.nonce==null||r.nonce===sent.nonce))
    const prefix='<@'+target+'> '
    check(r.content.startsWith(prefix))
    const body=plain(r.content.slice(prefix.length))
    const marker=slot?'':env.SOCIAL_MARKER
    check(body.startsWith(marker))
    return {id:r.id,parent,text:plain(body.slice(marker.length)),author:r.author.id,target,scope:this.identity.scope}
  }
  close(){
    clearTimeout(this.beat)
    if(this.ws){this.ws.onclose=null;this.ws.close()}
  }
}
