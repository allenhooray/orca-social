"""Strict offline substitute for the P2 host channel. This module has no transport."""
import re
from time import monotonic

class Channel:
    def __init__(self,profile):
        self.models=(profile['model'] or 'codex/gpt-6.2-sol','codex/gpt-6-luna')
        self.scope=(profile['guild'] or 'mock-server',profile['channel'] or 'mock-room')
        self.members=(profile['bot'] or 'a',profile['peer'] or 'b')
        self.receipts=set()
        self.last=None
        self.previous=''
        self.deadline=monotonic()+450

    def prompt(self):
        return '请简述如何验证学习经验。'+('上一句：'+self.previous if self.last is not None else '')

    def exchange(self,slot,question,text):
        # Keep all routing identifiers on the host. Only the short question reaches Pi.
        if question!=self.prompt() or slot!=len(self.receipts) or slot>=4:
            raise ValueError('轮次无效')
        if not re.fullmatch(r'[\u4e00-\u9fff，。！？、；：]{3,46}',text) or re.search(
                r'私信|密码|密钥|网址|微信|手机号|住址|邮箱|电话|验证码|账号|地址|转账',text):
            raise ValueError('拒绝消息')
        model=self.models[slot%2]
        if model not in ('codex/gpt-6.2-sol','codex/gpt-6-luna'):
            raise ValueError('拒绝模型')
        self.accept(self.scope,self.members[slot%2],[self.members[1-slot%2]],self.last,slot)
        self.previous=text

    def accept(self,scope,sender,mentions,parent,key):
        n=len(self.receipts)
        if (monotonic()>=self.deadline or n>=4 or scope!=self.scope or sender!=self.members[n%2]
            or mentions!=[self.members[1-n%2]] or parent!=self.last or key in self.receipts):
            raise ValueError('拒绝频道、身份或回执')
        self.receipts.add(key)
        self.last=key
