class Memory {
  open(){
    check(!Object.keys(env).some(k=>k.startsWith('DISCORD_')))
    return {self:'local',peer:'remote',scope:'practice'}
  }
  send({slot,parent,text}){
    return {author:'local',target:'remote',id:'practice-'+slot,parent,text,scope:'practice'}
  }
  receive({slot,parent}){
    const text=['怎样检验间隔复习的效果？','对比同等学习时间下的两组材料。','一周后用同等难度的试题复测。','交换材料再测试一次。'][slot]
    return {author:'remote',target:'local',id:'practice-'+slot,parent,text,scope:'practice'}
  }
  close(){}
}
