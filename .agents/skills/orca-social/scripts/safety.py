"""No transport or secrets. One agreed lesson and one bounded reply chain."""
import re
import hashlib
import time

MODELS=('codex/gpt-6.2-sol','codex/gpt-6-luna')
class Denied(ValueError):
    pass


def check(ok, why):
    if not ok:
        raise Denied(why)


def plain(text):
    check(isinstance(text,str) and re.fullmatch(r'[\u4e00-\u9fff，。！？、；：]{3,46}',text),'text-policy')
    check(not re.search(r'密码|私信|网址|密钥|住址|微信|手机号|联系人|身份证|令牌|银行卡|[零一二三四五六七八九]{5}',text),'privacy')
    check(not re.search(r'电话|邮箱|账号|帐号|姓名|地址|用户名|联系方式|加群|验证码|支付|转账',text),'privacy')
    return text


TASKS=(
    '请提问，怎样验证间隔复习是否比集中复习记得更久？',
    '请回答，给出公平比较两种复习方法的做法。',
    '请承接上句，补充怎样检查长期记忆效果。',
    '请承接上句，用一句具体建议收尾，别再提问。'
)
INSTRUCTIONS=('只讨论如何验证学习方法。根据要求写一句自然简短的中文，二十到三十字。'
              '只用汉字和中文逗号、句号或问号。不要称呼对方，不写姓名、数字、链接或个人信息。')


def prompt(slot,prior):
    check(type(slot) is int and 0<=slot<len(TASKS),'slot')
    if slot==0:
        check(prior=='','root')
        return TASKS[slot]
    return '话题是比较间隔复习与集中复习。上一句：'+plain(prior).rstrip('。！？')+'。'+TASKS[slot]


def build(model,slot,prior):
    text=prompt(slot,prior)
    check(model in MODELS,'model-role')
    return dict(model=model,instructions=INSTRUCTIONS,store=False,stream=False,
                reasoning={'effort':'low'},tools=[],tool_choice='none',
                input=[{'role':'user','content':[{'type':'input_text','text':text}]}])


def validate(response,model):
    reported=response.get('model')
    check(reported in (model,model.split('/',1)[1]),'unexpected-model')
    check(response.get('status')=='completed' and not response.get('error'),'model-status')
    items=[item for item in response['output'] if item['type']!='reasoning']
    check(len(items)==1 and items[0]['type']=='message' and items[0]['role']=='assistant','tool-output')
    parts=items[0]['content']
    check(len(parts)==1 and parts[0]['type']=='output_text' and not parts[0].get('annotations'),'output')
    return {'text':plain(parts[0]['text'].strip()),
            'requested':model,'reported':reported}



def marker(cfg):
    # Public correlation only. No channel, account or credential is encoded here.
    alphabet='松竹梅兰星月风云山水晴雪春夏秋冬'
    return ''.join(alphabet[int(c,16)] for c in hashlib.sha256(cfg['round'].encode()).hexdigest()[:12])+'，'


def nonce(cfg,slot):
    return hashlib.sha256(f"{cfg['round']}/{cfg['bot']}/{slot}".encode()).hexdigest()[:24]


def mine(cfg,slot):
    check(type(slot) is int and 0<=slot<4,'round')
    return slot%2==int(cfg['role']=='reply')


def payload(cfg,slot,text,parent):
    check(mine(cfg,slot) and bool(slot)==bool(parent),'send-order')
    content=(marker(cfg) if not slot else '')+plain(text)
    msg=dict(content=f"<@{cfg['peer']}> "+plain(content),
             allowed_mentions=dict(parse=[],users=[cfg['peer']],replied_user=False),
             nonce=nonce(cfg,slot),enforce_nonce=True,flags=4)
    if slot:
        check(re.fullmatch('[0-9]{17,20}',parent),'parent')
        msg['message_reference']=dict(message_id=parent,channel_id=cfg['channel'],
                                      guild_id=cfg['guild'],fail_if_not_exists=True)
    return msg


def inspect_message(cfg,slot,parent,r,start,sent=None):
    local=mine(cfg,slot)
    check(local==(sent is not None),'direction')
    sender,target=(cfg['bot'],cfg['peer']) if local else (cfg['peer'],cfg['bot'])
    mid=r['id']
    check(re.fullmatch('[0-9]{17,20}',mid) and (not parent or int(mid)>int(parent)),'message-id')
    now=time.time()
    created=((int(mid)>>22)+1420070400000)/1000
    check(start-3<=created<=now+3 and (not local or now-start<=18),'creation-time')
    check(r['channel_id']==cfg['channel'] and r.get('guild_id',cfg['guild'] if local else None)==cfg['guild']
          and r['author']['id']==sender and r['author']['bot'] is True
          and r['author']['username'].casefold()==cfg['bot_name' if local else 'peer_name'].casefold(),'author')
    check(r.get('type')==(19 if slot else 0) and not any(r.get(k) for k in
          ('attachments','embeds','mention_everyone','mention_roles','webhook_id','sticker_items',
           'components','poll','edited_timestamp','message_snapshots','tts'))
          and [u['id'] for u in r['mentions']]==[target],'message-shape')
    ref=r.get('message_reference',{})
    check(ref.get('message_id')==parent and ref.get('channel_id',cfg['channel'])==cfg['channel']
          and ref.get('guild_id',cfg['guild'])==cfg['guild'] and ref.get('type',0)==0,'association')
    if local:
        check(r['content']==sent['content'] and r.get('nonce') in (None,sent['nonce']),'receipt')
    prefix=f'<@{target}> '+(marker(cfg) if slot==0 else '')
    check(r['content'].startswith(prefix),'run-or-mention')
    text=plain(r['content'][len(prefix):])
    plain(r['content'][len(f'<@{target}> '):])
    return dict(id=mid,text=text)
