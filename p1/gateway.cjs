const fs=require('node:fs')
const {createHmac,timingSafeEqual,randomUUID}=require('node:crypto')
const {listen,post,side,peer,bus,control}=require('./wire.cjs')
const file='/state/ledger.json'
const humans=['alice','bob']
const validId=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,64}$/.test(x)
const safe=x=>typeof x==='string'&&x.trim()&&!/[\p{Cc}\p{Cf}@＠]|https?:\/\/|www\.|BEGIN PRIVATE KEY|\bsk-[\w-]{10,}/iu.test(x)
let key=null, busy=null, epoch=0, mutual=false, lastAudit=null
const reject=error=>({error})

// Single writer, one gateway per volume. Never store prompts, answers or keys.
function load() {
  const s=JSON.parse(fs.readFileSync(file,'utf8'))
  if(s.side!==side||!Array.isArray(s.rows)||typeof s.enabled!=='boolean'||
     s.rows.some(r=>![r.root,r.event,r.message].every(validId)||!Number.isSafeInteger(r.time)||
       !['held','intent'].includes(r.stage))) throw Error('state')
  return s
}
function save(s) {
  const fd=fs.openSync(file+'.next','w',0o600)
  try{fs.writeFileSync(fd,JSON.stringify(s));fs.fsyncSync(fd)} finally{fs.closeSync(fd)}
  fs.renameSync(file+'.next',file)
  const dir=fs.openSync('/state','r')
  try{fs.fsyncSync(dir)} finally{fs.closeSync(dir)}
}
function lock() {
  epoch++
  key=null
  mutual=false
  busy?.abort()
}
function status() {
  const s=load()
  return {side,enabled:!!key&&s.enabled,mutual,busy:!!busy,held:s.rows.length,
    intents:s.rows.filter(r=>r.stage==='intent').length,lastAudit}
}
function verify(packet) {
  if(!key) return reject('off')
  if(typeof packet.body!=='string'||typeof packet.mac!=='string'||!/^[0-9a-f]{64}$/.test(packet.mac)||
     !timingSafeEqual(Buffer.from(packet.mac,'hex'),createHmac('sha256',key).update(packet.body).digest()))
    return reject('signature')
  let x
  try{x=JSON.parse(packet.body)}catch{return reject('format')}
  if(!x||x.tenant!=='fiction'||x.channel!=='paper'||x.kind!=='text'||x.target!==side||
     ![x.root,x.event,x.message].every(validId)||!safe(x.text)||x.text.length>1000)
    return reject('scope')
  if(!Number.isSafeInteger(x.at)||x.at>Date.now()||Date.now()-x.at>=120000) return reject('expired')
  // The mock channel attests the root's author, initial target and immutable timestamp.
  if(!humans.includes(x.author)) return reject('identity')
  if(x.turn===0){
    if(x.actor!==x.author||x.first!==side||x.parent!==null||x.message!==x.root) return reject('identity')
  } else if(x.turn===1){
    if(!mutual||x.first!==peer||x.actor!==peer||x.parent!==x.root||x.message===x.root)
      return reject('peer')
  } else return reject('round')
  return {event:x}
}
function reserve(s,x,now) {
  if(!s.enabled) return 'off'
  s.rows=s.rows.filter(r=>now-r.time<86400000)
  if(s.rows.some(r=>r.event===x.event||r.message===x.message||r.root===x.root)) return 'duplicate'
  if(busy) return 'busy'
  if(s.rows.length>=30||s.rows.filter(r=>now-r.time<60000).length>=3) return 'rate'
  s.rows.push({event:x.event,message:x.message,root:x.root,time:now,stage:'held'})
}
async function receive(packet) {
  const parsed=verify(packet)
  if(parsed.error) return parsed
  const x=parsed.event,s=load(),now=Date.now()
  const reason=reserve(s,x,now)
  if(reason) return reject(reason)
  save(s)
  const id=randomUUID(),generation=epoch
  const controller=busy=new AbortController()
  const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(30000)])
  try {
    const result=await post(bus,{side,id,text:x.text},signal)
    if(!key||generation!==epoch||signal.aborted) return reject('cancelled')
    if(result.id!==id||result.side!==side) return reject('unavailable')
    lastAudit=result.audit
    if(result.error) return {error:result.error,audit:lastAudit}
    if(!lastAudit?.session||lastAudit.tools!==0||lastAudit.requests!==1||!lastAudit.isolated||
       !safe(result.answer)||result.answer.length>400) return reject('output')
    const current=load()
    const row=current.rows.find(r=>r.root===x.root&&r.event===x.event)
    if(!current.enabled||!row||row.stage!=='held'||Date.now()-x.at>=120000||Date.now()-now>=30000)
      return reject('stale')
    row.stage='intent'
    save(current)
    // Commit before handing a message to the transport. Lost ACKs are never retried.
    return {audit:lastAudit,reply:{tenant:'fiction',channel:'paper',kind:'text',event:randomUUID(),
      message:randomUUID(),actor:side,author:x.author,root:x.root,first:x.first,at:x.at,
      parent:x.message,turn:x.turn+1,target:!x.turn&&mutual?peer:null,text:result.answer}}
  } catch(err) {
    if(controller.signal.aborted) return reject('cancelled')
    if(signal.aborted) return reject('timeout')
    if(['ENOENT','ECONNREFUSED','ECONNRESET','EPIPE'].includes(err.code)) return reject('unavailable')
    throw err
  } finally {busy=null}
}
// Only this container's local harness can issue controls. Event text is never re-parsed.
async function handle(cmd) {
  try {
    switch(cmd.op){
      case 'init':
        if(fs.existsSync(file)) return reject('exists')
        save({side,enabled:false,rows:[]})
        return status()
      case 'enable': {
        if(busy||!(/^[a-f0-9]{64}$/.test(cmd.key))) return reject('invalid')
        const s=load()
        save({...s,enabled:true})
        key=Buffer.from(cmd.key,'hex')
        mutual=cmd.mutual===true
        epoch++
        return status()
      }
      case 'stop':
        lock()
        save({...load(),enabled:false})
        return status()
      case 'status': return status()
      case 'event': return await receive(cmd)
      default: return reject('invalid')
    }
  } catch {lock();return reject('state')}
}
if(require.main===module) listen(control,handle)
module.exports={reserve,safe}
