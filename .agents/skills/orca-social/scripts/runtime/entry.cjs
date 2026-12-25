const {post,side,bus}=require('./wire.cjs')
const {incoming,send}=require('./model.cjs')
const fs=require('node:fs')
require('./avatar.cjs')

async function turn(){
  const {text}=await incoming()
  if(typeof text!=='string'||!/^[\u4e00-\u9fff，。！？、；：]{3,110}$/u.test(text)) throw Error()
  const r=await post(bus,{side,id:'once',text},AbortSignal.timeout(process.env.SOCIAL_EMULATED==='1'?110000:30000))
  if(r.error||r.id!=='once'||r.side!==side||fs.readdirSync('/sandbox').length) throw Error()
  send({kind:'done',answer:r.answer,audit:r.audit})
}
async function main(){
  await new Promise(resolve=>setImmediate(resolve))
  if(Object.keys(require('os').networkInterfaces()).join()!=='lo'||
     fs.existsSync('/var/run/docker.sock')||process.getuid()!==10001) throw Error()
  const code=await new Promise(resolve=>{
    const soc=require('net').connect(443,'192.0.2.1')
    soc.on('error',e=>resolve(e.code))
    soc.on('connect',()=>{soc.destroy();resolve('unexpected')})
  })
  if(code!=='ENETUNREACH') throw Error()
  send({kind:'isolated',side})
  for(let n=0;n<2;n++) await turn()
}
main().then(()=>process.stdout.write('',()=>process.exit(0))).catch(()=>process.exit(1))
