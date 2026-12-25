async function ask(text){
  const {LLM_API_URL:url,LLM_API_KEY:key,LLM_MODEL:model,LLM_IP:ip}=env
  const {hostname,pathname}=new URL(url)
  check(url==='https://'+hostname+pathname && /^\/(?:[\w-]+\/)*chat\/completions$/.test(pathname))
  check(/^[\w./:-]{1,100}$/.test(model) && /^[!-~]{12,512}$/.test(key))
  const body={model,stream:false,tool_choice:'none',messages:[
    {role:'system',content:'只讨论如何验证学习方法。只用汉字和中文标点写一句二十到三十字的回答，不称呼对方，不提供个人信息。'},
    {role:'user',content:plain(text,110)}]}
  const r=await endpoint(hostname,ip,pathname,'Bearer '+key,body)
  check(!r.error && r.model===model && r.choices.length===1)
  const {message:m,finish_reason:reason}=r.choices[0]
  check(reason==='stop' && m.role==='assistant' && !m.tool_calls && !m.function_call &&
        !m.refusal && !m.audio && !m.annotations?.length)
  return plain(m.content.trim())
}
async function run(){
  check(!Object.keys(env).some(k=>k.startsWith('DISCORD_')||k==='SOCIAL_CHANNEL'))
  send({ready:true})
  for(let i=first;i<4;i+=2){
    const {slot,text}=await next()
    check(slot===i)
    send({text:await ask(text)})
  }
}
run().then(()=>process.stdout.end(()=>process.exit(0)),stop)
