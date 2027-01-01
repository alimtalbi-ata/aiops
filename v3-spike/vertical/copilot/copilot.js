// LAB only. No transport, model invocation, credentials, server writes or action capability.
(()=>{
 "use strict";
 const by=id=>document.getElementById(id);
 const embedded=!!by("wall")&&!!by("wall-brand");
 const origin=location.origin;
 const native=origin==="http://127.0.0.1:18080"?"GLPI":origin==="http://127.0.0.1:18065"?"Mattermost":
  ["http://127.0.0.1:13000","http://127.0.0.1:3000"].includes(origin)?"Grafana":"";
 if((!embedded&&!native)||by("gamma-assistant"))return;
 // Matched on ticket, Run, Evidence, case digest and identical ledger assessment in #1042.
 const dossiers={
  2:["Panne S3","RUN-AA9E10DF0C1BDAC1","EVD-C22B5DAF901ED1D5","a2169a7bdedb","Les trois médias répondent HTTP 503. Le catalogue répond HTTP 200.","Relire la disponibilité S3 et vérifier les trois médias."],
  3:["Objet absent","RUN-AA13C79BD7899E99","EVD-DD01C92922FACC73","0a524586abd5","L’image répond HTTP 404. La description et la vidéo répondent HTTP 200.","Vérifier la présence de l’objet image et son chemin, sans modification."],
  4:["Latence S3","RUN-7D7467F3E5D1AB57","EVD-7FBF4F0DE2791545","edf28b17593a","La mesure S3 atteint 811 ms pour un seuil de 500 ms. Les trois lectures répondent HTTP 200.","Comparer les temps de lecture des trois médias à la référence."]
 };
 function context(){
  if(!embedded){
   const url=new URL(location.href);
   if(native==="Grafana"){
    if(url.pathname.startsWith("/d/gamma-redis/")){
     const body=document.body.innerText;
     return body.includes("CI 49044515561")&&body.includes("redis.json")&&body.includes("Continuité des commandes")?[native,0,url.pathname]:null;
    }
    const match=url.pathname.match(/^\/d\/gamma-s3-([234])\//);
    if(match){
     const id=Number(match[1]),d=dossiers[id],body=document.body.innerText;
     const runs=new Set(body.match(/RUN-[A-F0-9]{16}/g)||[]);
     const proofs=new Set(body.match(/EVD-[A-F0-9]{16}/g)||[]);
     return runs.size===1&&runs.has(d[1])&&proofs.size===1&&proofs.has(d[2])&&
      body.includes("GLPI nº "+id)&&body.includes("49044515561")?[native,id,url.pathname]:null;
    }
    return /^\/d\/gamma-(archive|core-noc|shop-noc|vcenter|guided)\//.test(url.pathname)?[native,0,url.pathname]:null;
   }
   const mm=native==="Mattermost";
   if(mm?url.pathname!=="/aiops-lab/channels/incident-lab":url.pathname!=="/front/ticket.form.php")return null;
   const key=mm?"2":url.searchParams.get("id"),d=dossiers[key];
   const content=document.body.innerText.replace(/[\u200b\u00ad]/g,"");
   const runs=new Set(content.match(/RUN-[A-F0-9]{16}/g)||[]);
   const proofs=new Set(content.match(/EVD-[A-F0-9]{16}/g)||[]);
   if(!Array.isArray(d)||runs.size!==1||proofs.size!==1||(!mm&&url.searchParams.getAll("id").length!==1)||!content.includes(d[1])||!content.includes(d[2])||(!mm&&(!content.includes("NOVASHOP_S3_LAB_HISTORICAL")||!content.includes("POLICY=DENY"))))return [native,0,url.href];
   return [native,Number(key),url.href];
  }
  const wall=by("wall"),viewer=by("gx-viewer");
  if(wall.open||wall.tagName==="DIV"){
   if(!by("wall-links").hidden&&by("link-image").dataset.ticket==="archive")return null;
   if(!by("wall-links").hidden)return [by("link-title").textContent.split(" · ")[0],Number(by("link-image").dataset.ticket||0),by("link-title").textContent];
   if(!by("wall-guided").hidden){
    const title=by("gd-title").textContent;
    return [title.startsWith("Grafana")?"Grafana":title.startsWith("GLPI")?"GLPI":"GAMMA",0,title,by("gd-title").dataset.step];
   }
   if(!by("wall-vc").hidden&&!by("vc-walk")?.hidden&&by("vc-walk"))return ["vCenter",0,by("vc-position").textContent];
   if(!by("wall-vc").hidden)return [by("vc-image").alt.startsWith("Grafana")?"Grafana":"vCenter",0,by("vc-image").alt];
   if(!by("wall-native").hidden)return ["Grafana",Number(by("wall-image").dataset.ticket||0),by("wall-image").alt];
   return ["Portail",0,by("wall-replay").hidden?"NovaShop":"Chronologie"];
  }
  if(viewer?.open)return [by("gx-title").textContent.split(" · ")[1],0,by("gx-title").textContent];
  return ["Portail",0,"GAMMA"];
 }
 const host=document.createElement("div");
 host.id="gamma-assistant";
 const root=host.attachShadow({mode:"open"});
 root.innerHTML=`<style>
 :host([hidden]){display:none!important}:host{all:initial;position:fixed;right:26px;bottom:22px;z-index:2147483646;font:15px/1.45 system-ui,sans-serif;color:#e3efff;color-scheme:dark}
 *{box-sizing:border-box}[hidden]{display:none!important}
 button,input,textarea{font:inherit;color:inherit;border:1px solid #375474;border-radius:10px;padding:9px 13px;background:#172e49}
 button{cursor:pointer;font-weight:650}button:hover{border-color:#65eed9}button:focus-visible,input:focus-visible,textarea:focus-visible{outline:2px solid #5de3ff}
 #launch{display:flex;align-items:center;gap:10px;float:right;background:linear-gradient(115deg,#49e2c2,#70dfff);color:#082137;border:1px solid #b1fff6;border-radius:28px;padding:13px 20px;box-shadow:0 6px 24px #00162c66;font-size:16px}
 section{width:min(440px,93vw);max-height:calc(100vh - 60px);display:flex;flex-direction:column;background:#0a182b;border:1px solid #37617e;border-radius:19px;box-shadow:0 18px 80px #00112788;overflow:hidden}
 header{background:linear-gradient(120deg,#123049,#133854);padding:16px 18px;display:flex;align-items:center;justify-content:space-between}
 small{display:block;color:#a6bfd7;font-size:13px}header b{font-size:20px}#close{font-size:21px;padding:2px 10px}
 #feed{overflow:auto;padding:14px 18px 4px;min-height:110px;overscroll-behavior:contain}
 p{margin:0 0 11px;background:#152b44;padding:11px 13px;border-radius:4px 13px 13px;white-space:pre-line;overflow-wrap:anywhere}
 p.me{background:#154944;margin-left:35px;border-radius:13px 4px 13px 13px}
 p.state{color:#7ff6db;border-left:3px solid #54e6cc}
 #review{margin:0 18px 8px;padding:13px;background:#192c40;border-radius:12px;border:1px solid #49637d}
 #review b{color:#ffce82}textarea{width:100%;margin:7px 0;resize:vertical;min-height:62px;background:#0a182b}
 #quick,form,.row{display:flex;gap:6px;flex-wrap:wrap}#quick{margin:10px 18px}#quick button{padding:7px 10px;font-size:13px}
 #propose,#yes,#send{background:#63e7cd;color:#062435}#no{color:#ffa7b5}
 form{padding:0 18px 12px}input{flex:1;min-width:0;background:#081323}footer{padding:0 18px 14px;color:#a6bfd7;font-size:12px}
 #progress{background:#10263b;padding:9px 18px;font-size:13px;color:#a6d9fc;display:flex;align-items:center;justify-content:space-between}
 #progress[data-state=waiting]{color:#ffcb78}
 #progress[data-state=done]{color:#72ebca}
 #handoff{font-size:13px;padding:5px 9px}
 </style>
 <button id="launch" aria-expanded="false" aria-controls="panel"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 4h16v13H9l-5 4zM7 10h2m2 0h2m2 0h2"/></svg>Chatbot IA</button>
 <section hidden id="panel" role="region" aria-label="Copilote GAMMA">
  <header><div><b>GAMMA Copilot</b><small id="scope"></small></div><button id="close" aria-label="Fermer le chatbot">×</button></header>
  <div id="progress" hidden><b id="status" role="status"></b><button id="handoff"></button></div>
  <div id="feed" role="log" aria-live="polite"></div>
  <div id="quick"><button id="summary">Résumer</button><button id="proof">Preuves</button><button id="critic">Avis Critic</button><button id="propose">Revue HITL</button></div>
  <div id="review" hidden><b>Validation humaine · simulation</b><div id="plan"></div>
   <textarea id="reason" aria-label="Motif de la décision" placeholder="Motif de votre décision (obligatoire)" maxlength="240" rows="2"></textarea>
   <div class="row"><button id="yes">Valider la simulation</button><button id="no">Refuser</button></div></div>
  <form><input id="ask" aria-label="Question" maxlength="300" autocomplete="off" placeholder="Votre question…"><button id="send">Envoyer</button></form>
  <footer>Réponses locales · Avis IA archivés · Aucune exécution</footer>
 </section>`;
 const el=id=>root.getElementById(id);
 const records=new Map();
 let active="",app="",ticket=0,detail="",proposal="";
 function say(text,kind=""){
  const p=document.createElement("p");
  p.textContent=text;p.className=kind;
  const feed=el("feed");feed.append(p);
  if(feed.childElementCount>32)feed.firstChild.remove();
  feed.scrollTop=feed.scrollHeight;
 }
 function close(){
  version++;lock(false);
  el("panel").hidden=true;el("launch").hidden=false;
  el("launch").setAttribute("aria-expanded","false");
  el("review").hidden=true;
  el("ask").value=el("reason").value=proposal="";
  el("feed").replaceChildren();
 }
 function refresh(){
  const target=!embedded?document.body:by("wall")?.open?by("wall"):by("gx-viewer")?.open?by("gx-viewer"):document.body;
  if(host.parentNode!==target)target.append(host);
  const c=context(),id=JSON.stringify(c);
  if(id===active)return true;
  active=id;close();host.hidden=!c;
  [app,ticket,detail]=c||["",0,""];
  return false;
 }
 function redisBoard(){return app==="Grafana"&&(/gamma-redis|Grafana · Redis/.test(detail));}
 function guidedContext(){return embedded&&!by("wall-guided").hidden && (by("wall").open||by("wall").tagName==="DIV");}
 function intro(){
  if(guidedContext()&&app!=="Grafana")return by("gd-detail").hidden?by("gd-note").textContent:by("gd-answer").textContent;
  if(embedded&&app==="vCenter"){
   if(by("vc-walk")&&!by("vc-walk").hidden)return by("vc-explain").textContent+" "+by("vc-state").textContent+" · "+by("vc-reading").textContent+" réponses.";
   return by("vc-caption").textContent;
  }
  if(redisBoard())return "Redis devient indisponible, puis revient en ligne. Pendant la panne, le catalogue répond HTTP 200 et la commande est créée avec le code 201. Les trois relectures répondent HTTP 200.";
  if(app==="Grafana"&&ticket)return dossiers[ticket][0]+" · "+dossiers[ticket][4]+
   (ticket===4?" La plus lente des trois lectures HTTP prend 812,891 ms.":ticket===3?" Les phases avant et après ne sont pas documentées.":" Après le test, les trois médias répondent HTTP 200.")+
   "\nPour la revue, ouvrez le ticket GLPI nº "+ticket+".";
  if(ticket)return dossiers[ticket][0]+" · "+dossiers[ticket][4]+"\n"+dossiers[ticket][1];
  if(embedded&&app==="Portail"&&detail==="Chronologie"&&by("trace-reading"))return by("trace-clock").textContent+" · "+by("trace-reading").textContent;
  if(embedded&&app==="Portail"&&detail==="NovaShop"){
   const card=by("wall-body").querySelector(".rail.note");
   if(card)return "Pendant l’incident · "+card.textContent;
  }
  if(app==="Mattermost")return "Commandes de démo : /aiops status, incident, rca ou evidence. Aucun ticket vérifié pour ce canal.";
  if(app==="GLPI")return "Ticket sans avis Analyst et Critic lié. La revue est indisponible. Dans Intégrations, sélectionnez un ticket S3 nº 2, 3 ou 4.";
  if(app==="Grafana"&&/gamma-guided|Comparaison des diagnostics/.test(detail))return "Paiement et Pic de latence passent de 40 à 160 ms dans la simulation. Aucun rétablissement n’est démontré.";
  if(app==="Grafana"&&/gamma-vcenter|Grafana · Comparaison/.test(detail))return "Après intervention simulée, aucune sonde ne répond dans le cas A. Les cinq répondent dans le cas B.";
  if(app==="Grafana"&&/gamma-core-noc|Grafana · Core/.test(detail))return "La campagne 52804505439 illustre trois Runs et trois preuves enregistrées ensemble à +02:03. Vérifiez la période avant de comparer.";
  if(app==="Grafana")return "Choisissez une série ou un repère pour lire les mesures. Les tableaux de démo sont archivés. Pour la revue d’un incident, ouvrez le ticket GLPI lié.";
  return "Dans Intégrations, ouvrez un ticket S3 pour consulter Analyst et Critic. Parcours compare les diagnostics. vCenter distingue les deux résultats après intervention.";
 }
 function evidence(){
  if(guidedContext()){
   if(app==="GLPI")return "CI 52759325327 · Ticket synthétique nº 1. Aucun lien vérifié avec le Run de latence.";
   if(app==="Grafana")return "CI 52039306350 · Paiement et Twin ont chacun quatre preuves. Le pic de latence en a deux. Aucun temps de réponse propre à NAS_1.";
   return "CI 52039306350 · "+detail+" · "+by("gd-values").innerText.replaceAll("\n"," · ");
  }
  if(app==="vCenter")return detail==="Diagnostic IA"?"E36 · CI 52752640208 · Diagnostic indépendant des dossiers A et B.":"E36 · CI 52752640208 · "+detail+" · Quatre preuves initiales et trois de comparaison. Aucun ticket GLPI associé.";
  if(redisBoard())return "CI 49044515561 · redis.json · Santé Redis 1 → 0 → 1. Catalogue pendant la panne 19,505 ms. Création 17,905 ms. Aucun ticket GLPI lié.";
  const d=dossiers[ticket];
  return d?"GLPI nº "+ticket+" · "+d[1]+"\n"+d[2]+"\nRevue "+d[3]+"… · CI 49044515561":"Aucune preuve de ticket liée à cet écran. Je ne peux pas en déduire une décision.";
 }
 function critic(){
  if(guidedContext())return app==="GLPI"?"Aucun avis Critic associé à ce ticket indépendant.":"Les captures de diagnostic montrent une évaluation par règles. Aucun avis Critic lié ne permet de conclure à une cause ou à un rétablissement.";
  if(app==="vCenter")return "L’observation est étayée. La cause reste inconnue. La simulation ne permet ni exécution ni apprentissage automatique.";
  return ticket?"Analyst a retenu C001. Critic confirme l’observation sur la même preuve. La cause reste inconnue. Aucun droit d’exécution.":"Aucun avis Critic lié à un ticket sur cet écran.";
 }
 function eligible(){return !!ticket&&(app==="GLPI"||app==="Mattermost");}
 const pending=new Map();
 let busy=false,version=0;
 function badge(){
  const allowed=eligible(),done=records.has(ticket),source=pending.get(ticket);
  el("progress").hidden=!allowed;
  el("status").textContent=done?"Décision enregistrée":source?"En attente · "+source:"À examiner";
  el("progress").dataset.state=done?"done":source?"waiting":"";
  el("handoff").hidden=!embedded||ticket!==2;
  el("handoff").textContent=app==="GLPI"?"Mattermost →":"GLPI →";
  el("propose").hidden=!allowed||done||!!proposal;
  el("propose").textContent=source?"Reprendre":"Revue HITL";
 }
 function complete(state,byApp,reason){
  const result="GLPI nº "+ticket+" · "+(state==="accepted"?"Simulation validée":"Proposition refusée")+
   "\nRevue ouverte dans "+pending.get(ticket)+" · Décision dans "+byApp+
   (reason?"\nMotif : "+reason:"")+"\nSimulation locale · Production DENY · Aucune action transmise.";
  records.set(ticket,result);proposal="";el("reason").value="";el("review").hidden=true;
  say(result,"state");badge();
 }
 function lock(value){
  busy=value;
  for(const id of ["yes","no","propose"])el(id).disabled=value;
 }
 async function sync(op,reason=""){
  if(!eligible()||busy||records.has(ticket)||el("panel").hidden)return;
  const rev=version,id=ticket,d=dossiers[id];
  const key=["49044515561",id,d[1],d[2],d[3]].join("/");
  lock(true);
  try{
   const row=await chrome.runtime.sendMessage({ticket:id,key,op});
   if(rev!==version||!refresh())return;
   if(!row)throw Error();
   if(row.state==="idle"){pending.delete(id);badge();return;}
   pending.set(id,row.origin);
   if(row.state==="pending"){
    if(op==="open")review();
    badge();
   }else if(["accepted","refused"].includes(row.state)){
    complete(row.state,row.by,row.written?reason:"");
   }
  }catch{
   if(rev===version){
    el("review").hidden=true;proposal="";el("reason").value="";
    el("propose").hidden=true;el("status").textContent="Session indisponible";
   }
  }finally{if(rev===version)lock(false);}
 }
 el("handoff").onclick=()=>{
  if(!refresh()||!eligible()||ticket!==2||!embedded)return;
  const toMattermost=app==="GLPI";
  by(toMattermost?"wall-mm":"link-0").click();
  refresh();
  if(ticket===2&&app===(toMattermost?"Mattermost":"GLPI"))el("launch").click();
 };
 function propose(){
  if(!eligible())return say("Revue indisponible sans ticket GLPI ou canal de démonstration vérifié.");
  if(records.has(ticket))return say(records.get(ticket),"state");
  if(proposal)return el("reason").focus();
  if(!embedded)return sync("open");
  if(!pending.has(ticket))pending.set(ticket,app);
  review();badge();
 }
 function review(){
  say(critic());say(evidence());
  proposal=active;
  el("plan").textContent="Nº "+ticket+" · "+dossiers[ticket][5]+" Aucun changement du ticket.";
  el("review").hidden=false;el("propose").hidden=true;
  el("reason").focus();el("feed").scrollTop=el("feed").scrollHeight;
 }
 function decide(accepted){
  if(!refresh()||!eligible()||proposal!==active||records.has(ticket))return;
  const reason=el("reason").value.trim();
  if(!reason){el("reason").focus();say("Saisissez un motif pour confirmer votre choix.");return;}
  const state=accepted?"accepted":"refused";
  if(!embedded)return sync(state,reason);
  complete(state,app,reason);
 }
 function launch(){
  refresh();if(host.hidden)return;
  el("launch").hidden=true;el("launch").setAttribute("aria-expanded","true");
  el("panel").hidden=false;
  el("scope").textContent=app+(ticket?" · GLPI nº "+ticket:embedded?" · "+detail:"")+" · LAB";
  badge();
  if(!embedded&&eligible()&&!records.has(ticket))sync("read");
  say(intro());if(app==="Mattermost"&&ticket)say("Essayez /aiops evidence ou /aiops rca ici. Les réponses restent locales.");
  if(eligible()&&records.has(ticket))say(records.get(ticket),"state");
  el("ask").focus();
 };
 el("launch").addEventListener("click",launch);
 el("close").onclick=()=>{close();el("launch").focus();};
 root.addEventListener("keydown",e=>{
  if(e.key==="Escape"){e.preventDefault();el("close").click();}
  e.stopPropagation();
 });
 for(const [id,fn] of [["summary",intro],["proof",evidence],["critic",critic]]){
  el(id).onclick=()=>{if(refresh())say(fn());};
 }
 el("propose").onclick=()=>{if(refresh())propose();};
 el("yes").onclick=()=>decide(true);el("no").onclick=()=>decide(false);
 root.querySelector("form").onsubmit=e=>{
  e.preventDefault();if(!refresh())return;
  const value=el("ask").value.trim();if(!value)return;
  el("ask").value="";say(value,"me");
  const q=value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  if(guidedContext()&&/approuv|valid|refus|execut|relanc|fermer|hitl/.test(q))say("Parcours en lecture seule. Aucune validation ni exécution disponible ici.");
  else if(/approuv|valid|refus|execut|relanc|fermer/.test(q))say("Le texte ne valide aucune action. Utilisez les boutons de revue pour simuler votre décision.");
  else if(/hitl|propos|revue/.test(q))propose();
  else if(/preuve|evidence|source|run|ticket/.test(q))say(evidence());
  else if(/critic|analyst|cause|rca/.test(q))say(critic());
  else if(/paiement|nas_1|twin|perimetre|hypothese|verif|learn|vcenter|sonde|proxy|retabli|redis|cache|commande|latence|incident|status|etat|resume|panne|503|404|grafana|glpi|aide/.test(q))say(intro());
  else say("Je peux résumer l’incident, citer les preuves ou expliquer la revue Critic. Aucun modèle distant n’est appelé.");
 };
 root.addEventListener("click",e=>e.stopPropagation());
 refresh();
 if(embedded){
  new MutationObserver(refresh).observe(document.body,{subtree:true,attributes:true,attributeFilter:["open","hidden","alt","data-ticket","data-step"],childList:true});
 }else{
  setInterval(()=>{if(refresh()&&!el("panel").hidden&&eligible())sync("read");},1200);
 }
})();
