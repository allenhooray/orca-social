function respond(res,text) {
  const item={type:'message',id:'msg_1',role:'assistant',status:'completed',
    content:[{type:'output_text',text,annotations:[]}]}
  const response={id:'resp_1',object:'response',model:'public-text',created_at:Math.floor(Date.now()/1000)}
  const emit=(type,data)=>res.write('event: '+type+'\ndata: '+JSON.stringify({type,...data})+'\n\n')
  res.writeHead(200,{'Content-Type':'text/event-stream'})
  emit('response.created',{response:{...response,status:'in_progress',output:[]}})
  emit('response.output_item.added',{output_index:0,item:{...item,status:'in_progress',content:[]}})
  const idx={item_id:item.id,output_index:0,content_index:0}
  emit('response.content_part.added',{...idx,part:{type:'output_text',text:'',annotations:[]}})
  emit('response.output_text.delta',{...idx,delta:text})
  emit('response.output_text.done',{...idx,text})
  emit('response.content_part.done',{...idx,part:item.content[0]})
  emit('response.output_item.done',{output_index:0,item})
  emit('response.completed',{response:{...response,status:'completed',output:[item],
    usage:{input_tokens:1,output_tokens:1,total_tokens:2}}})
  res.end()
}

module.exports={respond}
