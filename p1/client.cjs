// Local channel harness only. Never interpret a message body as a control packet.
const {post,control,read}=require('./wire.cjs')
read(process.stdin,1048576).then(async data=>{
  const one=x=>post(control,x,AbortSignal.timeout(36000))
  const out=Array.isArray(data)?await Promise.all(data.map(one)):await one(data)
  console.log(JSON.stringify(out))
}).catch(()=>{console.error('gateway unavailable');process.exitCode=1})
