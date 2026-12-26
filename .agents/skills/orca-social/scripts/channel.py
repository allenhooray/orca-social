"""Host-only simulation with one ordered, bounded reply chain."""
from time import monotonic
from safety import check, position, speaker, prompt, plain, LAPS


class Channel:
    def __init__(self,size):
        position(size,0)
        self.size=size
        self.scope=('mock-server','mock-room')
        self.receipts=set()
        self.last=None
        self.deadline=monotonic()+size*LAPS*120

    def prompt(self):
        return prompt(self.size,len(self.receipts))

    def exchange(self,slot,question,text):
        check(question==self.prompt() and slot==len(self.receipts),'轮次无效')
        plain(text)
        self.accept(self.scope,speaker(self.size,slot),self.last,slot)

    def accept(self,scope,sender,parent,key):
        expected=speaker(self.size,len(self.receipts))
        check(monotonic()<self.deadline and scope==self.scope and type(sender) is int
              and sender==expected and parent==self.last and key is not None
              and key not in self.receipts,'拒绝频道、身份或回执')
        self.receipts.add(key)
        self.last=key
