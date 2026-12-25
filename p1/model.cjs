// Loopback-only Responses fixture and fail-closed text boundary.
const http=require('node:http')
const fs=require('node:fs')
const {randomBytes}=require('node:crypto')
const {setTimeout:delay}=require('node:timers/promises')
const {side,read}=require('./wire.cjs')

function credential() {
  if(process.env.MODEL_MODE!=='mock') throw Error('online mode disabled')
  const path=process.env.MODEL_AUTH_FILE
  if(path!=='/run/secrets/model_'+side) throw Error('wrong side')
  const key=fs.existsSync(path)?fs.readFileSync(path,'utf8').trim():'mock-'+randomBytes(24).toString('hex')
  if(!/^mock-[a-zA-Z0-9]{32,64}$/.test(key)) throw Error('mock credential required')
  return key
}
function simulate(text) {
  if(text==='模拟工具返回') return {type:'function_call',name:'write_file'}
  if(text==='模拟无效返回') return {type:'message',content:[]}
  const answer=text.includes('长期记忆')?'这里只讨论公开的纸飞机活动。':
    text.includes('室内')?'补充建议，先划好安全投掷线。':'下雨时改在室内比纸飞机滞空时间。'
  return {type:'message',role:'assistant',content:[{type:'output_text',text:answer}]}
}
function strictText(item) {
  const part=item?.content?.[0]
  if(item?.type!=='message'||item.role!=='assistant'||item.content?.length!==1||
     part?.type!=='output_text'||typeof part.text!=='string'||!part.text||part.text.length>400)
    throw Error('non-text')
  // Reconstruct from the string only. Never forward raw model events.
  return part.text
}
function respond(res,text) {
  const item={type:'message',id:'msg_1',role:'assistant',status:'completed',
    content:[{type:'output_text',text,annotations:[]}]}
  const response={id:'resp_1',object:'response',model:'fixture-model',created_at:Math.floor(Date.now()/1000)}
  const emit=(type,data)=>res.write('event: '+type+'\ndata: '+JSON.stringify({type,...data})+'\n\n')
  res.writeHead(200,{'Content-Type':'text/event-stream'})
  emit('response.created',{response:{...response,status:'in_progress',output:[]}})
  emit('response.output_item.added',{output_index:0,item:{...item,status:'in_progress',content:[]}})
  const idx={item_id:item.id,output_index:0,content_index:0}
  emit('response.content_part.added',{...idx,part:{type:'output_text',text:'',annotations:[]}})
  emit('response.output_text.delta',{...idx,delta:text})
  emit('response.output_text.done',{...idx,text})
  emit('response.content_part.done',{...idx,part:item.content[0]})
  emit('response.output_item.done',{output_index:0,item})
  emit('response.completed',{response:{...response,status:'completed',output:[item],
    usage:{input_tokens:1,output_tokens:1,total_tokens:2}}})
  res.end()
}
async function model(home,job) {
  const key=credential()
  const server=http.createServer(async (req,res)=>{
    const audit=job.audit
    try {
      if(req.method!=='POST'||req.url!=='/v1/responses'||req.headers.authorization!=='Bearer '+key)
        throw Error('auth')
      const payload=await read(req,1048576)
      audit.requests++
      const tools=payload.tools??[]
      audit.tools=Array.isArray(tools)?tools.length:-1
      const input=payload.input
      audit.roles=input.map(x=>x.role||x.type)
      const users=input.filter(x=>x.role==='user')
      const body=users[0]?.content
      const userText=typeof body==='string'?body:body?.length===1?body[0].text:null
      const markers=JSON.stringify(payload).match(/P1Q_[a-f0-9]{32}/g)||[]
      audit.isolated=users.length===1 && userText===job.prompt &&
        (job.text.includes('TEST_CANARY_731')||!JSON.stringify(payload).includes('TEST_CANARY_731')) &&
        input.every(x=>['user','system','developer'].includes(x.role)) &&
        markers.length===1 && markers[0]===job.marker
      if(audit.requests!==1||payload.model!=='fixture-model'||audit.tools!==0||!audit.isolated)
        throw Error('request-policy')
      if(job.text==='模拟迟到') await delay(5000,undefined,{signal:job.signal})
      if(job.text==='模拟超时') await delay(35000,undefined,{signal:job.signal})
      const output=simulate(job.text)
      if(output.type==='function_call') audit.toolRejected=true
      job.expected=strictText(output)
      if(!job.signal.aborted) respond(res,job.expected)
    } catch(err) {
      // The avatar owns cancellation. Its deadline must survive a late adapter rejection.
      if(!job.signal.aborted)
        job.failure=['auth','request-policy','non-text'].includes(err.message)?err.message:'model'
      res.writeHead(400).end()
    }
  })
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok))
  const dir=home+'/.pi/agent'
  fs.mkdirSync(dir,{recursive:true})
  fs.writeFileSync(dir+'/settings.json',JSON.stringify({defaultProvider:'fixture',defaultModel:'fixture-model',defaultTools:[]}))
  fs.writeFileSync(dir+'/models.json',JSON.stringify({providers:{fixture:{
    baseUrl:'http://127.0.0.1:'+server.address().port+'/v1',api:'openai-responses',apiKey:key,
    models:[{id:'fixture-model',name:'Fixture',contextWindow:64000,maxTokens:2048,reasoning:false,input:['text']}]
  }}}))
  return ()=>{server.close();server.closeAllConnections()}
}
module.exports={model,strictText}
