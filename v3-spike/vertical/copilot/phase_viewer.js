// Optional offline companion. The casebook remains mounted and owns all decisions.
function installPhaseViewer(dossiers){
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
 </style>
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
 function update(){
  if(viewer.open)viewer.close();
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
  const keys=steps[i],assets=c.assets;
  const card=document.createElement("button");
  card.id="phase-card";card.innerHTML='<small></small><img alt=""><b></b>';
  const preview=keys.find(k=>assets[k].image);
  card.querySelector("small").textContent="ARCHIVES LAB · "+keys.length+" documents";
  const thumb=card.querySelector("img");
  if(preview)thumb.src=assets[preview].image;
  else thumb.hidden=true;
  card.querySelector("b").textContent=assets[keys[0]].title+" ↗";
  log.prepend(card);
  function open(){
   if(!book.open||!card.isConnected||viewer.open)return;
   const menu=by("phase-assets");
   menu.replaceChildren();
   function show(key){
    const doc=assets[key];
    magnify(false);
    by("phase-origin").textContent="GLPI nº "+id+" · "+phase.innerText.trim()+" · Lecture seule";
    by("phase-title").textContent=doc.title;
    by("phase-caption").querySelector("span").textContent=doc.note;
    by("phase-caption").querySelector("small").textContent=c.run+" · "+c.evidence+" · "+doc.source+" · Archive indépendante de vos choix";
    for(const b of menu.children)b.setAttribute("aria-pressed",String(b.dataset.asset===key));
    photo.hidden=zoom.hidden=!doc.image;
    table.hidden=!!doc.image;
    if(doc.image){photo.alt=doc.title;photo.src=doc.image}
    else{photo.removeAttribute("src");measurements(c,key==="after")}
   }
   for(const key of keys){
    const b=document.createElement("button");
    b.dataset.asset=key;b.textContent=assets[key].title;b.onclick=()=>show(key);menu.append(b);
   }
   show(keys[0]);viewer.showModal();
  }
  card.onclick=open;
 }
 book.addEventListener("close",()=>{if(!book.open&&viewer.open)viewer.close()});
 const watch=new MutationObserver(update);
 watch.observe(nav,{childList:true});
 watch.observe(book,{attributes:true,attributeFilter:["open"]});
 update();
}
