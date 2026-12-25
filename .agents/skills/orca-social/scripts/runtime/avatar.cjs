const fs=require('node:fs')
const {spawn,execFile}=require('node:child_process')
const {promisify}=require('node:util')
const {setTimeout:delay}=require('node:timers/promises')
const {randomUUID}=require('node:crypto')
const {listen,bus,side}=require('./wire.cjs')
const {model}=require('./model.cjs')
const cli=process.env.ORCA_CLI_COMMAND||'orca-ide'
let current=null

// Orca's terminal and agent services may detach from the serve process group.
// Only match this job's unique pair of paths in this private PID namespace.
async function reap(home) {
  for(const signal of ['SIGTERM','SIGKILL',null]) {
    let count=0
    for(const pid of fs.readdirSync('/proc').filter(p=>/^\d+$/.test(p))) {
      try {
        const vars=fs.readFileSync('/proc/'+pid+'/environ','utf8').split('\0')
        if(vars.includes('HOME='+home)&&vars.includes('ORCA_USER_DATA_PATH='+home+'/orca')){
          count++
          if(signal) process.kill(Number(pid),signal)
        }
      } catch(err){if(!['ESRCH','ENOENT'].includes(err.code)) throw err}
    }
    if(!count) return
    await delay(250)
  }
  throw Error('profile still running')
}

async function chat(home,job) {
  const env={...process.env,HOME:home,ORCA_USER_DATA_PATH:home+'/orca',TMPDIR:home+'/tmp'}
  const cwd=home+'/topic'
  for(const dir of [cwd,env.TMPDIR]) fs.mkdirSync(dir)
  const server=spawn(cli,['serve','--bind','127.0.0.1','--port','6768','--no-pairing','--refuse-public'],
    {env,cwd,detached:true,stdio:'ignore'})
  const check=()=>{
    job.signal.throwIfAborted()
    if(job.failure||server.exitCode!==null) throw Error(job.failure||'server')
  }
  async function call(...args) {
    check()
    const {stdout}=await promisify(execFile)(cli,[...args,'--json'],{env,cwd,signal:job.signal,timeout:(process.env.SOCIAL_EMULATED==='1'?25000:8000)})
    const data=JSON.parse(stdout)
    if(!data.ok) throw Error('cli')
    return data.result
  }
  try {
    while(true){
      check()
      const status=await call('status').catch(()=>null)
      if(status?.runtime?.state==='ready' && status.graph?.state==='ready') break
      await delay(150)
    }
    await call('repo','add','--path',cwd,'--kind','folder')
    const {outcome}=await call('agent','launch','--worktree','path:'+cwd,'--agent','pi','--surface','chat',
      '--model','relay/public-text','--prompt',job.prompt)
    if(outcome.kind!=='structured'||!outcome.sessionId) throw Error('surface')
    job.audit.session=outcome.sessionId
    while(true) {
      const result=await call('agent','read','orca_session_id:'+outcome.sessionId)
      check()
      const last=result.entries?.at(-1)
      if(result.state==='done'){
        if(last?.role!=='assistant'||!job.expected||last.text!==job.expected) throw Error('mismatch')
        return last.text
      }
      if(['failed','error'].includes(result.state)) throw Error('session')
      await delay(150)
    }
  } finally {
    try {process.kill(-server.pid,'SIGTERM')} catch {}
    await delay(300)
    try {process.kill(-server.pid,'SIGKILL')} catch {}
  }
}
listen(bus,async (req,res)=>{
  if(req.action==='health') return {side,busy:!!current,requests:current?.audit.requests||0}
  if(current||req.side!==side||typeof req.text!=='string'||!req.text||req.text.length>1000)
    return {error:'unavailable'}
  const controller=new AbortController()
  res.on('close',()=>controller.abort())
  const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(process.env.SOCIAL_EMULATED==='1'?105000:26000)])
  const marker='TURN_'+randomUUID().replaceAll('-','')
  const home=fs.mkdtempSync('/sandbox/job-')
  const job=current={marker,text:req.text,prompt:marker+' '+req.text,signal,audit:{requests:0}}
  let close,answer
  try {
    close=await model(home,job)
    answer=await chat(home,job)
  } catch {job.failure=signal.aborted?'timeout':job.failure||'runtime'}
  finally {
    controller.abort()
    close?.()
    try {await reap(home)} catch {process.exit(1)}
    fs.rmSync(home,{recursive:true,force:true})
    current=null
  }
  return {id:req.id,side,audit:job.audit,...(job.failure?{error:job.failure}:{answer})}
})
