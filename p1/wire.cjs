const http = require('node:http')
const fs = require('node:fs')
const side = process.env.SIDE
if (!['a','b'].includes(side)) throw Error('side')
const peer = side === 'a' ? 'b' : 'a'
const control = '/tmp/channel.sock', bus = '/bus/text.sock'

async function read(stream, limit = 32768) {
  let size = 0, chunks = []
  for await (const chunk of stream) {
    size += chunk.length
    if (size > limit) throw Error('size')
    chunks.push(chunk)
  }
  return JSON.parse(Buffer.concat(chunks).toString())
}
function listen(socket, handle) {
  fs.rmSync(socket,{force:true})
  process.umask(0o077)
  http.createServer(async (req,res) => {
    try {
      if(req.method !== 'POST' || req.url !== '/') throw Error()
      const result = await handle(await read(req),res)
      res.end(JSON.stringify(result))
    } catch { res.end('{"error":"invalid"}') }
  }).listen(socket)
}
function post(socketPath,data,signal) {
  return new Promise((resolve,reject) => {
    const req = http.request({socketPath,method:'POST',signal,agent:false},
      res=>read(res,131072).then(resolve,reject))
    req.on('error',reject)
    req.end(JSON.stringify(data))
  })
}
module.exports={read,listen,post,side,peer,control,bus}
