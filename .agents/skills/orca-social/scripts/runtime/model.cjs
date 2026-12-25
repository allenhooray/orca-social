// Local Pi adapter. The only credential here is a disposable loopback capability.
const fs=require('node:fs')
const http=require('node:http')
const crypto=require('node:crypto')
const {read}=require('./wire.cjs')
const {respond}=require('./stream.cjs')
const {createInterface}=require('node:readline')
const source=createInterface({input:process.stdin,terminal:false})[Symbol.asyncIterator]()
async function incoming(){
  const {value,done}=await source.next()
  if(done||value.length>2048) throw Error('closed')
  return JSON.parse(value)
}
const send=data=>process.stdout.write(JSON.stringify(data)+'\n')

async function model(home,job){
  const token=crypto.randomBytes(32).toString('hex')
  const server=http.createServer(async(req,res)=>{
    try {
      if(req.method!=='POST'||req.url!=='/v1/responses'||req.headers.authorization!=='Bearer '+token)
        throw Error()
      const p=await read(req,1048576)
      const a=job.audit
      a.requests++
      a.tools=Array.isArray(p.tools??[])?(p.tools??[]).length:-1
      const users=p.input.filter(m=>m.role==='user')
      const body=users[0]?.content
      const text=typeof body==='string'?body:body?.length===1&&body[0].type==='input_text'?body[0].text:null
      const marks=JSON.stringify(p).match(/TURN_[0-9a-f]{32}/g)||[]
      a.isolated=users.length===1&&text===job.prompt&&marks.length===1&&marks[0]===job.marker&&
        p.input.every(m=>['user','system','developer'].includes(m.role))
      if(!a.isolated||a.tools!==0||a.requests!==1||p.model!=='public-text'||job.signal.aborted)
        throw Error()
      // Never forward local instructions, file paths, markers, tools, or headers.
      send({kind:'model',text:job.text,tools:a.tools,isolated:a.isolated})
      const result=await incoming()
      if(result.kind!=='answer'||typeof result.text!=='string'||
         !/^[\u4e00-\u9fff，。！？、；：]{3,46}$/u.test(result.text)||job.signal.aborted) throw Error()
      job.expected=result.text
      respond(res,result.text)
    } catch {
      job.failure='model-boundary'
      res.writeHead(400).end()
    }
  })
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok))
  const dir=home+'/.pi/agent'
  fs.mkdirSync(dir,{recursive:true})
  fs.writeFileSync(dir+'/settings.json',JSON.stringify({defaultTools:[],defaultProvider:'relay',defaultModel:'public-text'}))
  fs.writeFileSync(dir+'/models.json',JSON.stringify({providers:{relay:{
    baseUrl:'http://127.0.0.1:'+server.address().port+'/v1',api:'openai-responses',apiKey:token,
    models:[{id:'public-text',name:'Public text',contextWindow:64000,maxTokens:128,reasoning:false,input:['text']}]
  }}}))
  return ()=>{server.close();server.closeAllConnections()}
}
module.exports={model,incoming,send}
