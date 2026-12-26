'use strict'
const env=process.env
function check(ok){if(!ok) throw Error('policy')}
function stop(){process.exit(1)}
process.on('uncaughtException',stop)
process.on('unhandledRejection',stop)

const send=value=>process.stdout.write(JSON.stringify(value)+'\n')
const lines=require('node:readline').createInterface({input:process.stdin})[Symbol.asyncIterator]()
async function next(){
  const {value,done}=await lines.next()
  check(!done && value.length<=2048)
  return JSON.parse(value)
}
function plain(text,limit=46){
  check(typeof text==='string' && text.length<=limit && /^[\u4e00-\u9fff，。！？、；：]{3,110}$/u.test(text))
  check(!/密码|私信|网址|密钥|住址|微信|手机号|联系人|身份证|令牌|银行卡|[零一二三四五六七八九]{5}|电话|邮箱|账号|帐号|姓名|地址|用户名|联系方式|加群|验证码|支付|转账/.test(text))
  return text
}

const size=Number(env.SOCIAL_SIZE),index=Number(env.SOCIAL_SEAT)-1
check(Number.isSafeInteger(2*size) && Number.isInteger(size) && size>=2 &&
      Number.isInteger(index) && index>=0 && index<size &&
      String(size)===env.SOCIAL_SIZE && String(index+1)===env.SOCIAL_SEAT)
const total=2*size
// Split long deadlines to avoid overflowing Node's timer delay.
function deadline(ms){
  const step=Math.min(ms,2**30)
  setTimeout(()=>ms>step?deadline(ms-step):stop(),step).unref()
}
deadline(120000+60000*size)
