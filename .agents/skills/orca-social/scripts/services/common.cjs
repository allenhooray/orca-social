'use strict'
const env=process.env
function check(ok){if(!ok) throw Error('policy')}
function stop(){process.exit(1)}
process.on('uncaughtException',stop)
process.on('unhandledRejection',stop)
setTimeout(stop,240000).unref()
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
const first=env.SOCIAL_ROLE==='start'?0:1
check(['start','reply'].includes(env.SOCIAL_ROLE))
