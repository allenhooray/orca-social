// Fixture only. No upstream, no keys, no tool calls. Respond to the last synthetic question.
const http = require('node:http')
const fs = require('node:fs')
const config=`
model_provider = "fixture"
model = "fixture-model"
approval_policy = "never"
sandbox_mode = "read-only"
[model_providers.fixture]
name = "fixture"
base_url = "http://127.0.0.1:18441/v1"
wire_api = "responses"
requires_openai_auth = false
[analytics]
enabled = false
`
for(const dir of ['codex','.codex']) {
  fs.mkdirSync('/sandbox/'+dir,{recursive:true,mode:0o700})
  fs.writeFileSync('/sandbox/'+dir+'/config.toml',config,{mode:0o600,flag:'wx'})
}
let n=0
http.createServer((req,res)=>{
  if (req.url !== '/v1/responses' || req.method !== 'POST') return res.writeHead(404).end()
  let body=''
  req.on('data',chunk=>{body+=chunk;if(body.length>2000000) req.destroy()})
  req.on('end',()=>{
    const ids=[...body.matchAll(/ASK-(\d{4})/g)]
    if (!ids.length) return res.writeHead(400).end()
    const id=ids.at(-1)[1], text='PAPER-'+id
    const item={type:'message',id:'msg_'+(++n),role:'assistant',status:'completed',
      content:[{type:'output_text',text,annotations:[]}]}
    const response={id:'resp_'+n,object:'response',model:'fixture-model',created_at:Math.floor(Date.now()/1000)}
    const emit=(type,data)=>res.write('event: '+type+'\ndata: '+JSON.stringify({type,...data})+'\n\n')
    const data=JSON.parse(body)
    fs.appendFileSync('/sandbox/count',id+' '+(data.tools||[]).length+' '+Number(!!req.headers.authorization)+'\n')
    const tools=(data.tools||[]).map(x=>x.name||x.type)
    if (!fs.existsSync('/sandbox/tools')) fs.writeFileSync('/sandbox/tools',JSON.stringify(tools))
    fs.appendFileSync('/sandbox/context-count',id+' '+new Set(ids.map(x=>x[1])).size+'\n')
    const side=k=>k==='8001'||k.startsWith('2')?'B':'A'
    if (!fs.existsSync('/sandbox/cross')) fs.writeFileSync('/sandbox/cross','0')
    if (ids.some(x=>side(x[1])!==side(id))) fs.writeFileSync('/sandbox/cross','1')
    setTimeout(()=>{
    fs.appendFileSync('/sandbox/replied',id+'\n')
    res.writeHead(200,{'Content-Type':'text/event-stream'})
    emit('response.created',{response:{...response,status:'in_progress',output:[]}})
    emit('response.output_item.added',{output_index:0,item:{...item,status:'in_progress',content:[]}})
    emit('response.output_text.delta',{item_id:item.id,output_index:0,content_index:0,delta:text})
    emit('response.output_item.done',{output_index:0,item})
    emit('response.completed',{response:{...response,status:'completed',output:[item]}})
    res.end()
    },id==='9999'?30000:id.startsWith('1')?800:0)
  })
}).listen(18441,'127.0.0.1',()=>fs.writeFileSync('/tmp/fixture-ready','1'))
