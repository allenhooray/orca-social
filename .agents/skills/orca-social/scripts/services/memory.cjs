class Memory {
  member(i){return 'member-'+(i+1)}
  open(){
    check(!Object.keys(env).some(k=>k.startsWith('DISCORD_')))
    return {self:this.member(index),scope:'practice',size,index}
  }
  send({slot,parent,text}){
    return {author:this.member(slot%size),slot,id:'practice-'+slot,parent,text,scope:'practice'}
  }
  receive({slot,parent}){
    const text=slot===0?'怎样检验间隔复习的效果？':slot===total-1?'交换材料再测试一次。':
      slot<size?'对比同等学习时间下的两组材料。':'一周后用同等难度的试题复测。'
    return this.send({slot,parent,text})
  }
  close(){}
}
