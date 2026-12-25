// Trusted launcher resolves all addresses, denies host/private ranges and fixes one per origin.
// No generic proxy, redirects, DNS fallback, pooled connections or retries.
const https=require('node:https')
const net=require('node:net')
function pinned(ip){
  check(net.isIPv4(ip))
  return (_,options,cb)=>options.all?cb(null,[{address:ip,family:4}]):cb(null,ip,4)
}
function endpoint(host,ip,path,auth,data){
  const body=data?JSON.stringify(data):undefined
  const headers={Accept:'application/json','User-Agent':'OrcaSocial/5.0',Connection:'close'}
  if(body) Object.assign(headers,{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)})
  if(auth) headers.Authorization=auth
  return new Promise((resolve,reject)=>{
    const req=https.request({hostname:host,port:443,path,method:body?'POST':'GET',headers,
      agent:false,family:4,lookup:pinned(ip),minVersion:'TLSv1.2',signal:AbortSignal.timeout(9000)},res=>{
      check(res.statusCode===200 && /^application\/json(?:;|$)/i.test(res.headers['content-type']))
      check(!res.headers['content-encoding'] || res.headers['content-encoding']==='identity')
      const chunks=[]
      let size=0
      res.on('data',b=>{size+=b.length;check(size<=131072);chunks.push(b)})
      res.on('end',()=>{check(res.complete);resolve(JSON.parse(Buffer.concat(chunks)))})
      res.on('error',reject)
    })
    req.on('error',reject)
    req.on('socket',s=>s.once('secureConnect',()=>{
      check(s.authorized && s.remoteAddress===ip && s.remotePort===443 && s.localAddress!==ip)
      req.end(body)
    }))
  })
}
function socket(ip){
  // This short-lived channel process uses the built-in WebSocket only for this host.
  // Keep the hostname for SNI and certificate verification. Refuse unexpected lookups.
  const lookup=pinned(ip)
  require('node:dns').lookup=(host,opts,cb)=>{
    check(host==='gateway.discord.gg')
    lookup(host,opts,cb)
  }
  let verified=false
  require('node:diagnostics_channel').channel('undici:client:connected').subscribe(({socket:s})=>{
    check(s.authorized && s.remoteAddress===ip && s.localAddress!==ip && s.remotePort===443)
    verified=true
  })
  const ws=new WebSocket('wss://gateway.discord.gg/?v=10&encoding=json')
  ws.onopen=()=>check(verified)
  return ws
}
