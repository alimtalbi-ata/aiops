// Fixed synthetic dossiers only. The worker serializes conflicting choices and
// stores no ticket body, chat text, human reason, identity or browser URL.
"use strict";
const keys = {
  2:"49044515561/2/RUN-AA9E10DF0C1BDAC1/EVD-C22B5DAF901ED1D5/a2169a7bdedb",
  3:"49044515561/3/RUN-AA13C79BD7899E99/EVD-DD01C92922FACC73/0a524586abd5",
  4:"49044515561/4/RUN-7D7467F3E5D1AB57/EVD-7FBF4F0DE2791545/edf28b17593a"
};
function source(sender,id){
  if(sender.id!==chrome.runtime.id||sender.frameId!==0||!sender.tab)return null;
  const u=new URL(sender.url);
  if(u.origin==="http://127.0.0.1:18080"&&u.pathname==="/front/ticket.form.php"&&
     u.searchParams.getAll("id").length===1&&u.searchParams.get("id")===String(id))return "GLPI";
  if(u.origin==="http://127.0.0.1:18065"&&u.pathname==="/aiops-lab/channels/incident-lab"+(id===2?"":"-"+id))return "Mattermost";
  return null;
}
async function update(msg,sender){
  if(![2,3,4].includes(msg.ticket)||keys[msg.ticket]!==msg.key)return null;
  const origin=source(sender,msg.ticket);
  if(!origin)return null;
  const key=msg.key;
  const saved=(await chrome.storage.session.get(key))[key];
  if(msg.op==="read")return saved||{state:"idle"};
  let next;
  if(msg.op==="open"&&!saved)next={state:"pending",origin};
  else if(saved?.state==="pending"&&["accepted","refused"].includes(msg.op)){
    next={state:msg.op,origin:saved.origin,by:origin};
  }else return saved||null;
  await chrome.storage.session.set({[key]:next});
  return {...next,written:true};
}
let queue=Promise.resolve();
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  queue=queue.then(()=>update(msg,sender)).then(reply,()=>reply(null)).catch(()=>{});
  return true;
});
