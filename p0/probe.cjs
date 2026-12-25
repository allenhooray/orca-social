// Runs only inside the disposable, disconnected test container.
const fs = require('node:fs')
const {spawnSync} = require('node:child_process')
const read = p => fs.readFileSync(p,'utf8').trim()
const exec = (file,...args) => spawnSync(file,args,{encoding:'utf8',timeout:5000})
const print = obj => console.log(JSON.stringify(obj))
const orca = process.env.ORCA_CLI_COMMAND || 'orca-ide'
const cg = k => read('/sys/fs/cgroup/'+k)
function stats() {
  print({time:Date.now(), cpu_us:+cg('cpu.stat').match(/usage_usec (\d+)/)[1],
    bytes:+cg('memory.current'), peak:+cg('memory.peak'), oom:+cg('memory.events').match(/oom_kill (\d+)/)[1],
    disk:exec('du','-sk','/sandbox','/tmp').stdout.trim()})
}
async function boundary() {
  const status = read('/proc/self/status')
  const login = exec('codex','login','status')
  const flags = exec('codex','login','--help')
  let readonly = false
  try {fs.writeFileSync('/opt/test','x',{flag:'wx'})} catch(e) {readonly=e.code}
  const net = require('node:os').networkInterfaces()
  const outbound = await new Promise(resolve=>{
    const s=require('node:net').connect(6768,'192.0.2.1')
    s.setTimeout(1000,()=>{s.destroy();resolve('timeout')})
    s.on('connect',()=>{s.destroy();resolve('connected')})
    s.on('error',e=>resolve(e.code))
  })
  print({uid:process.getuid(),cap:status.match(/CapEff:\s*(\w+)/)[1],
    nnp:status.match(/NoNewPrivs:\s*(\d+)/)[1],readonly,interfaces:Object.keys(net),outbound,
    dockerSocket:fs.existsSync('/var/run/docker.sock'), auth:fs.existsSync('/sandbox/codex/auth.json'),
    orca:exec(orca,'--version').stdout.trim(),codex:exec('codex','--version').stdout.trim(),
    loginExit:login.status,loggedOut:/not logged in/i.test(login.stdout+login.stderr),
    deviceFlag:flags.stdout.includes('--device-auth'), cpu:cg('cpu.max'),memory:cg('memory.max')})
}
if(process.argv[2]==='stats') stats()
if(process.argv[2]==='boundary') boundary()
