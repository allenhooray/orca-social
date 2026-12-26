// Adapter contract: open -> verified identity, send/receive -> normalized receipt, close.
async function run(){
  check(!Object.keys(env).some(k=>k.startsWith('LLM_')))
  const adapter=new (new Map([['discord',Discord],['memory',Memory]]).get(env.SOCIAL_CHANNEL))()
  const seen=new Set()
  let parent=null,last=0
  try {
    const identity=await adapter.open()
    check(identity.size===size && identity.index===index && adapter.member(index)===identity.self)
    send({ready:true,identity})
    for(let slot=0;slot<total;slot++){
      const cmd=await next()
      const local=slot%size===index
      check(cmd.slot===slot && cmd.parent===parent && (cmd.text!==undefined)===local)
      const request={slot,parent}
      if(local){
        await new Promise(ok=>setTimeout(ok,Math.max(0,last+2000-performance.now())))
        request.text=plain(cmd.text)
      }
      const receipt=local?await adapter.send(request):await adapter.receive(request)
      check(receipt.parent===parent && !seen.has(receipt.id) && typeof receipt.id==='string' &&
            /^[a-zA-Z0-9_-]{1,64}$/.test(receipt.id) &&
            receipt.author===adapter.member(slot%size) && receipt.scope===identity.scope &&
            receipt.slot===slot && (!local||receipt.text===cmd.text))
      plain(receipt.text)
      parent=receipt.id
      seen.add(parent)
      last=performance.now()
      send({id:parent,text:receipt.text})
    }
  }finally{await adapter.close()}
}
run().then(()=>process.stdout.end(()=>process.exit(0)),stop)
