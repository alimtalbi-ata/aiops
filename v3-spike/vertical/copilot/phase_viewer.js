// Optional offline companion. The casebook remains mounted and owns all decisions.
function installPhaseViewer(dossiers,readReview){
 const root=document.getElementById("gamma-assistant").shadowRoot;
 const by=id=>root.getElementById(id);
 const book=by("casebook"),nav=by("case-nav"),log=by("case-log");
 const shell=document.createElement("div");
 shell.innerHTML=`<style>
 #phase-card{display:block;width:100%;padding:10px;text-align:left;background:#102d45;border-color:#37617c;margin:0 0 16px}
 #phase-card:hover{border-color:#68e0ca}
 #phase-card img{width:100%;display:block;border-radius:6px;margin:9px 0}
 #phase-card b{color:#7ce6d6;font-size:14px}
 #phase-view{width:96vw;height:94vh;max-width:1800px;max-height:94vh;border:1px solid #42627c;border-radius:16px;background:#071527;color:#eff8ff;padding:0}
 #phase-view[open]{display:grid;grid-template-rows:auto minmax(0,1fr) auto}
 #phase-view::backdrop{background:#010a15e8}
 #phase-view header{gap:14px;padding:13px 20px}
 #phase-view header div{flex:1}
 #phase-view main{display:grid;grid-template-columns:252px minmax(0,1fr);min-height:0}
 #phase-view nav{padding:14px;overflow:auto;background:#0c1e34}
 #phase-view nav button{width:100%;display:block;text-align:left;margin-bottom:7px;font-size:14px}
 #phase-view button[aria-pressed=true]{color:#8cf5db;border-color:#51c6b3;background:#123f47}
 #phase-stage{min-height:0;overflow:auto;display:grid;place-items:center}
 #phase-image{width:100%;height:100%;min-height:0;object-fit:contain;cursor:zoom-in}
 #phase-image.large{width:auto;height:auto;max-width:none;cursor:zoom-out;justify-self:start;align-self:start}
 #phase-caption{padding:14px 20px;color:#dcecff;line-height:1.55;border-top:1px solid #304762}
 #phase-caption small{margin-top:5px}
 #phase-view table{border-collapse:collapse;width:90%;font-variant-numeric:tabular-nums}
 #phase-view caption{text-align:left;font-size:22px;margin-bottom:22px}
 #phase-view th,#phase-view td{padding:16px 10px;text-align:left;border-bottom:1px solid #274560}
 #phase-view td{color:#87e8d9}
 #summary-panel{padding:18px;border:1px solid #335571;border-radius:14px;background:#0b1c2f;margin:18px 0;overflow-wrap:anywhere}
 #summary-panel .pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}
 #summary-panel .pair div{background:#122d43;border-radius:9px;padding:12px}
 #summary-panel .pair b{display:block;color:#89edda;margin-top:6px}
 #summary-panel .pair div+div b{color:#f3c68a}
 #summary-panel nav{display:flex;gap:6px;flex-wrap:wrap}
 #summary-panel button{font-size:14px;padding:9px 12px}
 #summary-panel [aria-pressed=true]{background:#18494e;color:#a0f4e3;border-color:#51c6b3}
 #summary-panel article{border-bottom:1px solid #29425a;padding:14px 0;white-space:pre-wrap;line-height:1.45}
 #summary-panel article b{display:block;color:#9bd4ff;margin-bottom:5px}
 #summary-panel article small{display:block;margin-top:6px;color:#b1c7d9}
 #summary-proof{margin-top:12px}
 #review-controls{display:flex;align-items:center;gap:12px;margin:12px 0}
 #review-controls output{color:#8ce5d2;font-variant-numeric:tabular-nums}
 #review-controls button:disabled{opacity:.45}
 #review-position{width:100%;accent-color:#58d4bd}
 #review-next-step{color:#f3c68a;line-height:1.55}
 #route-reader{width:min(920px,85vw);padding:24px;color:#ebf6ff;background:#0a1a2e;border:1px solid #41647f;border-radius:18px}
 #route-reader::backdrop{background:#010916da}
 #route-reader header{display:flex;justify-content:space-between;align-items:center}
 #route-reader ol{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;list-style:none;padding:0}
 #route-reader li button{width:100%;text-align:left}
 #route-reader [aria-current=step]{background:#12474b;color:#9cf4df;border-color:#51c6b3}
 #route-reader article{border-left:3px solid #68dcc2;padding:14px;background:#102943;line-height:1.6;margin:16px 0}
 #route-load,#route-save{margin:0 0 12px;width:100%}
 #route-error{color:#ffb79f}
 </style>
 <dialog id="route-reader" aria-labelledby="route-name">
  <header><b id="route-name"></b><button id="route-close">Fermer ×</button></header>
  <p>Relecture locale · Fichier non authentifié · Aucune action sur le ticket</p>
  <small id="route-source"></small><ol></ol>
  <article aria-live="polite"><b></b><div></div></article>
  <button id="route-proof">Voir les documents du LAB ↗</button>
 </dialog>
 <dialog id="phase-view" aria-labelledby="phase-title">
  <header><div><small id="phase-origin"></small><b id="phase-title"></b></div>
  <button id="phase-zoom">Agrandir</button><button id="phase-return">Retour au dossier ×</button></header>
  <main><nav id="phase-assets" aria-label="Documents de cette étape"></nav>
  <div id="phase-stage"><img id="phase-image" alt=""><table id="phase-measures" hidden></table></div></main>
  <div id="phase-caption"><span></span><small></small></div>
 </dialog>`;
 root.append(shell);
 const viewer=by("phase-view"),photo=by("phase-image"),table=by("phase-measures");
 const zoom=by("phase-zoom"),stage=by("phase-stage");
 function magnify(active){
  photo.classList.toggle("large",active);
  zoom.textContent=active?"Ajuster":"Agrandir";
  stage.scrollTo(0,0);
 }
 zoom.onclick=photo.onclick=()=>magnify(!photo.classList.contains("large"));
 by("phase-return").onclick=()=>viewer.close();
 const steps=[
  ["ticket","grafana"],["grafana","audit","during"],["during","grafana"],
  ["audit","during"],["request","channel","resume"],["resume","channel","audit"],
  ["resume","audit"],["resume","request"],["after","during"],["journal","return","readback"]
 ];
 function measurements(c,after){
  table.replaceChildren();
  table.createCaption().textContent=after?"Mesures après l’incident · LAB historique":"Mesures pendant l’incident";
  const head=table.createTHead().insertRow();
  for(const name of ["Objet","HTTP","Temps de lecture"]){
   const th=document.createElement("th");th.textContent=name;head.append(th);
  }
  const body=table.createTBody();
  for(const [key,status,ms] of after?c.after:c.during){
   const row=body.insertRow();
   for(const v of [key,status,ms.toFixed(3).replace(".",",")+" ms"])row.insertCell().textContent=v;
  }
 }
 // This compact bookmark contains no free text or authority. Display only bundled content.
 const reader=by("route-reader");
 by("route-close").onclick=()=>reader.close();
 function routes(c){
  const start=[[0,"Pris en charge",c.alert],[1,"Signal qualifié",c.scope],
   [2,"Extrait vérifié","Lectures S3 pendant l’incident · "+c.file],
   [3,"RCA inconnue","Hypothèse à vérifier · "+c.hypothesis],
   [4,"Information demandée","Question proposée · "+c.question]];
  const plan=[...start,[4,"Réponse reçue","Réponse privée exclue de la relecture. Elle ne vaut pas autorisation."],[5,"Plan proposé",c.plan]];
  const approved=[...plan,[6,"Simulation autorisée","Accord local uniquement. Motif privé exclu."]];
  const executed=[...approved,[7,"Rejeu terminé","Exécution pédagogique sans modification de service."]];
  return [
   [...start,[4,"Sans réponse","Relancer le responsable du service. Aucune exécution."]],
   [...plan,[6,"Refus","Réviser le plan avec le décideur. Aucune exécution."]],
   [...approved,[7,"Échec simulé","Précontrôle en échec. État inchangé. "+c.fallback]],
   [...executed,[8,"PASS","Contrôle historique du LAB · "+c.criteria]],
   [...executed,[8,"FAIL","Contrôle historique en échec · "+c.fallback]]
  ];
 }
 function identity(id,c){
  return {format:"gamma.s3.bookmark.v1",ticket:Number(id),run:c.run,incident:c.incident,evidence:c.evidence,source:c.sha256};
 }
 function restore(raw,id,c,open){
  const file=JSON.parse(raw),ref=identity(id,c);
  if(!file||Object.keys(file).length!==Object.keys(ref).length+3||
     !Object.keys(ref).every(k=>file[k]===ref[k])||!Array.isArray(file.events)||!Array.isArray(file.times))throw Error();
  const trail=routes(c).find(path=>path.length===file.events.length&&path.every((r,i)=>r[1]===file.events[i]));
  if(!trail||file.times.length!==trail.length||!Number.isInteger(file.position)||file.position<0||file.position>=trail.length||
     !file.times.every((t,i)=>typeof t==="string"&&new Date(t).toISOString()===t&&(!i||t>=file.times[i-1])))throw Error();
  by("route-name").textContent="GLPI nº "+id+" · "+c.name;
  by("route-source").textContent=c.run+" · "+c.evidence+" · Saisies humaines exclues";
  const list=reader.querySelector("ol");
  list.replaceChildren();
  trail.forEach(([phase,title,detail],n)=>{
   const li=document.createElement("li"),button=document.createElement("button");
   button.textContent=String(n+1).padStart(2,"0")+"　"+title;
   button.onclick=()=>{
    for(const b of list.querySelectorAll("button"))b.removeAttribute("aria-current");
    button.setAttribute("aria-current","step");
    reader.querySelector("article b").textContent=title+" · "+file.times[n];
    reader.querySelector("article div").textContent=detail;
    by("route-proof").onclick=()=>open(steps[phase],"Relecture · "+title);
   };
   li.append(button);list.append(li);
  });
  list.children[file.position].firstChild.click();
  reader.showModal();
 }
 function update(){
  if(viewer.open)viewer.close();
  if(reader.open)reader.close();
  by("route-tools")?.remove();
  by("phase-card")?.remove();
  if(!book.open)return;
  const pick=root.querySelector('#case-tabs [id^="pick-"][aria-pressed=true]');
  const phase=nav.querySelector('button[aria-pressed=true]');
  if(!pick||!phase)return;
  const id=pick.id.slice(5),i=Number(phase.id.slice(6)),c=dossiers[id];
  const refs=Array.from(log.querySelectorAll("code"),e=>e.textContent);
  if(!c||!steps[i]||![c.run,c.evidence,c.incident].every(v=>refs.includes(v)))return;
  // No after-measures on refused, escalated or failed branches.
  if(phase.disabled||(i===7&&!by("simulate"))||(i===8&&!by("verify-health")&&!by("health-result")))return;
  const assets=c.assets;
  const decision=assets.decision?["decision"]:[];
  const keys=i===9?["journal",...decision,"return","readback"]:steps[i];
  const card=document.createElement("button");
  card.id="phase-card";card.innerHTML='<small></small><img alt=""><b></b>';
  const preview=keys.find(k=>assets[k].image);
  card.querySelector("small").textContent="ARCHIVES LAB · "+keys.length+" documents";
  const thumb=card.querySelector("img");
  if(preview)thumb.src=assets[preview].image;
  else thumb.hidden=true;
  card.querySelector("b").textContent=assets[keys[0]].title+" ↗";
  log.prepend(card);
  function open(selected=keys,origin=phase.innerText.trim()){
   if(!book.open||!card.isConnected||viewer.open)return;
   const menu=by("phase-assets");
   menu.replaceChildren();
   function show(key){
    const doc=assets[key];
    magnify(false);
    by("phase-origin").textContent="GLPI nº "+id+" · "+origin+" · Lecture seule";
    by("phase-title").textContent=doc.title;
    by("phase-caption").querySelector("span").textContent=doc.note;
    by("phase-caption").querySelector("small").textContent=c.run+" · "+c.evidence+" · "+doc.source+" · Archive indépendante de vos choix";
    for(const b of menu.children)b.setAttribute("aria-pressed",String(b.dataset.asset===key));
    photo.hidden=zoom.hidden=!doc.image;
    table.hidden=!!doc.image;
    if(doc.image){photo.alt=doc.title;photo.src=doc.image}
    else{photo.removeAttribute("src");measurements(c,key==="after")}
   }
   for(const key of selected){
    const b=document.createElement("button");
    b.dataset.asset=key;b.textContent=assets[key].title;b.onclick=()=>show(key);menu.append(b);
   }
   show(selected[0]);viewer.showModal();
  }
  card.onclick=()=>open();
  const tools=document.createElement("div");
  tools.id="route-tools";
  tools.innerHTML='<button id="route-load">Ouvrir un parcours JSON</button><input id="route-file" type="file" accept=".json" hidden><div id="route-error" role="alert"></div>';
  card.after(tools);
  const file=by("route-file"),error=by("route-error");
  by("route-load").onclick=()=>file.click();
  file.onchange=async()=>{
   const f=file.files[0];file.value="";error.textContent="";
   if(!f)return;
   try{
    if(f.size>8192)throw Error();
    const raw=await f.text();
    if(tools.isConnected&&book.open&&!viewer.open&&!reader.open)restore(raw,id,c,open);
   }catch{error.textContent="Fichier incompatible. Ouvrez un parcours JSON du ticket nº "+id+"."}
  };
  if(i!==9)return;
  const data=readReview(Number(id)),report=by("case-report");
  if(!data||!report)return;
  by("summary-panel")?.remove();
  const panel=document.createElement("section");
  panel.id="summary-panel";
  panel.innerHTML='<div class="tag">Décisions et preuves</div><div class="pair"><div>Exercice local<b></b></div><div>Décision Mattermost · LAB<b></b></div></div><nav aria-label="Consulter le rapport"></nav><p></p><div id="summary-list"></div><button id="summary-proof">Consulter les preuves ↗</button>';
  report.before(panel);
  const [local,lab]=panel.querySelectorAll(".pair b");
  local.textContent=data.status;
  lab.textContent=c.relay.decision;
  const rows=by("summary-list"),proof=by("summary-proof");
  const tabs=panel.querySelector("nav");
  const sections=[
   ["hitl","Décision humaine","Demande et réponse locales. Seul le décideur peut autoriser la simulation.",
    data.history.filter(r=>r.i===4||r.i===6).map(r=>[r.title,r.text,r.time]),["request","resume",...decision,"return","readback"]],
   ["ai","Analyst et Critic","Verdicts archivés et explications reconstituées. Cause inconnue · Production DENY",
    data.events.filter(e=>e.kind==="Lecture guidée").map(e=>[e.source,e.title,e.why]),["audit","during","grafana"]],
   ["chat","Mattermost","#"+c.relay.channel+" · Fil scénarisé. Les réponses privées de cet exercice restent locales.",
    data.events.filter(e=>e.kind==="Scénario LAB").map(e=>[e.source,e.title,e.why]),["channel","resume","audit",...decision]],
   ["health","Santé",data.health?"Contrôle historique · "+data.health:"Aucun contrôle après action.",
    [["Critères",c.criteria,"Repli · "+c.fallback]],data.health?["after","during"]:["during"]]
  ];
  for(const [key,name,hint,items,docs] of sections){
   const tab=document.createElement("button");
   tab.id="summary-"+key;tab.textContent=name;tabs.append(tab);
   tab.onclick=()=>{
    for(const b of tabs.children)b.setAttribute("aria-pressed",String(b===tab));
    panel.querySelector("p").textContent=hint;
    rows.replaceChildren();
    for(const [label,value,detail] of items){
     const row=document.createElement("article"),title=document.createElement("b"),note=document.createElement("small");
     title.textContent=label;note.textContent=detail;
     row.append(title,document.createTextNode(value),note);rows.append(row);
    }
    proof.textContent=key==="health"&&!data.health?"Voir les mesures initiales ↗":"Consulter les preuves ↗";
    proof.onclick=()=>open(docs);
   };
  }
  // Read only recorded actions. A jump to the final report never implies intermediate work.
  const replay=document.createElement("button");
  replay.id="summary-replay";replay.textContent="Revoir le parcours";tabs.append(replay);
  let index=0;
  replay.onclick=()=>{
   for(const b of tabs.children)b.setAttribute("aria-pressed",String(b===replay));
   panel.querySelector("p").textContent="Journal local · Lecture seule. Les documents du LAB restent indépendants de cet exercice.";
   rows.innerHTML='<div id="review-controls"><button id="review-prev">← Précédent</button><output></output><button id="review-next">Suivant →</button></div><input id="review-position" type="range" min="0" aria-label="Événement du dossier"><article aria-live="polite"><b></b><span></span><small></small></article><div id="review-next-step"></div>';
   const range=by("review-position"),prev=by("review-prev"),next=by("review-next");
   const save=document.createElement("button");
   save.id="route-save";save.textContent="Enregistrer le parcours JSON · sans saisies privées";
   rows.append(save);
   save.onclick=()=>{
    const dataFile={...identity(id,c),events:data.history.map(r=>r.title),times:data.history.map(r=>r.time),position:index};
    const link=document.createElement("a");
    link.download="GLPI-"+id+"-parcours.json";
    link.href=URL.createObjectURL(new Blob([JSON.stringify(dataFile)],{type:"application/json"}));
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
   };
   const last=data.history.length-1;
   range.max=String(last);
   function seek(n){
    index=Math.max(0,Math.min(last,n));
    const r=data.history[index];
    range.value=String(index);
    prev.disabled=index===0;next.disabled=index===last;
    rows.querySelector("output").textContent=(index+1)+" / "+(last+1);
    rows.querySelector("b").textContent=r.phase+" · "+r.title;
    rows.querySelector("span").textContent=r.text;
    rows.querySelector("small").textContent=r.time+" · GLPI nº "+id+" · "+c.evidence;
    by("review-next-step").textContent=index===last?"Suite · "+data.next:"";
    const docs=r.i===8&&!data.health?["during"]:steps[r.i];
    proof.textContent="Archives de cette étape ↗";
    proof.onclick=()=>open(docs,r.phase);
   }
   range.oninput=()=>seek(range.valueAsNumber);
   prev.onclick=()=>seek(index-1);next.onclick=()=>seek(index+1);
   seek(index);
  };
  tabs.firstElementChild.click();
 }
 book.addEventListener("close",()=>{if(!book.open&&viewer.open)viewer.close()});
 const watch=new MutationObserver(update);
 watch.observe(nav,{childList:true});
 watch.observe(book,{attributes:true,attributeFilter:["open"]});
 update();
}
