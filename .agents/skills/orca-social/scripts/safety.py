"""No transport or secrets. One agreed lesson and one bounded reply chain."""
import re
import hashlib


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
def prompt(slot,prior):
    check(type(slot) is int and 0<=slot<len(TASKS),'slot')
    if slot==0:
        check(prior=='','root')
        return TASKS[slot]
    return '话题是比较间隔复习与集中复习。上一句：'+plain(prior).rstrip('。！？')+'。'+TASKS[slot]


def marker(cfg):
    # Public correlation only. No channel, account or credential is encoded here.
    alphabet='松竹梅兰星月风云山水晴雪春夏秋冬'
    return ''.join(alphabet[int(c,16)] for c in hashlib.sha256(cfg['round'].encode()).hexdigest()[:12])+'，'


def mine(cfg,slot):
    check(type(slot) is int and 0<=slot<4,'round')
    return slot%2==int(cfg['role']=='reply')
