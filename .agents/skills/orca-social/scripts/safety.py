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


MAX_MEMBERS=32
LAPS=2
WINDOW=3


def position(size,index):
    check(type(size) is int and 2<=size<=MAX_MEMBERS and type(index) is int and 0<=index<size,f'人数须为 2–{MAX_MEMBERS}，席位须在名单内')
    return dict(size=size,index=index)


def speaker(size,slot):
    check(type(slot) is int and 0<=slot<LAPS*size,'轮次无效')
    return slot%size


def receive_timeout(size,slot):
    speaker(size,slot)
    return min(300,90+15*size) if slot==0 else 90


def prompt(size,slot):
    speaker(size,slot)
    if slot==0:
        return '请提问，怎样验证间隔复习是否比集中复习记得更久？'
    if slot==size*LAPS-1:
        return '请用一句具体的复习实验建议收尾，别再提问。'
    if slot<size:
        return '请补充公平比较间隔复习与集中复习的实验做法。'
    return '请补充怎样检查两种复习方法对长期记忆的影响。'


def history(size,slot,recent):
    speaker(size,slot)
    check(len(recent)==min(slot,WINDOW),'上下文缺失')
    return [dict(speaker=speaker(size,i)+1,text=plain(text))
            for i,text in enumerate(recent,slot-len(recent))]


def marker(cfg):
    # Bind the ordered roster and room, excluding node-specific identity and secrets.
    alphabet='松竹梅兰星月风云山水晴雪春夏秋冬'
    source='|'.join(('group-v1',cfg['round'],cfg['kind'],str(cfg['size']),cfg['adapter'].binding))
    return ''.join(alphabet[int(c,16)] for c in hashlib.sha256(source.encode()).hexdigest()[:12])+'，'
