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
 #phase-files{margin-top:22px;border-top:1px solid #335571;padding-top:16px}
 #phase-files a{display:block;color:#a6e8ff;font-size:14px;text-decoration:none;padding:10px 12px;border-radius:9px;background:#143451;margin-top:8px}
 #phase-files a:hover,#phase-files a:focus-visible{outline:2px solid #51c6b3}
 #phase-files small{line-height:1.55}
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
 #noc-open{width:100%;margin-bottom:10px;border-color:#457894;background:#113655;color:#a6e8ff}
 #noc-s3{width:100%;align-self:start;padding:24px 3%;font-variant-numeric:tabular-nums;background:radial-gradient(ellipse at 92% 0,#143959,transparent 58%)}
 #noc-s3 h2{margin:4px 0 16px;font-size:26px;letter-spacing:-.03em}
 #noc-s3 small{color:#9bc1dc;letter-spacing:.04em}
 #noc-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
 #noc-metrics .noc-card{min-width:0;background:#10263ed9;border:1px solid #264663;border-radius:14px;padding:14px 18px}
 #noc-metrics strong{display:block;font-size:30px;letter-spacing:-.03em;color:var(--tone)}
 #noc-s3 .noc-ring{float:right;width:60px;height:60px;border-radius:50%;background:radial-gradient(circle,#10263e 55%,transparent 57%),conic-gradient(var(--tone) var(--part),#34516c 0)}
 #noc-s3 #phase-measures{width:100%;margin:12px 0}
 #noc-s3 caption{font-size:15px;margin:0;color:#a7c7df}
 #noc-s3 td,#noc-s3 th{padding:10px 6px;font-size:14px}
 #noc-s3 th{color:#a7c7df}
 #noc-s3 td:first-child{width:20%;color:#e4f2ff}
 #noc-s3 td:nth-child(2){width:14%}
 #noc-s3 td:last-child{width:18%;text-align:right}
 #noc-s3 .noc-value{display:block;height:24px;line-height:24px;color:var(--tone)}
 #noc-s3 .noc-track{height:24px;display:flex;align-items:center;position:relative;background:repeating-linear-gradient(90deg,#29435b 0 1px,transparent 1px 25%)}
 #noc-s3 .noc-track i{height:11px;width:var(--width);background:linear-gradient(90deg,color-mix(in srgb,var(--tone) 45%,#102640),var(--tone));border-radius:0 6px 6px 0}
 #noc-s3 .noc-track em{position:absolute;height:100%;border-left:2px dashed #ffce75;left:var(--limit)}
 #noc-s3 footer{display:flex;justify-content:space-between;align-items:center;gap:12px}
 #noc-s3 p{margin:10px 0;line-height:1.55;color:#d0e5f7}
 #noc-s3 #noc-mode{white-space:nowrap;font-size:14px}
 #noc-s3[data-compact=true] .noc-graph{display:none}
 #noc-s3[data-compact=true] td:first-child{width:auto}
 #noc-s3[data-compact=true] td:nth-child(2){width:24%}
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
 #summary-list .review-jump{display:block;margin-top:8px;color:#8ce5d2;border-color:#37617c}
 #decision-trace{border-left:3px solid #58d4bd;padding-left:14px}
 #decision-trace small{display:block;color:#b1c8de;margin:5px 0}
 #decision-trace details{margin:14px 0;color:#b1c8de}
 #decision-trace summary{cursor:pointer;color:#8ce5d2}
 #decision-trace button{margin-top:8px}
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
  <main><nav aria-label="Documents de cette étape"><div id="phase-assets"></div>
   <div id="phase-files"><small></small><a id="phase-download" download></a>
    <a id="phase-board" download hidden>↓ Tableau Grafana · JSON</a></div>
  </nav>
  <div id="phase-stage"><img id="phase-image" alt="">
   <div id="noc-s3" hidden>
    <small id="noc-origin"></small><h2></h2>
    <div id="noc-metrics"></div>
    <table id="phase-measures"></table>
    <footer><small id="noc-legend"></small><button id="noc-mode">Tableau seul</button></footer>
    <p id="noc-scope"></p>
   </div>
  </div></main>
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
 function downloads(id,c,key,doc){
  const file=by("phase-download"),board=by("phase-board");
  board.hidden=true;board.removeAttribute("href");board.removeAttribute("download");
  by("phase-files").querySelector("small").textContent="ARCHIVE LAB · GLPI Nº "+id;
  const base="GLPI-"+id+"-"+c.run+"-"+key;
  if(doc.image){
   file.textContent="↓ Capture affichée · PNG";
   file.download=base+".png";file.href=doc.image;
   if(key==="grafana"){
    const source=document.getElementById("s3-file-"+id);
    if(source?.download==="gamma-s3-"+id+".json"&&source.href.startsWith("data:application/json;base64,")){
     board.download=source.download;board.href=source.href;board.hidden=false;
     by("phase-files").querySelector("small").textContent+=" · TestData gamma-archive";
    }
   }
   return;
  }
  // Only observations from this ticket. An absent control is never a zero.
  const rows=[["ticket","scenario","run","incident","evidence","phase","object","http","duration_ms"]];
  for(const period of key==="after"?["during","after"]:["during"]){
   for(const [object,status,ms] of c[period]){
    rows.push([id,c.scenario,c.run,c.incident,c.evidence,period,object,status,ms.toFixed(3)]);
   }
  }
  const csv=rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
  file.textContent=key==="after"?"↓ Comparaison · CSV":"↓ Mesures initiales · CSV";
  file.download=base+".csv";file.href="data:text/csv;charset=utf-8,"+encodeURIComponent(csv);
 }
 const steps=[
  ["ticket","grafana"],["grafana","audit","during"],["during","grafana"],
  ["audit","during"],["request","channel","resume"],["resume","channel","audit"],
  ["resume","audit"],["resume","request"],["after","during"],["journal","return","readback"]
 ];
 const noc=by("noc-s3"),mode=by("noc-mode");
 function compact(value){
  noc.dataset.compact=String(value);
  mode.textContent=value?"Afficher les barres":"Tableau seul";
 }
 mode.onclick=()=>compact(noc.dataset.compact!=="true");
 function measurements(id,c,after){
  compact(false);
  const active=after?c.after:c.during,slow=id==="4",threshold=slow?500:null;
  const peak=Math.max(...active.map(r=>r[2])),ok=active.filter(r=>r[1]===200).length;
  const max=Math.ceil(Math.max(...c.during.concat(active).map(r=>r[2]))/(slow?250:5))*(slow?250:5);
  const mint="#69ebcc",red="#ff8898",amber="#ffcc72",blue="#8fc8ff";
  const time=ms=>ms.toFixed(3).replace(".",",")+" ms";
  const tone=([,code,ms])=>code!==200?red:slow&&ms>=threshold?amber:mint;
  by("noc-origin").textContent="NOC   /   NOVASHOP S3   /   GLPI Nº "+id+"   ·   ALERTE "+c.when.slice(0,19).replace("T"," ")+" UTC";
  noc.querySelector("h2").textContent=c.name;
  const cards=by("noc-metrics");
  cards.replaceChildren();
  function metric(label,value,color,fraction){
   const card=document.createElement("div");card.className="noc-card";
   card.innerHTML='<i class="noc-ring" aria-hidden="true"></i><small></small><strong></strong>';
   card.style.setProperty("--tone",color);
   card.style.setProperty("--part",100*fraction+"%");
   card.querySelector("small").textContent=label;
   card.querySelector("strong").textContent=value;
   cards.append(card);
  }
  metric("Lectures HTTP 200",ok+" / "+active.length,ok===active.length?mint:red,ok/active.length);
  metric("Temps maximal",time(peak),slow&&peak>=threshold?amber:blue,peak/max);
  if(slow){
   const high=active.filter(r=>r[2]>=threshold).length;
   metric("Lectures ≥ 500 ms",high+" / "+active.length,high?amber:mint,high/active.length);
  }else metric("Objets mesurés",active.length+" / "+c.during.length,blue,active.length/c.during.length);
  table.replaceChildren();
  table.createCaption().textContent=after?"Comparaison LAB · incident puis contrôle historique":"Mesures pendant l’incident";
  const head=table.createTHead().insertRow();
  for(const name of ["Objet S3","HTTP","Durée · 0 à "+max+" ms","Temps de lecture"]){
   const th=document.createElement("th");th.textContent=name;
   if(name.startsWith("Durée"))th.className="noc-graph";
   head.append(th);
  }
  const body=table.createTBody();
  for(const initial of c.during){
   const row=body.insertRow();
   row.insertCell().textContent=initial[0];
   const status=row.insertCell(),graph=row.insertCell(),duration=row.insertCell();
   graph.className="noc-graph";
   for(const sample of after?[initial,c.after.find(v=>v[0]===initial[0])]:[initial]){
    const color=sample?tone(sample):"#a7bacc";
    for(const [cell,value] of [[status,sample?sample[1]:"—"],[duration,sample?time(sample[2]):"Non mesuré"]]){
     const v=document.createElement("span");v.className="noc-value";v.textContent=value;
     v.style.setProperty("--tone",color);cell.append(v);
    }
    const bar=document.createElement("div");bar.className="noc-track";bar.setAttribute("aria-hidden","true");
    if(sample){
     bar.style.setProperty("--tone",color);
     bar.style.setProperty("--width",sample[2]/max*100+"%");
     bar.append(document.createElement("i"));
     if(slow){bar.style.setProperty("--limit",threshold/max*100+"%");bar.append(document.createElement("em"))}
    }
    graph.append(bar);
   }
  }
  by("noc-legend").textContent=(after?"Haut · incident　 Bas · contrôle　 Indicateurs du contrôle":"Rouge · erreur HTTP　 Vert · HTTP 200")+(slow?"　 Ambre · seuil de 500 ms":"");
  by("noc-scope").textContent=after?"Critères · "+c.criteria+". "+(active.length<c.during.length?"Les autres objets n’ont pas été remesurés.":""):c.scope;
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
    downloads(id,c,key,doc);
    magnify(false);
    by("phase-origin").textContent="GLPI nº "+id+" · "+origin+" · Lecture seule";
    by("phase-title").textContent=doc.title;
    by("phase-caption").querySelector("span").textContent=doc.note;
    by("phase-caption").querySelector("small").textContent=c.run+" · "+c.evidence+" · "+doc.source+" · Archive indépendante de vos choix";
    for(const b of menu.children)b.setAttribute("aria-pressed",String(b.dataset.asset===key));
    photo.hidden=zoom.hidden=!doc.image;
    noc.hidden=!!doc.image;
    if(doc.image){photo.alt=doc.title;photo.src=doc.image}
    else{photo.removeAttribute("src");measurements(id,c,key==="after")}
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
  const dashboard=document.createElement("button");
  dashboard.id="noc-open";dashboard.textContent="NOC S3 · Mesures et Grafana";
  dashboard.onclick=()=>{
   const compare=i===8||(i===9&&readReview(Number(id))?.health);
   open(compare?["after","during","grafana"]:["during","grafana"],"NOC S3");
  };
  tools.prepend(dashboard);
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
  const panel=document.createElement("div");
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
    data.history.flatMap((r,n)=>r.i===4||r.i===6?[[r.title,r.text,r.time,n]]:[]),["request","resume",...decision,"return","readback"]],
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
    for(const [label,value,detail,position] of items){
     const row=document.createElement("article"),title=document.createElement("b"),note=document.createElement("small");
     title.textContent=label;note.textContent=detail;
     row.append(title,document.createTextNode(value),note);rows.append(row);
     if(key==="hitl"){
      const jump=document.createElement("button");
      jump.className="review-jump";
      jump.textContent="Revoir l’événement "+(position+1)+" →";
      jump.setAttribute("aria-label",jump.textContent+" "+label);
      jump.onclick=()=>{
       index=position;
       replay.click();
       by("review-position").focus();
      };
      row.append(jump);
     }
    }
    proof.textContent=key==="health"&&!data.health?"Voir les mesures initiales ↗":"Consulter les preuves ↗";
    proof.onclick=()=>open(docs);
   };
  }
  const trace=document.createElement("button");
  trace.id="summary-trace";
  trace.textContent="Synthèse des décisions";
  tabs.insertBefore(trace,by("summary-ai"));
  trace.onclick=()=>{
   for(const b of tabs.children)b.setAttribute("aria-pressed",String(b===trace));
   panel.querySelector("p").textContent="GLPI nº "+id+" · "+c.incident+" · "+c.run+" · Cause inconnue · Production DENY";
   const body=document.createElement("div");
   body.id="decision-trace";
   rows.replaceChildren(body);
   const item=(label,value,detail)=>{
    const row=document.createElement("article");
    const title=document.createElement("b"),note=document.createElement("small");
    title.textContent=label;note.textContent=detail;
    row.append(title,document.createTextNode(value),note);
    body.append(row);
    return row;
   };
   const r=data.review;
   const bound=(v,expected)=>v?.candidate_id==="C001"&&v.verdict===expected&&
    Array.isArray(v.evidence_ids)&&v.evidence_ids.length===1&&v.evidence_ids[0]===c.evidence;
   const linked=bound(r?.analyst,"SELECT_CANDIDATE")&&bound(r?.critic,"AGREE_CANDIDATE");
   if(linked){
    item("Analyst · C001 retenu",c.alert+" "+c.scope,"Explication reconstituée à partir des mesures du LAB.");
    item("Critic · accord sur le signal",c.evidence+" · Même preuve pour les deux avis.",
     "Aucune seconde observation indépendante. Hypothèse à vérifier en LAB · "+c.hypothesis);
    const details=document.createElement("details");
    const summary=document.createElement("summary");
    summary.textContent="Revue archivée et reçu";
    details.append(summary);
    for(const line of [r.review_id,"Reçu SHA-256 · "+r.receipt_sha256,
      "Modèles historiques · Identité du fournisseur non attestée."]){
     const note=document.createElement("small");note.textContent=line;details.append(note);
    }
    body.append(details);
   }else{
    item("Revue indisponible","Les avis ne peuvent pas être reliés à cette preuve.","Aucun accord affiché.");
   }
   const n=data.history.findIndex(e=>e.i===6);
   const pos=n>=0?n:data.history.findIndex(e=>e.i===4&&e.title==="Sans réponse");
   const event=data.history[pos];
   const row=item("Décision humaine · exercice local",event?.title||"Aucune décision enregistrée",
    event?event.time+" · Aucun droit sur le service réel.":"Aucune autorisation.");
   if(event){
    const jump=document.createElement("button");
    jump.textContent=n>=0?"Relire le motif local →":"Revoir l’escalade →";
    jump.onclick=()=>{index=pos;replay.click();by("review-position").focus()};
    row.append(jump);
   }
   const execution=data.history.find(e=>e.i===7);
   item("Exécution · simulation",execution?.title||"Non effectuée",
    data.health?"Santé historique du LAB · "+data.health+" · Aucun lien causal établi.":"Aucun contrôle après action.");
   item("Suite proposée",data.next,"Ticket historique ouvert.");
   proof.textContent=linked?"Voir la revue et les mesures ↗":"Voir les mesures initiales ↗";
   proof.onclick=()=>open(linked?["audit","during","grafana"]:["during"],"Synthèse des décisions");
  };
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
    range.setAttribute("aria-valuetext",(index+1)+" / "+(last+1)+" · "+r.title);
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
