// Local, static illustrations. All values from the API are inserted as text nodes.
"use strict";
// Facts live only as long as their verified view. Never join by a display label alone.
const runFacts=new WeakMap();
// Each importer owns its validated choices and revokes them on reset.
const studioSources=new Map();
let studioChanged=()=>{};
function studioSource(name,entries){
 studioSources.set(name,entries);studioChanged();
}
const domains={application:"Applications",cache:"Cache",cloud:"Cloud",compute:"Serveurs",database:"Bases de données",
   data_protection:"Sauvegarde",endpoint:"Postes de travail",facilities:"Énergie et refroidissement",identity:"Identité",
   kubernetes:"Kubernetes",loadbalancing:"Répartition de charge",messaging:"Messagerie",network:"Réseau",
   security:"Sécurité",storage:"Stockage",virtualization:"Virtualisation"};
const cmdbOutcomes={ALIGNED:"Contrôle pertinent",EXPECTED_ABSTENTION:"Abstention attendue",EXCESS_ABSTENTION:"Abstention excessive",
       UNSUPPORTED_SELECTION:"Choix sans signal",UNSUPPORTED_CAUSE:"Cause non étayée",SIGNAL_MISMATCH:"Preuve incorrecte",
       WRONG_CHECK:"Contrôle inadapté",INVALID:"Réponse invalide",NOT_RUN:"Sans réponse"};
$("gx-queue").insertAdjacentHTML("beforebegin",`<div id="gx-launch">
 <div class="gx-cards">
 <article class="gx-card">
  <svg class="gx-art" aria-hidden="true" viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"><rect x="14" y="12" width="72" height="48" rx="8" fill="white"/><path d="M15 25h70M22 19h1m6 0h1M39 68h23m-12-8v8"/><rect x="45" y="35" width="48" height="30" rx="5" fill="#d4e6ff"/><path d="M46 43h46M53 56h9m-37-22h12m-12 8h7"/><circle cx="84" cy="21" r="11" fill="#2464da"/><path d="M84 15v7m0 4v1" stroke="white"/></svg>
  <span>Application</span><h3>Paiement ralenti</h3><p>Suivez une dégradation de la latence, le signalement client et l’alerte associée.</p>
  <button type="button" id="overview-create" aria-label="Ouvrir le scénario · Paiement ralenti"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9z"/></svg>Ouvrir le scénario</button>
 </article>
 <article class="gx-card">
  <svg class="gx-art" aria-hidden="true" viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"><rect x="10" y="10" width="80" height="56" rx="8" fill="white"/><path d="M20 21v35h59" opacity=".3"/><path d="M21 47h13l6-8 7 10 8-24 8 12 8-15h9" stroke-width="3"/><circle cx="78" cy="22" r="5" fill="#b4f1de"/><path d="M23 47h55" stroke-dasharray="3 5" opacity=".5"/></svg>
  <span>Performance</span><h3>Pic de latence</h3><p>Comparez la latence de référence et celle de l’incident, puis examinez les preuves.</p>
  <button type="button" id="gx-latency" aria-label="Ouvrir le scénario · Pic de latence"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9z"/></svg>Ouvrir le scénario</button>
 </article>
 <article class="gx-card">
  <svg class="gx-art" aria-hidden="true" viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"><path d="M50 38v10M19 54v-6h62v6"/><rect x="25" y="6" width="50" height="15" rx="4" fill="white"/><rect x="25" y="23" width="50" height="15" rx="4" fill="white"/><path d="M32 13h2m5 0h2m17 0h10M32 30h2m5 0h2m17 0h10"/><g fill="#e1daff"><rect x="9" y="54" width="20" height="14" rx="3"/><rect x="40" y="54" width="20" height="14" rx="3"/><rect x="71" y="54" width="20" height="14" rx="3"/></g></svg>
  <span>Infrastructure</span><h3>Scénarios du Twin</h3><p>Choisissez un incident modélisé parmi les scénarios associés au catalogue.</p>
  <button type="button" id="gx-catalog" aria-label="Choisir un scénario · Scénarios du Twin"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6l9-4 9 4-9 4zM3 12l9 4 9-4M3 18l9 4 9-4"/></svg>Choisir un scénario</button>
 </article>
 </div>
 <div id="gx-options" hidden>
  <label for="gx-model">Scénario modélisé · instant 1</label>
  <select id="gx-model"></select>
  <button type="button" id="gx-start"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9z"/></svg>Lancer ce scénario</button>
  <a href="#enterprise-discovery">Catalogue détaillé</a>
 </div>
 <p id="gx-feedback" role="status" hidden></p>
</div>`);
$("overview-content").insertAdjacentHTML("beforebegin",`<div id="gx-source" hidden></div><div id="gx-guide" hidden>
 <div><strong id="gx-stage"></strong><p id="gx-hint"></p></div>
 <button type="button" id="gx-prev">← Précédent</button>
 <button type="button" id="gx-all">Vue complète</button>
 <button type="button" id="gx-next"></button>
</div><section id="gx-brief" aria-label="Synthèse du dossier LAB" hidden></section>`);
(()=>{
 const icons={
  pulse:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12h5l3-9 4 18 3-9h5"/></svg>',
  grid:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z"/></svg>',
  list:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 5h13M8 12h13M8 19h13M3 5h1M3 12h1M3 19h1"/></svg>',
  catalog:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6l9-4 9 4-9 4zM3 12l9 4 9-4M3 18l9 4 9-4"/></svg>',
  network:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2h6v6H9zM2 16h6v6H2zM16 16h6v6h-6zM12 8v4M5 16v-4h14v4"/></svg>',
  book:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15"/></svg>',
  shield:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l9 4v6q-1 7-9 10-8-3-9-10V6zM8 12l3 3 5-6"/></svg>',
  search:'<svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0zm-2 5 6 6"/></svg>'
 };
 for(const item of document.querySelectorAll("i[data-gx]"))item.outerHTML=icons[item.dataset.gx];
})();
// Offer only associations accepted by discoveryScenarioIndex, never free-form payloads.
const guidedModels=new Map();
function setGuidedModels(index){
 guidedModels.clear();
 const select=$("gx-model");
 select.replaceChildren(new Option("Sélectionnez un scénario",""));
 $("gx-options").hidden=true;$("gx-start").disabled=true;
 if(!index)return;
 function add(campaign,scenario_id,group){
  const key=campaign+"/"+scenario_id;
  guidedModels.set(key,{campaign,scenario_id,tick:1});
  select.append(new Option(group+" · "+scenario_id.replaceAll("_"," "),key));
 }
 for(const row of index.assets.values())add("ENTERPRISE_DATACENTER_V3",row.scenario_id,"Datacenter");
 for(const scenarios of index.expandedByIncident.values())
  for(const id of scenarios)add("ENTERPRISE_EXPANDED_V2",id,"Entreprise");
}
(()=>{
 const feedback=$("gx-feedback"),choices=$("gx-model");
 const controls=["overview-create","gx-latency","gx-start","gx-catalog"].map(id=>$(id));
 let pending=false;
 function message(value){
  feedback.textContent=value;feedback.hidden=!value;
 }
 function lock(value){
  pending=value;
  for(const button of controls)button.disabled=value;
  choices.disabled=value;
  $("gx-start").disabled=value||!guidedModels.has(choices.value);
  $("gx-launch").setAttribute("aria-busy",String(value));
 }
 choices.addEventListener("change",()=>lock(pending));
 $("gx-catalog").addEventListener("click",()=>{
  if(pending)return;
  message("Lecture des scénarios du Twin…");lock(true);
  $("gx-catalog").addEventListener("catalog-ready",()=>{
   lock(false);
   if(!guidedModels.size){message("Aucun scénario vérifié disponible. Les deux scénarios de latence restent accessibles. · DENY");return;}
   message("");$("gx-options").hidden=false;choices.focus();
  },{once:true});
  if(!$("discovery-load").disabled)$("discovery-load").click();
 });
 async function launch(enterprise,model=null){
  if(pending)return;
  lock(true);message("Ouverture du dossier LAB…");
  const request=createDynamic(enterprise,model),generation=dynamicGeneration;
  try{
   const receipt=await request,created=receipt?.run;
   if(generation!==dynamicGeneration){message("");return;}
   if(!created||!/^RUN-[A-F0-9]{16}$/.test(created.run_id)||!/^INC-CI-INGEST-[a-f0-9]{32}$/.test(created.incident_id)){
    invalidateCatalogueContext();
    message("Création non confirmée. Actualisez la file avant de réessayer. · UNKNOWN / DENY");return;
   }
   message("Lecture du contexte et vérification des preuves…");
   // Pin the pair before rendering. Do not follow a newer selection.
   selectDynamicRun(created.run_id,created.incident_id);
   resetDynamicApproval();
   const verified=await loadContext(false,created.run_id,receipt.evidence);
   if(generation!==dynamicGeneration&&verified!==false){message("");return;}
   if($("overview-content").hidden||selectedDynamicRun!==created.run_id||overviewIncident!==created.incident_id){
    message("Contexte non confirmé pour "+created.run_id+". Retrouvez ce Run dans la file. · UNKNOWN / DENY");return;
   }
   // Display the synthetic input sequence, never infer an observed result.
   const source=$("gx-source"),label=document.createElement("strong");
   label.textContent="Signaux du scénario";
   const signals=model?[model.scenario_id,"Instant "+model.tick]:receipt.rows.map(row=>{
    if(row.kind==="log")return "Signalement client";
    if(row.kind==="event")return "Alerte";
    return (row.observation.phase==="baseline"?"Référence ":"Incident ")+row.observation.value+" ms";
   });
   source.replaceChildren(label);
   const core=runFacts.get($("overview-context-summary").firstChild);
   if(core)runFacts.set(label,{context:core.context,evidence:receipt.evidence,
    latency:model?null:guidedLatencyPair(receipt.rows),scenario:model?.scenario_id||(enterprise?"Paiement ralenti":"Pic de latence"),modeled:!!model});
   for(const text of signals){
    const signal=document.createElement("span");signal.textContent=text;source.append(signal);
   }
   window.gammaReferences?.bind(model?model.campaign+"/"+model.scenario_id:enterprise?"payment":"latency");
   source.hidden=false;
   renderGuidedBrief(receipt.rows,model,created);
   message("");
   document.querySelector('.gamma-journey [data-ux="1"]').click();
   return created.run_id;
  }finally{lock(false);}
 }
 studioSource("Nouveau dossier LAB",[
  {label:"Paiement ralenti",open:()=>launch(true)},
  {label:"Pic de latence",open:()=>launch(false)}
 ]);
 new MutationObserver(()=>studioSource("Catalogue Twin",[...guidedModels].map(([key,model])=>({
  label:key,open:()=>guidedModels.get(key)===model?launch(true,model):null
 })))).observe(choices,{childList:true});
 $("overview-create").addEventListener("click",()=>launch(true));
 $("gx-latency").addEventListener("click",()=>launch(false));
 $("gx-start").addEventListener("click",()=>{
  const model=guidedModels.get(choices.value);
  if(model)launch(true,model);
 });
})();

// Compare exact, unique ID/hash pairs, independent of server ordering.
// No coercion, no partial overlap, and no empty or oversized receipt.
function sameEvidenceSet(expected,actual){
 const index=items=>{
  if(!Array.isArray(items)||!items.length||items.length>100)return null;
  const result=new Map();
  for(const item of items){
   if(!validString(item?.evidence_id)||typeof item.payload_hash!=="string"||
      !/^[a-f0-9]{64}$/.test(item.payload_hash)||result.has(item.evidence_id))return null;
   result.set(item.evidence_id,item.payload_hash);
  }
  return result;
 };
 const left=index(expected),right=index(actual);
 return Boolean(left&&right&&left.size===right.size&&[...left].every(([id,hash])=>right.get(id)===hash));
}

// Only the confirmed, synthetic launch inputs are charted. No inferred recovery.
function guidedLatencyPair(rows){
 if(!Array.isArray(rows))return null;
 const pair=["baseline","incident"].map(phase=>rows.filter(r=>r?.synthetic===true&&
  r.kind==="metric"&&r.observation?.metric==="latency_ms"&&r.observation.phase===phase));
 if(pair.some(group=>group.length!==1))return null;
 const values=pair.map(group=>group[0].observation.value);
 if(values.some(v=>typeof v!=="number"||!Number.isFinite(v)||v<0)||Math.max(...values)===0)return null;
 return values;
}
function renderGuidedBrief(rows,model,created){
 const brief=$("gx-brief"),source=$("gx-source");
 brief.hidden=true;brief.replaceChildren();
 if(source.hidden||$("overview-content").hidden||selectedDynamicRun!==created.run_id||
    overviewIncident!==created.incident_id)return;
 const elem=(tag,cls,value)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(value!==undefined)e.textContent=value;return e;};
 const intro=elem("div","gx-brief-intro");
 intro.append(elem("p","gx-brief-label","ENVIRONNEMENT LAB · SCÉNARIO CONTRÔLÉ"),
              elem("h3","",model?model.scenario_id.replaceAll("_"," "):
                 (Array.isArray(rows)&&rows.some(r=>r.kind==="log")?"Paiement ralenti":"Pic de latence")),
              elem("p","gx-brief-note","Création et relecture : références de preuve concordantes. Cause non établie · Policy DENY."));
 const facts=elem("dl","gx-brief-facts");
 for(const [label,id] of [["Preuves vérifiées","overview-evidence-count"],["Nœuds potentiels","overview-impact-count"]]){
  const value=$(id).textContent;
  if(!/^\d+$/.test(value))continue;
  const fact=elem("div");fact.append(elem("dt","",label),elem("dd","",value));facts.append(fact);
 }
 const evidenceLink=elem("button","gx-brief-evidence","Examiner les preuves");evidenceLink.type="button";
 evidenceLink.addEventListener("click",()=>{
  if(brief.hidden||source.hidden||$("overview-content").hidden||
     selectedDynamicRun!==created.run_id||overviewIncident!==created.incident_id)return;
  const evidence=$("overview-evidence"),details=evidence.closest("details");
  if(details)details.open=true;
  evidence.tabIndex=-1;evidence.focus({preventScroll:true});evidence.scrollIntoView({block:"start",behavior:"instant"});
 });
 intro.append(facts,evidenceLink);
 const detail=elem("div","gx-brief-detail");
 const pair=model?null:guidedLatencyPair(rows);
 if(pair){
  const [base,incident]=pair,max=Math.max(...pair);
  const number=new Intl.NumberFormat("fr-FR",{maximumFractionDigits:2});
  const chart=elem("div","gx-latency-chart");chart.setAttribute("role","img");
  chart.setAttribute("aria-label","Signaux de latence du scénario : référence "+number.format(base)+" ms, incident "+number.format(incident)+" ms. Aucun rétablissement mesuré.");
  chart.append(elem("h4","","Latence de référence et incident"));
  for(const [i,value] of pair.entries()){
   const row=elem("div","gx-latency-row"),track=elem("div","gx-latency-track"),bar=elem("div","gx-latency-fill");
   bar.style.width=(100*value/max)+"%";track.append(bar);
   row.append(elem("span","",i?"Incident":"Référence"),track,elem("strong","",number.format(value)+" ms"));chart.append(row);
  }
  if(base>0&&Number.isFinite(incident/base)){
   const multiple=incident/base;
   chart.append(elem("p","gx-latency-multiple",number.format(multiple)+"× la référence"));
  }
  chart.append(elem("p","gx-brief-note","Signaux du scénario contrôlé. Rétablissement non vérifié."));
  detail.append(chart);
 }else if(model){
  detail.append(elem("h4","","Scénario modélisé"),
                elem("p","gx-brief-note","Le Twin décrit des relations et des expositions potentielles. Ni panne observée ni causalité déduite."));
 }else{
  detail.append(elem("h4","","Latence indisponible"),
                elem("p","gx-brief-note","Les signaux de ce dossier ne permettent pas une comparaison. Rétablissement non vérifié."));
 }
 const identity=elem("p","gx-brief-id",created.run_id);
 brief.append(intro,detail,identity);brief.hidden=false;
}
// Reset even when a selection changes asynchronously or the full view is requested.
new MutationObserver(()=>{
 if($("gx-source").hidden||!$("gx-source").childNodes.length){
  $("gx-brief").hidden=true;$("gx-brief").replaceChildren();
 }
}).observe($("gx-source"),{attributes:true,attributeFilter:["hidden"],childList:true});
(()=>{
 const by=id=>document.getElementById(id);
 const content=by("overview-content"), steps=[...document.querySelectorAll(".gamma-journey [data-ux]")];
 const targets=[document.querySelector(".gamma-catalogue"),document.querySelector(".gamma-studio-context"),
  by("overview-policy").closest("section"),by("overview-journey-read").closest("section"),by("overview-memory-read").closest("section")];
 const workspace=by("operator-overview"),guideBar=by("gx-guide");
 const hints=[
  "",
  "Repérez les nœuds exposés, puis confrontez l’hypothèse aux preuves.",
  "Examinez la proposition. L’évaluation Policy et la validation humaine sont distinctes.",
  "Consultez le suivi puis comparez deux Runs indépendants pour vérifier le rétablissement.",
  "Consultez les résolutions passées. Ces archives ne prouvent pas la résolution du dossier actif."
 ];
 const names=["File","Diagnostic","Décision","Vérification","Learn"];
 // These are reading steps, independent of the actual Core and Worker states.
 function showAll(){
  delete workspace.dataset.stage;
  guideBar.hidden=true;
 }
 function guide(i){
  if(!i){showAll();mark(0);targets[0].focus();targets[0].scrollIntoView({block:"start"});return;}
  if(content.hidden)return;
  workspace.dataset.stage=String(i);mark(i);
  by("gx-stage").textContent="Étape "+(i+1)+" sur 5 · "+names[i];
  by("gx-hint").textContent=hints[i];
  by("gx-next").textContent=i===4?"Retour aux scénarios":"Suivant · "+names[i+1]+" →";
  window.gammaReferences?.stage(i);
  guideBar.hidden=false;
  guideBar.focus({preventScroll:true});
  workspace.scrollIntoView({block:"start",behavior:"instant"});
 }
 guideBar.tabIndex=-1;
 by("gx-prev").addEventListener("click",()=>{
  const i=Number(workspace.dataset.stage);
  if(i===1){showAll();mark(0);by("overview-create").focus();return;}
  if(i>1&&i<=4)visit(i-1);
 });
 by("gx-next").addEventListener("click",()=>{
  const i=Number(workspace.dataset.stage);
  if(i===4){showAll();mark(0);by("overview-create").focus();return;}
  visit(i+1);
 });
 by("gx-all").addEventListener("click",()=>{
  const target=targets[Number(workspace.dataset.stage)];
  showAll();by("gx-source").hidden=true;target.tabIndex=-1;target.focus();target.scrollIntoView({block:"start"});
 });
 for(const link of document.querySelectorAll('header a[href="#operator-overview"],header a[href="#gx-queue"]')){
  link.addEventListener("click",()=>{showAll();mark(0);});
 }
 window.addEventListener("hashchange",()=>{
  if(["#operator-overview","#gx-queue"].includes(location.hash)){showAll();mark(0);}
 });

 const panel=by("ux-case"), quick=steps.map((step,i)=>{
  const b=document.createElement("button");b.type="button";b.textContent=step.firstChild.textContent;
  b.onclick=()=>visit(i);panel.querySelector("nav").append(b);return b;
 });
 const mark=i=>[...steps,...quick].forEach((b,j)=>{if(j%steps.length===i)b.setAttribute("aria-current","step");else b.removeAttribute("aria-current");});
 function visit(i){
  if(i && content.hidden)return;
  if(!by("gx-source").hidden){guide(i);return;}
  // Existing dossiers keep all panels and the keyboard shortcuts in full view.
  mark(i);
  const target=targets[i];target.tabIndex=-1;target.focus({preventScroll:true});
  target.scrollIntoView({block:"start",behavior:"instant"});
 }
 steps.forEach((b,i)=>b.addEventListener("click",()=>visit(i)));
 function sync(){
  const id=by("overview-identity").textContent.split(" · ")[0];
  const open=!content.hidden&&/^RUN-[A-F0-9]{16}$/.test(id);
  panel.hidden=!open;
  by("ux-run").textContent=open?id:"";
  const count=(key,noun)=>{const n=by("overview-"+key+"-count").textContent;return n+" "+noun+(n==="1"?"":"s");};
  by("ux-counts").textContent=open?count("evidence","preuve")+" · "+count("impact","nœud"):"";
  steps.forEach((b,i)=>b.disabled=i>0&&content.hidden);
  if(!open)showAll();
  mark(open?Number(workspace.dataset.stage||1):0);
  by("ux-instruction").textContent=content.hidden?"Ouvrez un scénario LAB ou reprenez un dossier dans la file.":"Dossier ouvert · Les étapes indiquent votre position dans le parcours. Chaque action reste explicite.";
 }
 for(const key of ["identity","impact-count","evidence-count"])new MutationObserver(sync).observe(by("overview-"+key),{childList:true,subtree:true,characterData:true});
 new MutationObserver(sync).observe(content,{attributes:true,attributeFilter:["hidden"]});
 sync();
 for(const [index,target] of targets.entries()){
  if(!index)continue;
  const nav=document.createElement("nav");nav.className="ux-stage-links";nav.setAttribute("aria-label","Navigation entre les étapes");
  const back=document.createElement("a");back.className="ux-back";back.href="#operator-overview";
  back.textContent="↑ Retour au parcours";back.addEventListener("click",showAll);nav.append(back);
  for(const next of [index-1,index+1]){
   if(next<0||next>=targets.length)continue;
   const button=document.createElement("button");button.type="button";
   button.textContent=(next<index?"← ":"→ ")+steps[next].firstChild.textContent.trim();
   button.addEventListener("click",()=>visit(next));nav.append(button);
  }
  target.append(nav);
 }
 by("ux-reset").addEventListener("click",()=>{
  for(const id of ["queue-query","queue-severity","queue-status"])by(id).value="";
  by("queue-sort").value="severity";by("queue-query").dispatchEvent(new Event("input"));by("queue-query").focus();
 });
})();


// The Enterprise graph exposes overlapping categories (e.g. assets and application hosts).
// Validate each reference against the loaded inventory; count a node only once overall.
function normalizeTwinImpact(exposure,inventory){
 if(!exposure||typeof exposure!=="object"||Array.isArray(exposure)||!inventory?.nodes)throw Error("invalid exposure");
 const categories=Object.entries(exposure),entries=new Map();
 if(categories.length>32)throw Error("too many categories");
 for(const [kind,nodes] of categories){
  if(!kind.trim()||kind.length>80||!Array.isArray(nodes)||nodes.length>100)throw Error("invalid category");
  const seen=new Set();
  for(const node of nodes){
   const known=inventory.nodes.get(node?.node_id);
   if(!known||typeof node.name!=="string"||node.name!==known.name||seen.has(node.node_id)||
      (node.type!==undefined&&node.type!==known.type))throw Error("invalid inventory reference");
   seen.add(node.node_id);
   if(!entries.has(node.node_id))entries.set(node.node_id,{id:node.node_id,name:known.name,kinds:[]});
   entries.get(node.node_id).kinds.push(kind);
  }
 }
 return [...entries.values()];
}

// A dependency chain must follow a consistent direction. A shared rack or
// service may still be explored as a separate, purely topological connection.
function twinShortestPath(graph,root,target,depth,direction=0){
 if(!graph?.nodes.has(root)||!graph.nodes.has(target)||!Number.isInteger(depth)||depth<1||depth>3)throw Error("invalid path scope");
 const visited=new Map([[root,{steps:[]}]]),queue=[root];
 const edges=[...graph.edges].sort((a,b)=>JSON.stringify([a.source_id,a.target_id,a.relation_type]).localeCompare(JSON.stringify([b.source_id,b.target_id,b.relation_type])));
 for(let i=0;i<queue.length;i++){
  const id=queue[i],steps=visited.get(id).steps;
  if(id===target)return steps;
  if(steps.length>=depth)continue;
  for(const edge of edges){
   if(direction!==0&&!["requires","depends_on","depends"].includes(edge.relation_type))continue;
   const next=direction>=0&&edge.source_id===id?edge.target_id:direction<=0&&edge.target_id===id?edge.source_id:null;
   if(next&&!visited.has(next)){visited.set(next,{steps:[...steps,{from:id,to:next,source:edge.source_id,target:edge.target_id,relation:edge.relation_type}]});queue.push(next);}
  }
 }
 return null;
}

function twinRoute(graph,root,target,depth){
 const forward=twinShortestPath(graph,root,target,depth,1);
 const reverse=twinShortestPath(graph,root,target,depth,-1);
 if(forward&&(!reverse||forward.length<=reverse.length))return {steps:forward,kind:"requires"};
 if(reverse)return {steps:reverse,kind:"dependent"};
 return {steps:twinShortestPath(graph,root,target,depth),kind:"neighbor"};
}

// Incident-linked typed Twin explorer. Reuse the validated Enterprise inventory
// and its existing renderer; never infer edges from impact depth or node counts.
(()=>{
 const by=id=>document.getElementById(id);
 const tree=by("gx-tree");
 if(!tree||by("gx-relations"))return;
 const panel=document.createElement("section");
 panel.id="gx-relations";
 panel.setAttribute("aria-label","Explorateur des relations Twin du dossier");
 panel.style.cssText="margin:14px 0;padding:14px;border:1px solid #c8d4e0;border-radius:12px;background:#fff";
 const heading=document.createElement("h4");heading.textContent="Relations typées du graphe Twin";
 const note=document.createElement("p");
 note.textContent="Inventaire LAB validé · Relations typées uniquement. Une dépendance n’établit ni panne ni causalité.";
 const load=document.createElement("button");load.type="button";load.id="gx-relations-load";load.textContent="Charger la topologie relationnelle";
 const root=document.createElement("select");root.id="gx-relations-root";root.setAttribute("aria-label","Actif Twin à explorer");root.disabled=true;root.style.cssText="max-width:100%;margin:6px";
 const depth=document.createElement("select");depth.id="gx-relations-depth";depth.setAttribute("aria-label","Profondeur des relations Twin");depth.style.cssText="max-width:100%;margin:6px";
 for(const [value,label] of [["1","Relations directes · 1 niveau"],["2","Dépendances étendues · 2 niveaux"],["3","Vue étendue · 3 niveaux"]])depth.append(new Option(label,value));
 const show=document.createElement("button");show.type="button";show.id="gx-relations-show";show.textContent="Afficher les relations";show.disabled=true;
 const status=document.createElement("p");status.id="gx-relations-status";status.setAttribute("role","status");status.setAttribute("aria-live","polite");status.textContent="Aucune topologie chargée · DENY";
 const impactButton=document.createElement("button");impactButton.type="button";impactButton.id="gx-relations-impact";impactButton.textContent="Prévisualiser l’exposition potentielle";impactButton.disabled=true;
 let impactRoot=null,impactNodes=new Map(),impactEntries=[],inventoryEpoch=0,guidedRequest=null,guidedGraph=null;

 const view=document.createElement("div");view.id="gx-relations-view";
 panel.append(heading,note,load,root,depth,show,impactButton,status,view);
 tree.insertAdjacentElement("afterend",panel);

 function render(){
  const state=by("inventory-graph-state");
  if(!guidedGraph||guidedGraph!==inventoryGraph||!guidedGraph.nodes.has(root.value)||by("overview-content").hidden){status.textContent="Topologie à recharger · UNKNOWN / DENY";view.replaceChildren();return;}
  by("inventory-root").value=root.value;
  by("inventory-depth").value=depth.value;
  by("inventory-root").dispatchEvent(new Event("change"));
  const node=id=>{const n=guidedGraph.nodes.get(id);return {id,name:n.name,type:n.type};};
  const edges=directRelations(guidedGraph,root.value,Number(depth.value)).map(e=>({source:node(e.source_id),target:node(e.target_id),relation:e.relation_type}));
  const distance=new Map([[root.value,0]]);
  for(const queue=[root.value];queue.length;){
   const current=queue.shift(),level=distance.get(current);
   for(const edge of edges){
    const next=edge.source.id===current?edge.target.id:edge.target.id===current?edge.source.id:null;
    if(next&&!distance.has(next)){distance.set(next,level+1);queue.push(next);}
   }
  }
  const layerFor=type=>{
   const t=type.toLowerCase();
   if(/^(application|service)$/.test(t))return "Applications";
   if(/^(site_power|ups|pdu|power_supply|cooling)$/.test(t))return "Énergie & refroidissement";
   if(/^(compute|esxi_host|nova_compute|container_platform|container)$/.test(t))return "Compute";
   if(/^(network|virtual_network|load_balancer|firewall|vpn|dns)$/.test(t))return "Network & sécurité";
   if(/^(database|storage|cache|message_broker|backup|object_storage|san_path|nas_share|object_pool|san_volume|san_controller|san_fabric|nas_node|nas_volume|object_endpoint|object_bucket)$/.test(t))return "Données & stockage";
   if(/^(identity|user_group|user|endpoint|certificate|registry)$/.test(t))return "Identité & terminaux";
   return "Infrastructure";
  };
  const heading=document.createElement("p");
  heading.textContent="Actif sélectionné · "+root.value;
  heading.style.cssText="font-weight:700;margin:12px 0 8px";
  const legend=document.createElement("p");
  legend.textContent="Parcours topologique par couches et relations typées. Le niveau indique la distance au nœud racine ; aucune panne ni causalité n’est déduite.";
  legend.style.cssText="font-size:.9rem;color:#526174;margin:0 0 10px";
  const layers=document.createElement("div");layers.id="gx-relations-layers";
  layers.setAttribute("aria-label","Couches techniques traversées");
  layers.style.cssText="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 14px";
  const groups=new Map();
  for(const edge of edges){
   const from=layerFor(edge.source.type),to=layerFor(edge.target.type),key=from+" → "+to;
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(edge);
  }
  const layerNames=[...new Set(edges.flatMap(edge=>[layerFor(edge.source.type),layerFor(edge.target.type)]))];
  for(const name of layerNames){
   const chip=document.createElement("span");chip.textContent=name;
   chip.style.cssText="display:inline-block;padding:5px 9px;border-radius:20px;background:#e8eef5;color:#26384d;font-size:.82rem;font-weight:700";
   layers.append(chip);
  }
  const graph=document.createElement("div");
  graph.id="gx-relations-diagram";graph.setAttribute("role","list");
  graph.setAttribute("aria-label","Relations typées groupées par couches et niveau");
  graph.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:12px";
  const svgNS="http://www.w3.org/2000/svg";
  const visibleIds=new Set(edges.flatMap(edge=>[edge.source.id,edge.target.id]));
  const pathPanel=document.createElement("section");pathPanel.id="gx-twin-path";
  const pathTitle=document.createElement("h5");pathTitle.textContent="Explorer un chemin de dépendances";
  const pathLabel=document.createElement("label");pathLabel.htmlFor="gx-twin-target";pathLabel.textContent="Actif de destination";
  const target=document.createElement("select");target.id="gx-twin-target";target.append(new Option("Sélectionnez un actif",""));
  for(const id of [...visibleIds].sort())if(id!==root.value){const n=guidedGraph.nodes.get(id);target.append(new Option(n.name+" · "+id,id));}
  target.disabled=target.options.length===1;
  const pathResult=document.createElement("div");pathResult.id="gx-twin-path-result";pathResult.setAttribute("role","status");
  const evidencePanel=document.createElement("details");evidencePanel.id="gx-twin-path-evidence";
  const evidenceTitle=document.createElement("summary");evidenceTitle.textContent="Preuves du dossier actif (non attribuées aux relations)";
  evidencePanel.append(evidenceTitle);
  const scope=componentScope;
  if(scope?.run===selectedDynamicRun&&scope.incident===overviewIncident){
   const text=document.createElement("p");text.textContent=scope.evidence.length+" références vérifiées · "+scope.run+". Aucun lien individuel n’est attesté par ces références.";evidencePanel.append(text);
   const list=document.createElement("ul");
   for(const e of scope.evidence){const li=document.createElement("li");li.textContent=e.evidence_id+" · SHA-256 "+e.payload_hash;list.append(li);}
   evidencePanel.append(list);
  }
  pathPanel.append(pathTitle,pathLabel,target,pathResult,evidencePanel);
  function showPath(){
   for(const item of graph.querySelectorAll("[data-path-edge]"))item.removeAttribute("data-path-edge");
   pathResult.replaceChildren();
   if(guidedGraph!==inventoryGraph||by("overview-content").hidden||!target.value)return;
   const {steps,kind}=twinRoute(guidedGraph,root.value,target.value,Number(depth.value));
   if(!steps){pathResult.textContent="Aucun chemin dans le périmètre affiché.";return;}
   const start=guidedGraph.nodes.get(root.value).name,end=guidedGraph.nodes.get(target.value).name;
   const description=kind==="neighbor"?"Voisinage uniquement. Aucune chaîne de dépendance orientée à cette profondeur.":
    (kind==="dependent"?end+" dépend de "+start:start+" dépend de "+end)+".";
   const summary=document.createElement("p");summary.dataset.routeKind=kind;
   summary.textContent=description+" "+steps.length+" relation(s) · parcours topologique, non causal.";
   const list=document.createElement("ol");list.className="gx-twin-path-steps";
   for(const step of steps){
    const row=document.createElement("li"),name=document.createElement("strong"),meta=document.createElement("small");
    name.textContent=guidedGraph.nodes.get(step.from).name+" → "+guidedGraph.nodes.get(step.to).name;
    meta.textContent=guidedGraph.nodes.get(step.source).name+" — "+step.relation+" → "+guidedGraph.nodes.get(step.target).name+(step.from!==step.source?" · relation parcourue en sens inverse":"");
    row.append(name,meta);list.append(row);
    for(const item of graph.querySelectorAll("[data-edge-key]"))if(item.dataset.edgeKey===JSON.stringify([step.source,step.target,step.relation]))item.dataset.pathEdge="true";
   }
   pathResult.append(summary,list);
  }
  target.addEventListener("change",showPath);
  const apps=document.createElement("div");
  for(const [id,n] of guidedGraph.nodes){
   if(n.type!=="application"||id===root.value)continue;
   const route=twinShortestPath(guidedGraph,root.value,id,3,-1);
   if(!route)continue;
   const shortcut=document.createElement("button");shortcut.type="button";
   shortcut.textContent="Voir le chemin vers "+n.name;
   shortcut.addEventListener("click",()=>{
    if(!pathPanel.isConnected||guidedGraph!==inventoryGraph||by("overview-content").hidden)return;
    if(route.length>Number(depth.value)){depth.value=String(route.length);render();}
    const choice=by("gx-twin-target");
    choice.value=id;choice.dispatchEvent(new Event("change"));choice.focus({preventScroll:true});
    by("gx-twin-path").scrollIntoView({block:"nearest"});
   });
   apps.append(shortcut);
  }
  if(apps.childElementCount){
   apps.id="gx-twin-apps";
   apps.prepend(document.createTextNode("Applications dépendantes à trois niveaux au plus "));
   pathPanel.insertBefore(apps,pathLabel);
  }
  const makeNode=(node)=>{
   const card=document.createElement("div");
   const active=node.id===root.value,exposed=impactRoot===root.value&&impactNodes.has(node.id);
   card.dataset.potentialImpact=exposed?"true":"false";card.dataset.twinNodeId=node.id;
   card.style.cssText="min-width:0;padding:10px;border-radius:8px;border:2px solid "+(active?"#2563eb":exposed?"#d97706":"#d7dee8")+";background:"+(active?"#eff6ff":exposed?"#fff7ed":"#f8fafc");
   const symbols={application:"▣",service:"◇",compute:"⚙",esxi_host:"⚙",nova_compute:"⚙",container_platform:"▦",container:"▤",network:"⇄",virtual_network:"⇄",load_balancer:"⇄",firewall:"⬡",vpn:"⇄",dns:"⌁",database:"▤",storage:"▧",san_path:"⇢",nas_share:"▧",object_storage:"▧",object_pool:"▧",cache:"◈",message_broker:"⇄",backup:"◫",identity:"◎",user_group:"◎",user:"●",endpoint:"▣",certificate:"◇",registry:"▤",infrastructure:"⬡",asset:"◇",enterprise:"◉",site:"⌂"};
   const icon=document.createElement("span");icon.dataset.twinIcon=node.type;icon.setAttribute("aria-hidden","true");
   icon.textContent=symbols[node.type]||"◇";
   icon.style.cssText="display:inline-grid;place-items:center;flex:0 0 26px;width:26px;height:26px;border-radius:7px;background:#e8eef5;color:#29445f;font-size:1rem;font-weight:700";
   const name=document.createElement("strong");name.textContent=node.name;
   name.style.cssText="min-width:0;overflow-wrap:anywhere";
   const titleRow=document.createElement("div");titleRow.style.cssText="display:flex;align-items:center;gap:8px;min-width:0";
   titleRow.append(icon,name);
   const meta=document.createElement("small");meta.textContent=node.type+" · "+node.id;
   meta.style.cssText="display:block;margin-top:5px;color:#526174;overflow-wrap:anywhere";
   card.append(titleRow,meta);
   if(!active){const b=document.createElement("button");b.type="button";b.className="gx-twin-path-button";b.textContent="Voir le chemin";b.setAttribute("aria-label","Voir le chemin vers "+node.name);b.addEventListener("click",()=>{target.value=node.id;showPath();pathPanel.scrollIntoView({block:"nearest"});});card.append(b);}

   if(active){const tag=document.createElement("small");tag.textContent="ACTIF EXPLORÉ";tag.style.cssText="display:inline-block;margin-top:6px;color:#1d4ed8;font-weight:700";card.append(tag);}
   if(exposed){const tag=document.createElement("small");tag.textContent="EXPOSITION POTENTIELLE";tag.style.cssText="display:inline-block;margin:6px 0 0;color:#9a3412;font-weight:700";card.append(tag);}
   return card;
  };
  for(const [path,items] of groups){
   const section=document.createElement("section");section.style.cssText="min-width:0;padding:10px;border:1px solid #d7dee8;border-radius:10px;background:#fff";
   const title=document.createElement("h5");title.textContent=path;title.style.cssText="margin:0 0 9px;font-size:.95rem";
   const list=document.createElement("div");list.setAttribute("role","list");list.style.cssText="display:grid;gap:9px";
   for(const edge of items){
    const item=document.createElement("div");item.setAttribute("role","listitem");item.dataset.edgeKey=JSON.stringify([edge.source.id,edge.target.id,edge.relation]);
    const level=Math.min(distance.get(edge.source.id)??0,distance.get(edge.target.id)??0)+1;
    item.setAttribute("aria-label","Niveau "+level+" · "+edge.source.name+" "+edge.relation+" "+edge.target.name);
    item.style.cssText="display:grid;grid-template-columns:minmax(0,1fr);gap:5px;padding:8px;border:1px solid #e2e8f0;border-radius:8px";
    const badge=document.createElement("small");badge.textContent="Niveau "+level;badge.style.cssText="color:#526174;font-weight:700";
    const connector=document.createElement("div");connector.style.cssText="display:flex;align-items:center;justify-content:center;gap:8px;min-width:0";
    const label=document.createElement("small");label.textContent=edge.relation;label.style.cssText="font-weight:700;text-align:center;overflow-wrap:anywhere;color:#334155";
    const arrow=document.createElementNS(svgNS,"svg");arrow.setAttribute("viewBox","0 0 92 20");arrow.setAttribute("width","92");arrow.setAttribute("height","20");arrow.setAttribute("aria-hidden","true");
    const line=document.createElementNS(svgNS,"path");line.setAttribute("d","M3 10 H84 M76 3 L84 10 L76 17");line.setAttribute("fill","none");line.setAttribute("stroke","#64748b");line.setAttribute("stroke-width","2");line.setAttribute("stroke-linecap","round");line.setAttribute("stroke-linejoin","round");arrow.append(line);
    connector.append(label,arrow);
    item.append(badge,makeNode(edge.source),connector,makeNode(edge.target));list.append(item);
   }
   section.append(title,list);graph.append(section);
  }
  const children=[heading,legend,pathPanel,layers,graph];
  if(impactRoot===root.value){
   const section=document.createElement("section");section.id="gx-relations-impact-summary";section.style.cssText="margin-top:12px;padding:12px;border:1px solid #f0c48a;border-radius:9px;background:#fffbeb";
   const title=document.createElement("h5");title.textContent="Exposition potentielle référencée";title.style.cssText="margin:0 0 6px";
   const summary=document.createElement("p");summary.textContent=impactEntries.length+" actifs référencés par le service d’impact. Ce résultat ne confirme ni panne observée ni causalité.";summary.style.cssText="margin:0 0 8px";
   const names=new Map([["assets","Actifs"],["applications","Applications"],["groups","Groupes"],["users","Utilisateurs"],["infrastructure","Infrastructure"],["sites","Sites"],["technical","Composants techniques"],["application_hosts","Hôtes applicatifs"],["downstream","Dépendances"],["network","Réseau"]]);
   const kindName=kind=>names.get(kind)||kind;
   const hidden=impactEntries.filter(entry=>!visibleIds.has(entry.id)).length;
   const metrics=document.createElement("div");metrics.className="gx-impact-metrics";
   for(const [label,value] of [["Références distinctes",impactEntries.length],["Dans le graphe",impactEntries.length-hidden],["Hors de la vue",hidden]]){
    const metric=document.createElement("div"),number=document.createElement("strong"),caption=document.createElement("span");
    number.textContent=String(value);caption.textContent=label;metric.append(number,caption);metrics.append(metric);
   }
   const groups=new Map();
   for(const entry of impactEntries)for(const kind of entry.kinds)groups.set(kind,(groups.get(kind)||0)+1);
   const bars=document.createElement("div");bars.className="gx-impact-bars";bars.setAttribute("aria-label","Répartition par catégorie, catégories non exclusives");
   const controls=document.createElement("div");controls.className="gx-impact-controls";
   const label=document.createElement("label");label.textContent="Filtrer les références";label.htmlFor="gx-impact-filter";
   const filter=document.createElement("select");filter.id="gx-impact-filter";filter.append(new Option("Toutes les catégories",""));
   const visibility=document.createElement("select");visibility.id="gx-impact-visibility";visibility.setAttribute("aria-label","Visibilité dans le graphe");
   for(const [text,value] of [["Toutes les références","all"],["Dans le graphe","visible"],["Hors de la vue","outside"]])visibility.append(new Option(text,value));
   const list=document.createElement("ul");list.className="gx-impact-list";
   const count=document.createElement("p");count.className="gx-impact-count";count.setAttribute("role","status");
   function filterList(){
    const items=impactEntries.filter(entry=>(!filter.value||entry.kinds.includes(filter.value))&&
     (visibility.value==="all"||(visibility.value==="visible")===visibleIds.has(entry.id)));
    list.replaceChildren();
    for(const entry of items){
     const item=document.createElement("li"),name=document.createElement("strong"),meta=document.createElement("small");
     name.textContent=entry.name;meta.textContent=entry.kinds.map(kindName).join(" · ")+" · "+entry.id+" · "+(visibleIds.has(entry.id)?"Dans le graphe":"Hors de la vue");
     item.append(name,meta);list.append(item);
    }
    count.textContent=items.length+" / "+impactEntries.length+" références affichées";
   }
   for(const [kind,n] of groups){
    filter.append(new Option(kindName(kind),kind));
    const button=document.createElement("button");button.type="button";button.className="gx-impact-bar";
    const caption=document.createElement("span"),number=document.createElement("strong"),track=document.createElement("span"),fill=document.createElement("span");
    caption.textContent=kindName(kind);number.textContent=String(n);track.className="gx-impact-track";fill.style.width=(100*n/impactEntries.length)+"%";track.append(fill);
    button.append(caption,number,track);button.addEventListener("click",()=>{filter.value=kind;filterList();filter.focus();});bars.append(button);
   }
   filter.addEventListener("change",filterList);visibility.addEventListener("change",filterList);
   controls.append(label,filter,visibility);filterList();
   const note=document.createElement("small");note.textContent="Les catégories peuvent se recouper. Le total décompte chaque référence une seule fois ; un filtre n’altère pas la topologie.";
   section.append(title,summary,metrics,bars,note,controls,count,list);children.splice(3,0,section);
  }
  view.replaceChildren(...children);
  status.textContent=impactRoot===root.value?impactEntries.length+" expositions potentielles référencées · pas de panne établie · DENY":state.textContent+" · "+layerNames.length+" couches · topologie LAB / DENY";
  if(!edges.length){const empty=document.createElement("p");empty.textContent="Aucune relation recensée pour cet actif dans l’inventaire chargé.";view.append(empty);}
 }
 show.addEventListener("click",render);
 root.addEventListener("change",()=>{show.disabled=!root.value;impactRoot=null;impactNodes.clear();impactEntries=[];view.replaceChildren();const source=by("inventory-root");if(source&&root.value){source.value=root.value;source.dispatchEvent(new Event("change"));}impactButton.disabled=!root.value||by("inventory-impact").disabled;status.textContent="Actif sélectionné · Afficher les relations pour actualiser la vue."});
 depth.addEventListener("change",()=>{if(root.value)render();});
 impactButton.addEventListener("click",()=>{
  if(impactButton.disabled||!root.value)return;
  status.textContent="Lecture de l’exposition potentielle validée…";
  by("inventory-impact").click();
 });
 window.addEventListener("gamma:twin-impact",event=>{
  const detail=event.detail||{},d=detail.d;
  if(detail.root!==root.value)return;
  const reject=message=>{
   impactRoot=null;impactNodes.clear();impactEntries=[];render();
   status.textContent=message+" · UNKNOWN / DENY";
  };
  if(detail.valid===false||!d||d.root!==root.value){
   reject("Impact indisponible ou non validé");return;
  }
  if(d.classification!=="SYNTHETIC_TOPOLOGICAL_IMPACT"||d.production_authorized!==false||d.operational_decision!=="DENY"||d.observed_outage_established!==false||!d.potential_exposure||typeof d.potential_exposure!=="object"||Array.isArray(d.potential_exposure)){
   reject("Impact non validé");return;
  }
  let entries;
  try{entries=normalizeTwinImpact(d.potential_exposure,inventoryGraph);}
  catch(_err){reject("Impact non validé");return;}
  impactRoot=root.value;impactEntries=entries;impactNodes=new Map(entries.map(entry=>[entry.id,entry]));
  render();
 });


 function waitForInventory(){
  return new Promise((resolve,reject)=>{
   const target=by("inventory-result"),select=by("inventory-root");
   if(!target||!select){reject(Error("Twin inventory controls unavailable"));return;}
   let settled=false;
   const finish=()=>{
    if(settled)return;
    if(target.textContent==="Loading")return;
    if(!select.options.length){settled=true;observer.disconnect();reject(Error("No validated Twin roots available"));return;}
    settled=true;observer.disconnect();resolve();
   };
   const observer=new MutationObserver(finish);
   observer.observe(target,{childList:true,subtree:true,characterData:true});
   observer.observe(select,{childList:true,subtree:true});
   window.setTimeout(()=>{if(!settled){settled=true;observer.disconnect();reject(Error("Twin inventory timeout"));}},12000);
   finish();
  });
 }
 load.addEventListener("click",async()=>{
  if(by("overview-content").hidden)return;
  guidedGraph=null;load.disabled=true;root.disabled=true;show.disabled=true;impactButton.disabled=true;impactRoot=null;impactNodes.clear();impactEntries=[];view.replaceChildren();
  status.textContent="Chargement et validation de l’inventaire Twin…";
  const epoch=inventoryEpoch,identity=by("overview-identity").textContent;
  const current=()=>epoch===inventoryEpoch&&!by("overview-content").hidden&&by("overview-identity").textContent===identity;
  try{
   const pending=loadInventory();guidedRequest=inventoryGeneration;
   await pending;
   if(!current())return;
   await waitForInventory();
   if(!current())return;
   guidedGraph=inventoryGraph;
   const source=by("inventory-root");
   root.replaceChildren(new Option("Choisir un actif Twin",""));
   for(const option of source.options)root.append(new Option(option.textContent,option.value));
   const impacted=[...by("overview-impact").querySelectorAll("li")].map(x=>x.textContent);
   const initial=impacted.find(x=>/ · profondeur 0$/.test(x))?.split(" · ")[0];
   root.value=[...root.options].some(x=>x.value===initial)?initial:(root.options[1]?.value||"");
   root.disabled=false;show.disabled=!root.value;impactButton.disabled=!root.value;
   status.textContent="Inventaire Twin validé · "+source.options.length+" racines disponibles · aucune panne déduite.";
   if(root.value)render();
  }catch(_error){
   if(!current())return;
   root.replaceChildren();view.replaceChildren();impactButton.disabled=true;impactRoot=null;impactNodes.clear();impactEntries=[];status.textContent="Topologie indisponible ou non validée · UNKNOWN / DENY";
  }finally{guidedRequest=null;load.disabled=false;}
 });
 new MutationObserver(()=>{
  if(guidedGraph&&guidedGraph!==inventoryGraph){guidedGraph=null;root.replaceChildren();root.disabled=true;show.disabled=true;impactButton.disabled=true;impactRoot=null;impactNodes.clear();impactEntries=[];view.replaceChildren();status.textContent="Inventaire modifié · rechargez la topologie · DENY";}
 }).observe(by("inventory-result"),{childList:true,subtree:true,characterData:true});
 const identity=by("overview-identity");
 if(identity)new MutationObserver(()=>{
  ++inventoryEpoch;guidedGraph=null;
  if(guidedRequest!==null&&guidedRequest===inventoryGeneration)++inventoryGeneration;
  root.replaceChildren();root.disabled=true;show.disabled=true;impactButton.disabled=true;impactRoot=null;impactNodes.clear();impactEntries=[];view.replaceChildren();
  by("inventory-root").value="";by("inventory-root").dispatchEvent(new Event("change"));by("inventory-impact").disabled=true;
  status.textContent="Dossier modifié · rechargez la topologie Twin pour ce Run.";
 }).observe(identity,{childList:true,subtree:true,characterData:true});
})();

// E17 requires genuinely distinct persisted references between the incident and comparison.
function independentRecoveryRefs(v){
 const old=new Set(v.original_evidence.map(e=>e.evidence_id));
 return v.comparison_evidence.every(e=>!old.has(e.evidence_id));
}

// Embed the existing E17 controls on explicit request; retain their original location
// for independent advanced use. No additional inference, verification or action request.
(()=>{
 const by=id=>document.getElementById(id);
 const workspace=by("operator-overview"),panel=by("e17-recovery"),open=by("overview-verify-open");
 const content=by("overview-content"),identity=by("overview-identity"),journey=by("overview-journey-read").closest("section");
 const home=document.createComment("E17 verification home");panel.before(home);
 let embedded=false,activeIdentity=identity.textContent;
 const close=document.createElement("button");close.type="button";close.id="gx-verify-return";
 close.textContent="← Revenir au suivi";close.hidden=true;
 panel.prepend(close);
 const title=panel.querySelector("h2");title.textContent="Vérification indépendante du rétablissement";
 panel.querySelector("p").textContent="Comparez deux Runs distincts et leurs preuves enregistrées. La comparaison LAB ne constitue pas une autorisation d’action.";
 for(const [id,text] of [["e17-original","Run incident"],["e17-comparison","Run de comparaison"],["e17-catalog-choice","Run indépendant"]]){
  const label=panel.querySelector('label[for="'+id+'"]');if(label)label.textContent=text;
 }
 by("e17-use-current").textContent="Utiliser le Run actif";
 by("e17-catalog-read").textContent="Rechercher les Runs de comparaison";
 by("dns-verify-read").textContent="Vérifier le composant DNS";
 function restore(){
  if(!embedded)return;
  home.after(panel);embedded=false;close.hidden=true;panel.classList.remove("gx-verify-embedded");
 }
 close.addEventListener("click",()=>{restore();open.focus();open.scrollIntoView({block:"center"});});
 open.addEventListener("click",()=>{
  if(content.hidden||workspace.dataset.stage!=="3"||!selectedDynamicRun||!overviewIncident)return;
  // The original handler has already pinned the incident Run and reset the comparison.
  if(by("e17-original").value!==selectedDynamicRun)return;
  journey.append(panel);embedded=true;close.hidden=false;panel.classList.add("gx-verify-embedded");
  panel.focus({preventScroll:true});panel.scrollIntoView({block:"start",behavior:"instant"});
 });
 const sync=()=>{
  const changed=activeIdentity!==identity.textContent||content.hidden;
  if(changed){
   if(activeIdentity||embedded){
    const previous=activeIdentity.split(" · ")[0];
    if(embedded||by("e17-original").value===previous){
     by("e17-original").value="";by("e17-comparison").value="";
     clearE17Catalogue();resetE17("UNKNOWN / DENY — dossier modifié");
    }
   }
   activeIdentity=identity.textContent;
   restore();
  }
  if(workspace.dataset.stage!=="3")restore();
 };
 new MutationObserver(sync).observe(identity,{childList:true,subtree:true,characterData:true});
 new MutationObserver(sync).observe(content,{attributes:true,attributeFilter:["hidden"]});
 new MutationObserver(sync).observe(workspace,{attributes:true,attributeFilter:["data-stage"]});
})();

// Enforce the persisted advisory protocol in addition to its existing receipt checks.
// No candidate, model or confidence is invented by the browser.
function checkAdvisoryConsistency(a){
 const roles=["ANALYST","CRITIC"];
 for(const [i,role] of roles.entries()){
  const call=a.invocations[i],out=a[role.toLowerCase()],decisions=a.reference_reviews[role];
  if(!call||call.status!=="VALIDATED"){
   if(out!==null||decisions!==undefined)throw Error("unbound advisory");
   continue;
  }
  if(!out||!decisions)throw Error("missing validated advisory");
  const verdicts=role==="ANALYST"?["SELECT_CANDIDATE","ABSTAIN"]:["AGREE_CANDIDATE","CHALLENGE_CANDIDATE","ABSTAIN"];
  if(!verdicts.includes(out.verdict))throw Error("role verdict");
  if(out.verdict==="ABSTAIN"){
   if(out.candidate_id!==null||out.evidence_ids.length||out.reference_ids.length||Object.keys(decisions).length)throw Error("invalid abstention");
  }else if(!out.candidate_id||!out.evidence_ids.length)throw Error("missing candidate or evidence");
 }
 const aOut=a.analyst,cOut=a.critic;
 if(a.invocations.length===2&&aOut?.verdict!=="SELECT_CANDIDATE")throw Error("unsolicited critic");
 const paired=aOut?.verdict==="SELECT_CANDIDATE"&&cOut&&cOut.verdict!=="ABSTAIN";
 if(paired){
  if(aOut.candidate_id!==cOut.candidate_id||JSON.stringify([...aOut.evidence_ids].sort())!==JSON.stringify([...cOut.evidence_ids].sort()))throw Error("candidate evidence mismatch");
  if(a.state==="UNKNOWN"||(a.state==="CANDIDATE_ONLY"&&cOut.verdict!=="AGREE_CANDIDATE"))throw Error("inconsistent decision");
 }else if(a.state!=="UNKNOWN")throw Error("incomplete decision");
}
function renderOverviewAIcards(d,root){
 const a=d.assessment;
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
 const states={UNKNOWN:"Conclusion indisponible",CANDIDATE_ONLY:"Hypothèse à approfondir",DISPUTED:"Hypothèse contestée"};
 const verdicts={SELECT_CANDIDATE:"Hypothèse proposée",AGREE_CANDIDATE:"Compatible avec les preuves",CHALLENGE_CANDIDATE:"Hypothèse contestée",ABSTAIN:"Abstention"};
 const intro=el("section","gx-ai-verdict");intro.dataset.state=a.state;
 intro.append(el("small","","REVUE CONSULTATIVE · LAB"),el("h4","",states[a.state]),el("p","","Cause racine non établie · Policy DENY · Rétablissement non vérifié"));
 const pair=el("div","gx-ai-pair");
 for(const [role,title] of [["ANALYST","Analyste"],["CRITIC","Critic"]]){
  const panel=el("article","gx-ai-role"),call=a.invocations.find(c=>c.role===role),out=a[role.toLowerCase()];
  panel.dataset.role=role;
  panel.append(el("h4","",title),el("p","gx-ai-role-verdict",out?verdicts[out.verdict]:call?"Aucun avis validé":"Aucune invocation"));
  if(call){
   panel.append(el("p","gx-ai-model",call.model+" · "+call.status),el("p","gx-ai-metrics",call.latency_ms+" ms · "+(call.total_tokens===null?"Tokens indisponibles":call.total_tokens+" tokens")));
  }
  if(out){
   panel.append(el("p","gx-ai-candidate",out.candidate_id?"Hypothèse : "+out.candidate_id:"Aucune hypothèse retenue"));
   const details=el("details","gx-ai-citations");
   details.append(el("summary","",out.evidence_ids.length+" preuves citées · "+out.reference_ids.length+" références RAG pertinentes"));
   const evidence=el("ul","gx-ai-evidence");
   for(const id of out.evidence_ids)evidence.append(el("li","",id));
   details.append(el("h5","","Preuves du périmètre revu"),evidence);
   const refs=el("ul","gx-ai-references"),decisions=a.reference_reviews[role];
   for(const [id,value] of Object.entries(decisions)){
    const label={APPLICABLE_CHECK:"Contrôle pertinent",NOT_APPLICABLE:"Non applicable",UNCERTAIN:"Incertain"}[value];
    refs.append(el("li","",label+" · "+id));
   }
   details.append(el("h5","","Références historiques (pas des preuves de l’incident)"),refs);
   panel.append(details);
  }
  pair.append(panel);
 }
 const comparison=el("section","gx-ai-comparison");
 const shared=a.analyst&&a.critic?a.analyst.evidence_ids.filter(id=>a.critic.evidence_ids.includes(id)):null;
 comparison.append(el("strong","","Confrontation des avis"),el("p","",shared===null?"Deux avis validés requis pour confronter les citations.":shared.length+(shared.length===1?" preuve citée en commun · ":" preuves citées en commun · ")+(a.analyst.candidate_id&&a.analyst.candidate_id===a.critic.candidate_id?"Même hypothèse examinée.":"Hypothèse commune non établie.")),
  el("p","","Un accord ne démontre ni causalité ni indépendance des modèles. Les références RAG proposent des contrôles, pas une remédiation autorisée."));
 const links=el("div","gx-ai-links");
 for(const [label,target] of [["Lire la chronologie","overview-timeline-open"],["Comparer les mesures","overview-verify-open"],["Consulter le suivi","overview-autonomy-read"]]){
  const b=el("button","",label);b.type="button";b.onclick=()=>{
   if(selectedDynamicRun&&d.run_ids.includes(selectedDynamicRun)&&!$("overview-content").hidden){
    if((target==="overview-verify-open"||target==="overview-autonomy-read")&&$("operator-overview").dataset.stage==="1")document.querySelector('.gamma-journey [data-ux="3"]').click();
    $(target).click();
    if(target==="overview-autonomy-read")$("overview-autonomy-state").scrollIntoView({block:"center"});
   }
  };links.append(b);
 }
 // Link only a verified review that actually cites this recorded observation.
 const replay=$("gx-novashop-replay");
 if(replay&&replay.dataset.run===selectedDynamicRun&&d.run_ids.includes(selectedDynamicRun)){
  const cited=[a.analyst,a.critic].filter(role=>role?.evidence_ids.includes(replay.dataset.evidence));
  if(cited.length){
   const jump=el("button","","Revoir la preuve NovaShop citée · "+replay.dataset.evidence);
   jump.type="button";
   jump.onclick=()=>{
    if(!replay.isConnected||replay.dataset.run!==selectedDynamicRun||$("overview-content").hidden)return;
    const step=replay.querySelector('[data-recovery-phase="1"]');
    step.click();step.focus();replay.scrollIntoView({block:"center"});
   };
   links.append(jump);
  }
 }
 runFacts.set(intro,d);
 comparison.append(links);root.replaceChildren(intro,pair,comparison);root.hidden=false;
}

// Keep comparison choices bound to the validated catalogue and distinct from the active Run.
function validGuidedAISelection(active,chosen,items){
 return assessmentRunId(active)&&chosen.length>=1&&chosen.length<=4&&new Set(chosen).size===chosen.length&&
  chosen.every(id=>id!==active&&assessmentRunId(id)&&items.has(id)&&items.get(id).run_id===id);
}
// Read the existing bounded catalogue without resetting the active dossier.
(()=>{
 const by=id=>document.getElementById(id);
 const root=by("overview-ai-cards"),content=by("overview-content"),identity=by("overview-identity"),runtime=by("ai-runtime-review");
 const el=(tag,id,text)=>{const n=document.createElement(tag);if(id)n.id=id;if(text!==undefined)n.textContent=text;return n;};
 const scope=el("section","gx-ai-launch"),title=el("h4","","Comparer des incidents");
 const description=el("p","","Le dossier actif est inclus. Ajoutez jusqu’à quatre incidents enregistrés pour confronter les hypothèses.");
 const refresh=el("button","gx-ai-catalog","Rechercher les incidents récents");refresh.type="button";
 const catalogueStatus=el("p","gx-ai-catalog-status","Catalogue non chargé.");catalogueStatus.setAttribute("role","status");
 const label=el("label","","Ajouter un incident à comparer");label.htmlFor="gx-ai-choice";
 const choice=el("select","gx-ai-choice"),chosenList=el("ul","gx-ai-selected");chosenList.setAttribute("aria-label","Incidents de comparaison");
 const count=el("p","gx-ai-count");count.setAttribute("aria-live","polite");
 const button=el("button","gx-ai-review","Lancer la revue Analyste / Critic");button.type="button";
 const info=el("p","gx-ai-status");info.setAttribute("role","status");
 scope.append(title,description,refresh,catalogueStatus,label,choice,chosenList,count,button,info);root.before(scope);
 let active=identity.textContent,activeRun=selectedDynamicRun,activeGeneration=dynamicGeneration,epoch=0,loading=false,requested=false;
 let items=new Map(),chosen=[];
 const states={CREATED:"Créé",RUNNING:"En cours",WAITING:"En attente",BLOCKED:"Bloqué",RESOLVED:"Résolu",FAILED:"Échec",CANCELLED:"Annulé"};
 const name=item=>item.severity+" · "+states[item.status]+" · "+item.created_at;
 function paint(){
  choice.replaceChildren(new Option("Sélectionnez un incident",""));
  for(const item of items.values()){
   if(chosen.includes(item.run_id))continue;
   choice.append(new Option(name(item)+" · "+item.run_id,item.run_id));
  }
  chosenList.replaceChildren();
  for(const id of chosen){
   const item=items.get(id),li=el("li"),body=el("div"),main=el("strong","",name(item)),detail=el("small","",item.incident_id+" · "+id);
   body.append(main,detail);
   const remove=el("button","","Retirer");remove.type="button";remove.setAttribute("aria-label","Retirer "+id);
   remove.disabled=aiBusy;remove.addEventListener("click",()=>{
    if(!current()||aiBusy)return;
    chosen=chosen.filter(x=>x!==id);selectionChanged();
   });li.append(body,remove);chosenList.append(li);
  }
  count.textContent=chosen.length+" / 4 incidents de comparaison";
 }
 function current(){return !content.hidden&&active===identity.textContent&&activeRun===selectedDynamicRun&&activeGeneration===dynamicGeneration&&assessmentRunId(activeRun);}
 function selectionChanged(){
  requested=false;resetAI("UNKNOWN / DENY — périmètre de revue modifié");
  paint();sync();
 }
 function reset(){
  ++epoch;loading=false;requested=false;items=new Map();chosen=[];
  active=identity.textContent;activeRun=selectedDynamicRun;activeGeneration=dynamicGeneration;
  catalogueStatus.textContent="Catalogue non chargé.";paint();
 }
 function sync(){
  if(active!==identity.textContent||activeRun!==selectedDynamicRun||activeGeneration!==dynamicGeneration||content.hidden&&(loading||chosen.length||items.size||requested))reset();
  refresh.disabled=!current()||loading||aiBusy;
  choice.disabled=!current()||loading||aiBusy||chosen.length>=4||choice.options.length<=1;
  for(const b of chosenList.querySelectorAll("button"))b.disabled=aiBusy||!current();
  button.disabled=!current()||loading||runtime.disabled||!validGuidedAISelection(activeRun,chosen,items);
  info.textContent=requested?by("ai-runtime-state").textContent:runtime.disabled?"Revue IA indisponible ou en cours · DENY":"Sélectionnez les incidents, puis lancez explicitement la revue LAB.";
 }
 refresh.addEventListener("click",async()=>{
  sync();if(refresh.disabled)return;
  const token=++epoch,run=activeRun;loading=true;items=new Map();chosen=[];selectionChanged();
  catalogueStatus.textContent="Lecture des incidents enregistrés…";sync();
  try{
   if(location.protocol!=="http:"||location.hostname!=="127.0.0.1")throw Error("loopback required");
   const response=await fetch("/api/v1/incident-catalog",{cache:"no-store",signal:AbortSignal.timeout(12000)});
   if(!response.ok)throw Error("catalogue unavailable");
   const d=await response.json(),verified=validatedOverviewCatalogue(d);
   if(token!==epoch||!current()||activeRun!==run)return;
   items=new Map(comparisonCandidates(verified,run).sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at)||a.run_id.localeCompare(b.run_id)).map(item=>[item.run_id,item]));
   catalogueStatus.textContent=items.size+" incidents distincts · "+(d.truncated?"Fenêtre récente tronquée. ":"Fenêtre récente de 50 maximum. ")+"La compatibilité est vérifiée lors de la revue.";
  }catch(_err){if(token===epoch&&current())catalogueStatus.textContent="Catalogue indisponible ou non vérifié · DENY";}
  finally{if(token===epoch){loading=false;paint();sync();}}
 });
 choice.addEventListener("change",()=>{
  sync();const id=choice.value;
  if(choice.disabled||!validGuidedAISelection(activeRun,[...chosen,id],items)){choice.value="";return;}
  chosen.push(id);selectionChanged();
 });
 button.addEventListener("click",()=>{
  sync();if(button.disabled||!validGuidedAISelection(activeRun,chosen,items))return;
  by("assessment-runs").value=[activeRun,...chosen].join("\n");
  by("assessment-runs").dispatchEvent(new Event("input"));
  requested=true;runtime.click();sync();
 });
 for(const target of [identity,by("ai-runtime-state")])new MutationObserver(sync).observe(target,{childList:true,subtree:true,characterData:true});
 new MutationObserver(sync).observe(runtime,{attributes:true,attributeFilter:["disabled"]});
 new MutationObserver(sync).observe(content,{attributes:true,attributeFilter:["hidden"]});
 paint();sync();
})();

// The local CMDB export is an index only. Replay comes from the verified Core/Twin read.
const renderRecordedWindow=(()=>{
 const box=document.createElement("details");
 box.id="gx-cmdb-history";
 box.style.cssText="margin:1rem 0;padding:1rem;background:white;border:1px solid #bccddd;border-radius:10px";
 box.innerHTML=`<summary>Scénarios joués · Infrastructure et applications</summary>
  <p>Importez le fichier readback.json du kit OCI. La consultation interroge le dossier existant en lecture seule. Aucune injection de panne.</p>
  <label>Campagne CMDB <input type="file" accept=".json"></label>
  <button type="button">Effacer la campagne</button>
  <p role="status"></p><select aria-label="Scénario CMDB" hidden></select>
  <button type="button" disabled>Ouvrir le dossier enregistré</button>`;
 $("gx-queue").before(box);
 const input=box.querySelector("input"),select=box.querySelector("select"),note=box.querySelector("p[role]");
 const [clear,open]=box.querySelectorAll("button");
 const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
 const matches=(value,re)=>typeof value==="string"&&re.test(value);
 let rows=new Map(),generation=0;
 function reset(){
  studioSource("Archives CMDB",[]);
  generation++;rows.clear();select.replaceChildren();select.hidden=open.disabled=true;
  note.textContent="";$("gx-cmdb-match")?.remove();
 }
 clear.onclick=()=>{input.value="";reset();};
 $("clear").addEventListener("click",()=>clear.click());
 function validate(data){
  const dc=data.classification==="V3_DATACENTER_CMDB_PERSISTENCE";
  const n=dc?27:16;
  if((!dc&&data.classification!=="V3_EXPANDED_CMDB_PERSISTENCE")||data.result!=="PASS"||
     data.production_authorized!==false||data.operational_decision!=="DENY"||data.worker_executions!==0||
     data.real_ai!=="NOT_RUN"||data.independent_verify!=="NOT_RUN"||
     !matches(data.source_sha,/^[a-f0-9]{40}$/)||!hash(data.catalog_sha256)||
     data.distinct_runs!==n||data.distinct_evidence!==4*n||data.idempotent_replays!==n||
     (dc&&data.gamma_context_readbacks!==n)||!Array.isArray(data.scenarios)||data.scenarios.length!==n)throw Error();
  const ids=new Set(),proofs=new Set(),result=new Map();
  for(const row of data.scenarios){
   if(row.classification!=="MODEL_GENERATED_PERSISTED"||row.qualification!=="PASS_MODELED_PERSISTENCE"||
      row.actual_recovery!=="N/M"||row.action_executed!==false||row.production_authorized!==false||
      !matches(row.scenario_id,/^[A-Z0-9_]{1,100}$/)||!matches(row.asset_id,/^NODE-CI-ENT-[A-Z0-9-]{1,100}$/)||
      !matches(row.run_id,/^RUN-[A-F0-9]{16}$/)||!matches(row.incident_id,/^INC-CI-INGEST-[a-f0-9]{32}$/)||
      !matches(row.unit,/^[a-zA-Z0-9_]{1,50}$/)||!hash(row.projection_sha256)||!hash(row.batch_sha256)||
      ((dc||row.binding_sha256!==undefined)&&!hash(row.binding_sha256))||
      ![row.modeled_baseline,row.modeled_incident].every(v=>Number.isFinite(v)&&v>=0)||
      row.signals!==4||!Array.isArray(row.evidence)||row.evidence.length!==4||
      result.has(row.run_id)||ids.has(row.incident_id)||ids.has(row.scenario_id))throw Error();
   for(const e of row.evidence){
    if(!matches(e.evidence_id,/^EVD-[A-F0-9]{16}$/)||!hash(e.payload_hash)||proofs.has(e.evidence_id))throw Error();
    proofs.add(e.evidence_id);
   }
   ids.add(row.incident_id);ids.add(row.scenario_id);result.set(row.run_id,row);
  }
  return result;
 }
 input.onchange=async()=>{
  reset();
  const ticket=generation,file=input.files[0];
  if(!file)return;
  try{
   if(file.size>524288)throw Error();
   const data=JSON.parse(await file.text());
   if(ticket!==generation)return;
   rows=validate(data);
   for(const r of rows.values())select.add(new Option(r.scenario_id+" · "+r.asset_id,r.run_id));
   select.hidden=open.disabled=false;
   studioSource("Archives CMDB",[...rows.values()].map(row=>({
    label:row.scenario_id+" · "+row.run_id,run:row.run_id,
    open:()=>{if(rows.get(row.run_id)!==row)return;select.value=row.run_id;return open.onclick();}
   })));
   note.textContent=rows.size+" scénarios modélisés · "+data.distinct_evidence+" références · archive locale non authentifiée · "+data.source_sha;
  }catch{if(ticket===generation){reset();note.textContent="Campagne incompatible ou incomplète · DENY";}}
 };
 open.onclick=async()=>{
  const row=rows.get(select.value);
  if(!row)return;
  const ticket=generation;
  invalidateCatalogueContext();selectDynamicRun(row.run_id,row.incident_id);resetDynamicApproval();
  $("enterprise-run-id").value=row.run_id;
  $("overview-status").textContent="Vérification du dossier CMDB…";
  const pending=loadContext(false,row.run_id,row.evidence);
  const scope=contextGeneration;
  await pending;
  if(ticket!==generation||scope!==contextGeneration||selectedDynamicRun!==row.run_id)return;
  if(!$("overview-content").hidden){
   $("overview-identity").scrollIntoView({block:"center"});
   if(runFacts.get($("gx-cmdb-match"))===true)return row.run_id;
  }
 };
 return function render(binding,context){
  const target=$("overview-modeled-values"),saved=rows.get(binding.run_id);
  if(saved){
   const match=document.createElement("p");
   match.id="gx-cmdb-match";
   const phases=binding.phases;
   const ok=saved.incident_id===binding.incident_id&&saved.scenario_id===binding.scenario_id&&
    saved.asset_id===binding.root&&saved.unit===binding.unit&&sameEvidenceSet(saved.evidence,context.evidence)&&
    (saved.binding_sha256===undefined||saved.binding_sha256===binding.binding_sha256)&&
    phases.find(p=>p.phase==="baseline").value===saved.modeled_baseline&&
    phases.find(p=>p.phase==="incident").value===saved.modeled_incident;
   match.textContent=ok?"Archive et dossier concordants · 4 preuves vérifiées":"Archive discordante · seules les données Core et Twin sont affichées · DENY";
   runFacts.set(match,ok);target.append(match);
  }
  const group=document.createElement("div"),detail=document.createElement("p");
  group.id="gx-cmdb-phases";group.setAttribute("role","group");group.setAttribute("aria-label","Relecture des preuves CMDB");
  detail.id="gx-cmdb-proof";detail.setAttribute("aria-live","polite");detail.style.overflowWrap="anywhere";
  for(const [phase,label] of [["baseline","Référence"],["incident","Incident"],["log","Journal"],["event","Événement"]]){
   const item=binding.phases.find(p=>p.phase===phase);
   const button=document.createElement("button");button.type="button";button.textContent=label;
   button.dataset.phase=phase;
   button.onclick=()=>{
    if(!group.isConnected||selectedDynamicRun!==binding.run_id||overviewIncident!==binding.incident_id)return;
    for(const node of group.children)node.setAttribute("aria-pressed",String(node===button));
    const metric=item.value===null?"":binding.metric+" "+item.value+" "+binding.unit+" · ";
    detail.textContent=label+" · "+item.occurred_at+" · "+binding.root+" · "+metric+item.evidence_id+" · "+item.payload_hash+" · Rétablissement non mesuré";
   };
   group.append(button);
  }
  runFacts.set(group,{context,binding});target.append(group,detail);
  group.children[1].click();
 };
})();

// A missing observation never counts as a correct diagnosis.
function diagnosticStatus(values){
 if(values.includes("MISMATCH"))return "MISMATCH";
 if(values.length&&values.every(x=>x==="MATCH"))return "MATCH";
 return values.some(x=>x==="MATCH"||x==="INCOMPLETE")?"INCOMPLETE":"NOT_EVALUATED";
}
function cmdbDiagnostic(rows){
 const trials=[];
 for(const condition of ["FULL","MASKED"]){
  const row=rows.find(r=>r.condition===condition);
  const expected=condition==="FULL"?"ALIGNED":"EXPECTED_ABSTENTION";
  for(const role of ["ANALYST","CRITIC"]){
   const outcome=row?.outcomes[role]||"NOT_RUN";
   const status=outcome==="NOT_RUN"?"NOT_EVALUATED":outcome===expected?"MATCH":"MISMATCH";
   trials.push({condition,role,expected,outcome,status});
  }
 }
 const scored=trials.filter(t=>t.status!=="NOT_EVALUATED");
 return {status:diagnosticStatus(trials.map(t=>t.status)),correct:scored.filter(t=>t.status==="MATCH").length,
  assessed:scored.length,total:trials.length,trials};
}
const diagnosticLabels={MATCH:"Concordant",MISMATCH:"Écart",NOT_EVALUATED:"Non évalué",INCOMPLETE:"Incomplet"};

// The Chromium contract checks these expectations against novashop_lab.topology_impact.
function novaExpectedPath(id){
 const provider={
  NOVASHOP_API_LOSS:"API",NOVASHOP_LATENCY:"API",NOVASHOP_HTTP_5XX:"API",NOVASHOP_HIGH_LOAD:"API",
  NOVASHOP_GATEWAY_DOWN:"NGINX",NOVASHOP_POSTGRES_DOWN:"POSTGRES",NOVASHOP_REDIS_DOWN:"REDIS",
  NOVASHOP_S3_DOWN:"S3",NOVASHOP_S3_LATENCY:"S3",NOVASHOP_S3_MEDIA_MISSING:"S3"
 }[id];
 const media=["IMAGES","TEXTS","VIDEOS"],business=["CATALOG","ORDERS"];
 const targets={API:[...business,...media],NGINX:[...business,...media],S3:media,POSTGRES:business,REDIS:["CATALOG"]}[provider];
 if(!targets)return null;
 const prefix="NODE-CI-NOVASHOP-";
 return {root:prefix+provider,targets:targets.map(n=>prefix+n),relation:provider==="REDIS"?"accelerates":"supports"};
}
function novaPathStatus(expected,roots,links){
 if(!expected)return "NOT_EVALUATED";
 if(roots.length!==1||roots[0]!==expected.root||links.length!==expected.targets.length||
    new Set(links.map(link=>link.node_id)).size!==links.length||
    links.some(link=>!expected.targets.includes(link.node_id)||
      (link.relation_type!==undefined&&link.relation_type!==expected.relation)))return "MISMATCH";
 return links.every(link=>link.relation_type===expected.relation)?"MATCH":"INCOMPLETE";
}

// The persisted measured NovaShop event is displayed within the selected Run,
// never as proof that all dependent applications failed or as action authority.
(()=>{
  const names={NOVASHOP_S3_DOWN:"Stockage objet indisponible",NOVASHOP_REDIS_DOWN:"Cache Redis indisponible",
   NOVASHOP_POSTGRES_DOWN:"Base PostgreSQL indisponible",NOVASHOP_API_LOSS:"Réplicas API insuffisants",
   NOVASHOP_LATENCY:"Latence API élevée",NOVASHOP_HTTP_5XX:"Erreurs API",NOVASHOP_HIGH_LOAD:"Charge API élevée",
   NOVASHOP_S3_LATENCY:"Latence S3 élevée",NOVASHOP_S3_MEDIA_MISSING:"Objet S3 absent",NOVASHOP_GATEWAY_DOWN:"Passerelle indisponible"};
 const attachReport=new WeakMap();
 const profiles=new Map([
  ...["S3_DOWN","REDIS_DOWN","POSTGRES_DOWN","GATEWAY_DOWN"].map(id=>["NOVASHOP_"+id,["boolean","lt",1]]),
  ["NOVASHOP_API_LOSS",["replicas","lt",2]],["NOVASHOP_S3_LATENCY",["seconds","gt",0.5]],
  ["NOVASHOP_HIGH_LOAD",["requests/s","gt",40]]
 ]);
 const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
 function smokeExpected(id){
  return id==="NOVASHOP_GATEWAY_DOWN"?[502,503,504,"TIMEOUT","CONNECTION"]:id==="NOVASHOP_POSTGRES_DOWN"?[503]:[200];
 }
 function validSmoke(row){
  // Reports produced before the business probes were exported remain readable.
  if(!Object.hasOwn(row,"incident_smoke"))return true;
  const smoke=row.incident_smoke;
  const allowed=smokeExpected(row.scenario_id);
  return smoke!==null&&typeof smoke==="object"&&Object.keys(smoke).length===2&&
   ["catalog","order_replay"].every(key=>allowed.includes(smoke[key]));
 }
 function smokeSummary(row){
  if(!row.incident_smoke)return "Smoke pendant l’incident · non enregistré";
  const label=value=>value==="TIMEOUT"?"délai dépassé":value==="CONNECTION"?"connexion impossible":"HTTP "+value;
  return "Smoke pendant l’incident · Catalogue "+label(row.incident_smoke.catalog)+
   " · Relecture de commande "+label(row.incident_smoke.order_replay);
 }
 function validateArchive(data){
  const rows=data.runs;
  if(data.schema!=="novashop.recovery.v1"||data.production_authorized!==false||
     data.operational_decision!=="DENY"||data.worker_executions!==0||
     typeof data.source_sha!=="string"||!/^[a-f0-9]{40}$/.test(data.source_sha)||
     typeof data.active!=="string"||!/^sha256:[a-f0-9]{64}$/.test(data.active)||
     !Array.isArray(rows)||rows.length!==profiles.size||
     ["scenario_id","run_id","evidence_id"].some(k=>new Set(rows.map(r=>r[k])).size!==rows.length))throw Error();
  for(const r of rows){
   const profile=profiles.get(r.scenario_id);
   if(!profile||typeof r.run_id!=="string"||!/^RUN-[A-F0-9]{16}$/.test(r.run_id)||
      typeof r.evidence_id!=="string"||!/^EVD-[A-F0-9]{16}$/.test(r.evidence_id)||
      !validSmoke(r)||!hash(r.archive_sha256)||!hash(r.payload_hash)||r.order_after_http!==200||
      !["unit","comparison","threshold"].every((key,i)=>r[key]===profile[i])||
      !Array.isArray(r.phases)||r.phases.length!==3||
      !r.phases.every(({value:v,observed_at:t,oldest_sample_at:s},i)=>
       Number.isFinite(v)&&v>=0&&(r.unit!=="boolean"||[0,1].includes(v))&&
       (r.unit!=="replicas"||(Number.isInteger(v)&&v<=8))&&Number.isInteger(t)&&t>0&&t<=8640000000000&&
       Number.isFinite(s)&&s>0&&t>=s&&t-s<=20&&(!i||t>r.phases[i-1].observed_at)&&
       (r.comparison==="lt"?v<r.threshold:v>r.threshold)===(i===1)))throw Error();
  }
  return data;
 }
 async function readArchive(file){
  if(file.size>65536)throw Error();
  return validateArchive(JSON.parse(await file.text()));
 }
 const library=document.createElement("details");
 library.id="gx-played";
 library.style.cssText="margin:1rem 0;padding:1rem;border:1px solid #bccddd;border-radius:10px;background:white;overflow-wrap:anywhere";
 library.innerHTML=`<summary>Scénarios joués · NovaShop</summary>
  <p>Choisissez un ou deux rapports novashop-recovery.json. Comparaison locale en lecture seule. Seule l’ouverture d’un dossier interroge Core.</p>
  <label>Rapports enregistrés <input type="file" accept=".json" multiple></label>
  <button type="button">Effacer les rapports</button>
  <p role="status"></p><select aria-label="Scénario enregistré" hidden></select><div></div>`;
 $("gx-queue").before(library);
 const files=library.querySelector("input"),note=library.querySelector("p[role]"),
       choice=library.querySelector("select"),results=library.querySelector("div");
 let reports=[],version=0;
 function clearLibrary(){
  studioSource("Archives NovaShop",[]);
  version++;reports=[];results.replaceChildren();choice.replaceChildren();choice.hidden=true;note.textContent="";
 }
 library.querySelector("button").onclick=()=>discardIndex();
 $("clear").addEventListener("click",()=>library.querySelector("button").click());
 function display(){
  const ticket=++version,actions=[];
  results.replaceChildren();
  for(const [index,data] of reports.entries()){
   const row=data.runs.find(r=>r.scenario_id===choice.value);
   const card=document.createElement("article");
   card.style.cssText="padding:12px;border-left:3px solid #2464da;background:#f4f8fc;min-width:0";
   const add=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;card.append(el);return el;};
   add("strong","Rapport "+(index+1)+" · "+row.run_id);
   add("p",new Date(row.phases[1].observed_at*1000).toISOString()+" · "+row.evidence_id);
   for(const [i,p] of row.phases.entries()){
    const value=row.unit==="boolean"?(p.value?"Disponible":"Indisponible"):p.value.toLocaleString("fr-FR",{maximumSignificantDigits:6})+" "+row.unit;
    add("div",["Avant","Incident","Après"][i]+" · "+value);
   }
   add("p",smokeSummary(row));
   add("p","Commande après rétablissement · HTTP "+row.order_after_http);
   const meta=add("details","");
   for(const [tag,text] of [["summary","Révision et empreintes"],["p","Git "+data.source_sha],["p","OCI "+data.active],["p","Archive "+row.archive_sha256],["p","Preuve "+row.payload_hash]]){
    const el=document.createElement(tag);el.textContent=text;meta.append(el);
   }
   const open=add("button","Vérifier dans Core"),state=add("p","");
   open.type="button";state.setAttribute("role","status");
   open.onclick=async()=>{
    if(ticket!==version)return;
    open.disabled=true;state.textContent="Lecture du dossier…";
    invalidateCatalogueContext();selectDynamicRun(row.run_id);
    const pending=loadContext(false,row.run_id,[{evidence_id:row.evidence_id,payload_hash:row.payload_hash}]);
    const generation=contextGeneration;
    try{
     await pending;
     if(ticket!==version||generation!==contextGeneration||selectedDynamicRun!==row.run_id||
        $("overview-content").hidden||!attachReport.get($("gx-novashop-recovery-file"))?.(data))throw Error();
     state.textContent="Observation de l’incident concordante. Les autres étapes proviennent du rapport local.";
     $("gx-novashop-measurement").scrollIntoView({block:"center"});
     return row.run_id;
    }catch{state.textContent="Sélection modifiée ou dossier non vérifié · DENY";}
    finally{open.disabled=false;}
   };
   actions.push(open.onclick);results.append(card);
  }
  return actions;
 }
 results.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:12px;margin-top:12px";
 choice.onchange=display;
 // Keep only the selected directory handle. Revalidate every report on each scan.
 const folders=document.createElement("section");
 folders.innerHTML=`<h3>Historique local</h3>
  <p>Choisissez le répertoire des campagnes. GAMMA mémorise son accès dans ce navigateur et lit uniquement novashop-recovery.json à la racine et dans les sous-dossiers directs.</p>
  <button type="button">Indexer un dossier</button>
  <button type="button" disabled>Actualiser l’historique local</button>
  <button type="button" disabled>Oublier le dossier</button>
  <p role="status"></p><ol></ol>`;
 library.append(folders);
 const [pick,refresh,forget]=folders.querySelectorAll("button");
 const summary=folders.querySelector("p[role]"),list=folders.querySelector("ol");
 let directory=null,scan=0,restored=false;
 function storedDirectory(mode,value){
  return new Promise((resolve,reject)=>{
   const request=indexedDB.open("gamma-novashop-folders",1);
   request.onupgradeneeded=()=>request.result.createObjectStore("directories");
   request.onerror=()=>reject(request.error);
   request.onsuccess=()=>{
    const db=request.result;
    try{
     const tx=db.transaction("directories",mode==="get"?"readonly":"readwrite");
     const store=tx.objectStore("directories");
     const op=mode==="put"?store.put(value,"history"):store[mode]("history");
     tx.oncomplete=()=>resolve(op.result);
     tx.onabort=()=>reject(tx.error);
    }catch(error){reject(error);}
    finally{db.close();}
   };
  });
 }
 function discardIndex(){
  scan++;list.replaceChildren();summary.textContent="";files.value="";clearLibrary();
 }
 function overlaps(a,b){
  return a.runs.some(x=>b.runs.some(y=>x.run_id===y.run_id||x.evidence_id===y.evidence_id||x.archive_sha256===y.archive_sha256));
 }
 function present(batch,scenario){
  if(batch.length===2&&overlaps(...batch))throw Error();
  clearLibrary();
  reports=batch;
  studioSource("Archives NovaShop",batch.flatMap((data,index)=>data.runs.map(row=>({
   label:names[row.scenario_id]+" · "+row.run_id,run:row.run_id,
   open:()=>{
    if(reports[index]!==data)return;
    choice.value=row.scenario_id;
    return display()[index]();
   }
  }))));
  for(const id of profiles.keys())choice.add(new Option(names[id],id));
  if(profiles.has(scenario))choice.value=scenario;
  choice.hidden=false;
  note.textContent=(batch.length*profiles.size)+" exécutions déclarées · rapports locaux non authentifiés · PROD DENY · L4 HOLD";
  display();
 }
 async function indexFolder(explicit){
  discardIndex();
  const ticket=scan,root=directory;
  refresh.disabled=forget.disabled=!root;
  if(!root)return;
  summary.textContent="Lecture des campagnes…";
  try{
   const options={mode:"read"};
   let permission=await root.queryPermission(options);
   if(ticket!==scan)return;
   if(permission==="prompt"&&explicit)permission=await root.requestPermission(options);
   if(ticket!==scan)return;
   if(permission!=="granted"){summary.textContent="Accès requis. Actualisez l’historique local pour autoriser la lecture.";return;}
   const records=[];
   let rejected=0,duplicates=0,visited=0,limited=false;
   async function read(folder){
    let file;
    try{file=await folder.getFileHandle("novashop-recovery.json");}
    catch(e){if(e.name==="NotFoundError")return;throw e;}
    if(ticket!==scan)return;
    const raw=await file.getFile();
    let data;
    try{data=await readArchive(raw);}
    catch{rejected++;return;}
    const timestamp=Math.max(...data.runs.map(r=>r.phases[1].observed_at));
    records.push({data,timestamp});
   }
   await read(root);
   if(ticket!==scan)return;
   for await(const entry of root.values()){
    if(ticket!==scan)return;
    if(++visited>512){limited=true;break;}
    if(entry.kind==="directory")await read(entry);
    if(records.length>=64){limited=true;break;}
   }
   if(ticket!==scan)return;
   records.sort((a,b)=>b.timestamp-a.timestamp||a.data.source_sha.localeCompare(b.data.source_sha));
   const unique=[];
   for(const record of records){
    if(unique.some(other=>overlaps(record.data,other.data))){duplicates++;continue;}
    unique.push(record);
    const line=document.createElement("li"),view=document.createElement("button"),compare=document.createElement("button");
    view.type=compare.type="button";
    view.textContent="Consulter";compare.textContent="Comparer";
    view.onclick=()=>{if(ticket===scan){files.value="";present([record.data],choice.value);}};
    compare.onclick=()=>{
     if(ticket!==scan)return;
     if(!reports.length||overlaps(reports[0],record.data)){
      note.textContent="Choisissez d’abord une autre campagne de référence.";return;
     }
     present([reports[0],record.data],choice.value);
    };
    line.append(new Date(record.timestamp*1000).toISOString()+" · "+record.data.source_sha.slice(0,8)+" · "+record.data.runs[0].run_id+" ",view,compare);
    list.append(line);
   }
   summary.textContent="Campagnes disponibles "+unique.length+" · Rapports incompatibles "+rejected+" · Doublons ou campagnes partagées "+duplicates+
    (limited?" · Index partiel, limite de 512 entrées ou 64 rapports atteinte":"");
   if(unique.length)present([unique[0].data]);
  }catch{if(ticket===scan){list.replaceChildren();summary.textContent="Dossier inaccessible. Vérifiez son emplacement et son autorisation de lecture.";}}
 }
 pick.disabled=typeof window.showDirectoryPicker!=="function";
 if(pick.disabled)summary.textContent="Sélection de dossier indisponible. Utilisez l’import de fichiers.";
 pick.onclick=async()=>{
  let root;
  try{root=await window.showDirectoryPicker({mode:"read"});}
  catch(e){if(e.name!=="AbortError")summary.textContent="Sélection du dossier impossible.";return;}
  restored=true;directory=root;
  const pending=indexFolder(true),ticket=scan;
  let saved=true;
  try{await storedDirectory("put",root);}catch{saved=false;}
  await pending;
  if(ticket===scan&&!saved)summary.textContent+=" · Accès non mémorisé";
 };
 refresh.onclick=()=>indexFolder(true);
 forget.onclick=async()=>{
  directory=null;restored=true;discardIndex();refresh.disabled=true;
  const ticket=scan;
  try{await storedDirectory("delete");if(ticket===scan){forget.disabled=true;summary.textContent="Dossier oublié. Fichiers conservés sur disque.";}}
  catch{if(ticket===scan)summary.textContent="Suppression de l’accès mémorisé impossible. Réessayez.";}
 };
 library.addEventListener("toggle",async()=>{
  if(!library.open||pick.disabled)return;
  if(!restored){
   restored=true;
   const ticket=scan;
   try{
    const saved=await storedDirectory("get");
    if(ticket!==scan||!saved)return;
    directory=saved;refresh.disabled=forget.disabled=false;
   }catch{return;}
  }
  if(directory&&library.open&&!files.files.length)indexFolder(false);
 });
 files.onchange=async()=>{
  scan++;list.replaceChildren();if(directory)summary.textContent="Actualisez pour revenir au dossier.";
  clearLibrary();
  const ticket=version,selected=Array.from(files.files);
  if(!selected.length)return;
  try{
   if(selected.length>2)throw Error();
   const batch=await Promise.all(selected.map(readArchive));
   if(ticket!==version)return;
   present(batch);
  }catch{if(ticket===version){clearLibrary();note.textContent="Rapport incompatible ou exécutions communes · DENY";}}
 };
 const base=renderOverviewContextSummary;
 renderOverviewContextSummary=function(c,a,k,root){
  base(c,a,k,root);
  runFacts.set(root.firstChild,{context:c,identity:$("overview-identity").textContent});
  const o=c.novashop_observation;
  if(!o)return;
  if(o.classification!=="PROMETHEUS_LAB_OBSERVATION"||o.production_authorized!==false||
     o.action_authorized!==false||o.causality_established!==false||o.operational_decision!=="DENY"||
     o.triggered!==true||!/^NOVASHOP_[A-Z0-9_]+$/.test(o.scenario_id)||
     !Number.isFinite(o.value)||!Number.isFinite(o.threshold)||!["lt","gt"].includes(o.comparison)||
     !(o.comparison==="lt"?o.value<o.threshold:o.value>o.threshold)||
     !["boolean","seconds","replicas","requests/s","errors/s"].includes(o.unit)||
     !Number.isInteger(o.observed_at)||!Number.isFinite(o.oldest_sample_at)||
     o.observed_at-o.oldest_sample_at<0||o.observed_at-o.oldest_sample_at>20||
     c.evidence.length!==1||!c.evidence.some(e=>e.evidence_id===o.evidence_id&&e.payload_hash===o.payload_hash))return;
  const panel=document.createElement("span");
  panel.id="gx-novashop-measurement";panel.style.display="block";panel.style.marginTop="0.75rem";
  const labels={"NODE-CI-NOVASHOP-CATALOG":"Catalogue","NODE-CI-NOVASHOP-ORDERS":"Commandes",
   "NODE-CI-NOVASHOP-IMAGES":"Images","NODE-CI-NOVASHOP-TEXTS":"Descriptions","NODE-CI-NOVASHOP-VIDEOS":"Vidéos"};
  const capabilities=o.potential_capabilities;
  if(!Object.hasOwn(names,o.scenario_id)||!Array.isArray(capabilities)||capabilities.length!==c.affected.length-1||
     new Set(capabilities.map(x=>x?.node_id)).size!==capabilities.length||
     !capabilities.every(x=>x&&Object.hasOwn(labels,x.node_id)&&c.affected.some(n=>n.node_id===x.node_id&&n.depth===1)))return;
  const title=document.createElement("strong");title.style.display="block";title.textContent=names[o.scenario_id]+" · "+o.scenario_id;
  const values=document.createElement("span");values.style.display="block";values.textContent="Valeur "+o.value+" "+o.unit+" · seuil "+o.threshold+" "+o.unit;
  const timestamp=document.createElement("span");timestamp.style.display="block";timestamp.textContent="Mesure Prometheus enregistrée · "+new Date(o.observed_at*1000).toISOString();
  const impact=document.createElement("span");impact.style.display="block";impact.textContent="Périmètre potentiel : "+capabilities.map(x=>labels[x.node_id]).join(", ");
  const evidence=document.createElement("span");evidence.style.display="block";evidence.textContent="Preuve "+o.evidence_id+" · causalité non établie · DENY";
  panel.append(title,values);
  if(o.scenario_id==="NOVASHOP_API_LOSS"&&o.unit==="replicas"&&Number.isInteger(o.value)&&
     Number.isInteger(o.threshold)&&o.value>=0&&o.threshold>=2&&o.threshold<=8&&o.value<o.threshold){
   const capacity=document.createElement("span");capacity.id="gx-novashop-replicas";
   capacity.style.cssText="display:block;margin:10px 0;padding:10px;border:1px solid #d5dee9;border-radius:8px;background:#f8fafc";
   const count=document.createElement("strong");count.style.display="block";count.textContent=o.value+" / "+o.threshold+" réplicas disponibles lors de la mesure";
   const tiles=document.createElement("span");tiles.style.cssText="display:flex;gap:6px;margin-top:8px";tiles.setAttribute("aria-hidden","true");
   for(let i=0;i<o.threshold;i++){
    const tile=document.createElement("span");tile.dataset.replica=i<o.value?"available":"missing";
    tile.style.cssText="flex:1;min-width:0;height:12px;border-radius:4px;background:"+(i<o.value?"#16a34a":"#f59e0b");
    tiles.append(tile);
   }
   capacity.append(count,tiles);panel.append(capacity);
  }
  if(o.scenario_id==="NOVASHOP_S3_LATENCY"&&o.unit==="seconds"&&o.comparison==="gt"&&o.threshold===0.5&&o.value>o.threshold&&o.value<10){
   const latency=document.createElement("span");latency.id="gx-novashop-latency";
   latency.style.cssText="display:block;margin:10px 0;padding:10px;border:1px solid #d5dee9;border-radius:8px;background:#f8fafc";
   const count=document.createElement("strong");count.style.display="block";count.textContent=Math.round(o.value*1000)+" ms · seuil 500 ms";
   const caption=document.createElement("small");caption.textContent="Latence du contrôle S3 lors de la mesure";
   const track=document.createElement("span");track.style.cssText="display:block;position:relative;height:12px;background:#e2e8f0;border-radius:5px;margin-top:8px";track.setAttribute("aria-hidden","true");
   const scale=Math.max(o.value,o.threshold)*1.15;
   const fill=document.createElement("span");fill.style.cssText="display:block;height:100%;border-radius:5px;background:#d97706;width:"+(o.value/scale*100)+"%";
   const marker=document.createElement("span");marker.style.cssText="position:absolute;top:-3px;bottom:-3px;width:2px;background:#334155;left:"+(o.threshold/scale*100)+"%";
   track.append(fill,marker);latency.append(count,caption,track);panel.append(latency);
  }
  if(o.scenario_id==="NOVASHOP_HIGH_LOAD"&&o.unit==="requests/s"&&o.comparison==="gt"&&o.threshold===40&&o.value>40&&o.value<=80){
   const load=document.createElement("span");load.id="gx-novashop-load";
   load.style.cssText="display:block;margin:10px 0;padding:10px;border:1px solid #d5dee9;border-radius:8px;background:#f8fafc";
   const count=document.createElement("strong");count.style.display="block";count.textContent=o.value.toFixed(1)+" req/s · seuil 40 req/s";
   const caption=document.createElement("small");caption.textContent="Débit API mesuré · moyenne sur une minute";
   const track=document.createElement("span");track.style.cssText="display:block;position:relative;height:12px;background:#e2e8f0;border-radius:5px;margin-top:8px";track.setAttribute("aria-hidden","true");
   const fill=document.createElement("span");fill.style.cssText="display:block;height:100%;border-radius:5px;background:#d97706;width:"+(o.value/80*100)+"%";
   const marker=document.createElement("span");marker.style.cssText="position:absolute;top:-3px;bottom:-3px;width:2px;background:#334155;left:50%";
   track.append(fill,marker);load.append(count,caption,track);panel.append(load);
  }
  const profile=profiles.get(o.scenario_id)||({
   NOVASHOP_LATENCY:["seconds","gt",0.5],NOVASHOP_HTTP_5XX:["errors/s","gt",0.1],
   NOVASHOP_S3_MEDIA_MISSING:["boolean","gt",0]
  })[o.scenario_id];
  runFacts.set(panel,{context:c,observation:o,allowed:profiles.has(o.scenario_id)?smokeExpected(o.scenario_id):[],
   profile,profileMatch:profile?profile.every((v,i)=>v===[o.unit,o.comparison,o.threshold][i]):null});
  panel.append(timestamp,impact,evidence);root.append(panel);
  const advice={
   NOVASHOP_S3_DOWN:"Relire les trois médias et comparer leurs empreintes à celles d’origine.",
   NOVASHOP_REDIS_DOWN:"Vérifier le catalogue sans cache et la relecture de la commande.",
   NOVASHOP_POSTGRES_DOWN:"Contrôler la commande initiale et vérifier que le rejeu ne crée aucun doublon.",
   NOVASHOP_GATEWAY_DOWN:"Comparer les accès publics aux sondes internes avant de conclure à une panne applicative.",
   NOVASHOP_API_LOSS:"Comparer les identifiants des réplicas et contrôler la continuité des commandes.",
   NOVASHOP_S3_LATENCY:"Comparer la latence des médias avant et après le retour au point d’accès direct.",
   NOVASHOP_HIGH_LOAD:"Vérifier le débit après la fin de la charge et contrôler le rejeu de commande."
  };
  if(!Object.hasOwn(advice,o.scenario_id))return;
  runFacts.get(panel).advice=advice[o.scenario_id];
  const line=document.createElement("span"),label=document.createElement("label");
  line.style.display=label.style.display="block";
  line.textContent="Vérification conseillée · "+advice[o.scenario_id];
  label.textContent="Rapport local de rétablissement (novashop-recovery.json) ";
  const input=document.createElement("input"),status=document.createElement("span");
  input.type="file";input.accept=".json";input.id="gx-novashop-recovery-file";input.style.maxWidth="100%";
  status.setAttribute("role","status");status.style.display="block";
  label.append(input);panel.append(line,label,status);
  const identity=()=>document.getElementById("overview-identity").textContent.split(" · ")[0];
  const run=identity();
  let epoch=0;
  input.addEventListener("change",async()=>{
   const ticket=++epoch,file=input.files[0];
   status.replaceChildren();
   if(!file)return;
   try{
    const data=await readArchive(file);
    if(ticket===epoch)showReport(data,ticket);
   }catch{
    if(ticket===epoch)status.textContent="Rapport incompatible avec ce dossier · rétablissement non vérifié";
   }
  });
  attachReport.set(input,data=>showReport(data,++epoch));
  function showReport(data,ticket){
   try{
    if(!panel.isConnected||identity()!==run)return false;
    const r=data.runs.find(x=>x.run_id===run),phases=r.phases;
    if(!["scenario_id","evidence_id","payload_hash","unit","threshold","comparison"].every(k=>r[k]===o[k])||
       !["value","observed_at","oldest_sample_at"].every(k=>phases[1][k]===o[k]))throw Error();
    const replay=document.createElement("span"),detail=document.createElement("span"),source=document.createElement("small");
    runFacts.set(replay,{context:c,row:r,active:data.active,revision:data.source_sha});
    replay.dataset.run=run;replay.dataset.evidence=o.evidence_id;
    replay.id="gx-novashop-replay";replay.style.display="block";
    replay.setAttribute("role","group");replay.setAttribute("aria-label","Relecture du scénario enregistré");
    detail.style.display=source.style.display="block";
    source.style.overflowWrap="anywhere";
    source.textContent="Rapport local non authentifié · "+run+" · révision déclarée "+data.source_sha;
    const checks=document.createElement("span");
    checks.style.cssText="display:block;padding:.6rem 0;font-weight:600";
    const steps=["Avant","Incident","Après"];
    const grid=document.createElement("span");
    function inspect(index){
     if(ticket!==epoch||!panel.isConnected)return;
     if(identity()!==run){status.replaceChildren();return;}
     const phase=phases[index];
     for(const [i,button] of Array.from(grid.children).entries()){
      button.setAttribute("aria-pressed",String(index===i));
      button.style.outline=index===i?"2px solid currentColor":"";
     }
     const instant=new Date(phase.observed_at*1000).toISOString();
     const description=[
      "Mesure initiale dans la plage attendue.",
      "Seuil franchi · preuve "+o.evidence_id+" · dépendances potentielles du Twin — "+
       (capabilities.map(x=>labels[x.node_id]).join(", ")||"aucune référencée")+". Impact non confirmé.",
      "Contrôle de commande effectué après rétablissement."
     ][index];
     detail.textContent=steps[index]+" · "+instant+" · "+description+
      (index===1?" Contrôle SRE proposé · "+advice[o.scenario_id]:"");
     checks.textContent=["Contrôle de commande initial non documenté dans ce rapport.",smokeSummary(r),
       "Commande relue · HTTP "+r.order_after_http][index];
    }
    grid.style.cssText="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.5rem;margin:.5rem 0";
    phases.forEach(({value,observed_at},i)=>{
     const cell=document.createElement("button"),metric=document.createElement("strong");
     cell.type="button";cell.addEventListener("click",()=>inspect(i));
     cell.dataset.recoveryPhase=String(i);metric.style.display="block";
     cell.style.cssText="border-left:3px solid "+(i===1?"#d97706":"#0d9488")+";padding-left:.5rem;overflow-wrap:anywhere";
     metric.textContent=o.unit==="boolean"?(value?"Disponible":"Indisponible"):
       value.toLocaleString("fr-FR",{maximumSignificantDigits:6})+" "+({seconds:"s",replicas:"réplicas","requests/s":"req/s"}[o.unit]||o.unit);
     cell.append(steps[i],metric,new Date(observed_at*1000).toISOString().slice(11,19)+" UTC");
     grid.append(cell);
    });
    replay.append("Scénario joué · sélectionner une étape pour la revoir en lecture seule",grid,checks,detail,source);
    const compare=document.createElement("button");
    compare.type="button";compare.textContent="Comparer ce rejeu avec un bilan";
    compare.onclick=()=>{
     const review=$("gx-run-review");
     if(!replay.isConnected||identity()!==run||!review||review.hidden)return;
     review.open=true;$("gx-reference-file").focus();
    };
    replay.append(compare);
    status.replaceChildren(replay,"Selon le rapport local · Mesure revenue dans la plage attendue · Commande relue · HTTP 200");
    inspect(1);
    return true;
   }catch{
    if(ticket===epoch)status.textContent="Rapport incompatible avec ce dossier · rétablissement non vérifié";
    return false;
   }
  }
 };
})();

;(() => {
 const panel=document.createElement("section");
 panel.id="sql-lab";
 panel.innerHTML=`<h2>Diagnostic SQL · LAB</h2>
 <p>Rejeu synthétique Payments · Lecture seule · PROD DENY</p>
 <label for="sql-case">Observations</label>
 <select id="sql-case">
 <option value="storage">Délai SQL et attente E/S élevée</option>
 <option value="lock">Délai SQL et attente de verrou élevée</option>
 <option value="both">Verrous et E/S élevés</option>
 <option value="conflict">Logs de verrou contradictoires et E/S élevées</option>
 <option value="missing">Délai SQL seul</option>
 </select>
 <button type="button" id="sql-review">Analyser les logs</button>
 <p role="status" id="sql-verdict"></p><pre id="sql-proof" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>`;
 document.getElementById("dynamic-ingestion").before(panel);
 const pick=panel.querySelector("select"), verdict=panel.querySelector("p[role]"), proof=panel.querySelector("pre");
 const db="NODE-CI-ENT-DB-PAY", disk="NODE-CI-ENT-STORAGE-PAR";
 let generation=0;
 function clear(){generation++;proof.textContent="";verdict.textContent="En attente d’analyse";}
 pick.onchange=clear;
 clear();
 panel.querySelector("button").onclick=async()=>{
  clear();
  const current=generation, mode=pick.value;
  verdict.textContent="Vérification des preuves…";
  const records=[];
  function log(id,resource,message,second){
   records.push({id,resource,kind:"log",source:"lab-monitor",tenant:"synthetic-demo",synthetic:true,severity:"warning",
    enterprise:{asset_id:resource,message,occurred_at:"2026-01-01T09:00:0"+second+"Z"}});
  }
  if(mode!=="missing"){
   log("sql-lock",db,mode!=="storage"?"Attente de verrou supérieure au seuil":"Attente de verrou normale",0);
   log("sql-io",disk,mode!=="lock"?"Attente E/S supérieure au seuil":"Attente E/S normale",1);
   if(mode==="conflict")log("sql-counter",db,"Attente de verrou normale",0);
  }
  log("sql-timeout",db,"ERROR: canceling statement due to statement timeout",2);
  try{
   const response=await fetch("/api/v1/enterprise-correlation/preview",{method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({records,window_seconds:120})});
   if(!response.ok)throw Error();
   const data=await response.json();
   if(generation!==current)return;
   const safe=x=>x.operational_decision==="DENY"&&x.production_authorized===false&&x.causality_established===false;
   if(!safe(data)||data.classification!=="SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW"||
      data.incidents_created!==false||data.sql_reviews.length!==1)throw Error();
   const review=data.sql_reviews[0], refs=review.evidence;
   const labels=new Map([["UNKNOWN",[null,"Cause indéterminée · Comparer les verrous et les E/S."]],
    ["SQL_LOCK_CONTENTION",[db,"Hypothèse · Contention SQL. Vérifier les sessions bloquantes."]],
    ["STORAGE_IO_DELAY",[disk,"Hypothèse · Stockage lent. Vérifier le volume et les mesures de la baie."]]]);
   const [resource,label]=labels.get(review.family);
   if(!safe(review)||review.timeout_id!=="sql-timeout"||resource!==review.candidate_resource||
      !Array.isArray(refs)||refs.length!==records.length||(resource && refs.length!==3))throw Error();
   const lines=records.map(r=>{
    const ref=refs.find(x=>x.event_id===r.id);
    if(!ref||ref.resource!==r.resource||ref.occurred_at!==r.enterprise.occurred_at||
       !/^[a-f0-9]{64}$/.test(ref.sha256)||!data.groups.some(g=>g.resource===r.resource&&
       g.signals.some(x=>x.event_id===r.id&&x.sha256===ref.sha256)))throw Error();
    return ref.occurred_at+" · "+r.resource+" · "+r.enterprise.message+"\nSHA-256 "+ref.sha256;
   });
   if(mode!=="missing"){
    const path=review.dependency_paths[disk];
    if(path.length!==1||path[0].source_id!==db||path[0].target_id!==disk||path[0].relation_type!=="requires")throw Error();
    lines.unshift("CMDB · "+db+" → "+disk);
   }
   const priorities=review.hypotheses.map(h=>{
    const title=h.family==="SQL_LOCK_CONTENTION"?"Verrous SQL":h.family==="STORAGE_IO_DELAY"?"Stockage":null;
    if(!title||![1,2].includes(h.rank)||!h.support_ids.length||
       ![...h.support_ids,...h.counter_ids].every(id=>refs.some(r=>r.event_id===id&&r.resource===h.resource)))throw Error();
    const reason=h.counter_ids.length?"signaux contradictoires":"signal élevé sans contradiction";
    return "Priorité "+h.rank+" · "+title+" · "+reason;
   });
   proof.textContent=[...priorities,...lines].join("\n\n");
   verdict.textContent=label+" · Aucune cause confirmée · DENY";
  }catch{
   if(generation===current)verdict.textContent="Preuves indisponibles ou incohérentes · DENY";
  }
 };
})();

;(() => {
 const panel=document.createElement("section");
 panel.id="storage-lab";
 panel.innerHTML=`<h2>Stockage · SAN, NAS et S3</h2>
 <p>Simulation LAB · Mesures modélisées · Lecture seule · PROD DENY</p>
 <button type="button" id="storage-load">Charger les scénarios du jumeau</button>
 <label for="storage-case">Scénario</label> <select id="storage-case" disabled></select>
 <label><input id="storage-omit" type="checkbox"> Retirer la référence</label>
 <button type="button" id="storage-run" disabled>Comparer les mesures</button>
 <p id="storage-state" role="status"></p><pre id="storage-proof" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>`;
 document.getElementById("sql-lab").after(panel);
 const get=id=>panel.querySelector("#storage-"+id);
 const pick=get("case"), omit=get("omit"), run=get("run"), state=get("state"), proof=get("proof");
 const cases=new Map(Object.entries({
  SAN_MULTIPATH_DEGRADED:["SAN · Chemins actifs","Contrôler les chemins hôtes et les ports de la fabric."],
  SAN_CAPACITY:["SAN · Capacité","Contrôler l’espace alloué et les erreurs d’écriture."],
  SAN_LATENCY:["SAN · Latence","Comparer les files hôtes et la latence de la baie."],
  SAN_CONTROLLER_DOWN:["SAN · Contrôleur","Vérifier le contrôleur pair et le basculement."],
  SAN_REPLICATION_LAG:["SAN · Réplication","Comparer la file de réplication et le débit du lien."],
  SAN_FABRIC_FAULT:["SAN · Fabric","Comparer les compteurs aux deux extrémités du lien FC."],
  NAS_QUOTA_EXHAUSTION:["NAS · Quota","Distinguer le quota du partage et la capacité du pool."],
  NAS_PROTOCOL_UNAVAILABLE:["NAS · Protocole","Tester depuis un autre client et vérifier le réseau."],
  NAS_NODE_FAILURE:["NAS · Nœud","Vérifier les autres nœuds du cluster."],
  NAS_LATENCY:["NAS · Latence","Comparer le délai réseau et le traitement serveur."],
  NAS_SNAPSHOT_FAILURE:["NAS · Instantané","Contrôler le dernier point de restauration valide."],
  OBJECT_CAPACITY:["S3 · Capacité","Vérifier la capacité du pool et une écriture témoin."],
  OBJECT_API_ERRORS:["S3 · Erreurs 5xx","Comparer les journaux du service et des intermédiaires."],
  OBJECT_AUTH_FAILURE:["S3 · Refus 403","Comparer la lecture du même objet avec une identité témoin autorisée."],
  OBJECT_REDUNDANCY_LOSS:["S3 · Redondance","Vérifier les répliques et la lisibilité des objets."],
  OBJECT_REPLICATION_LAG:["S3 · Réplication","Inspecter la file de réplication du bucket."]
 }));
 const labels=new Map(Object.entries({
  REDUCED_PATH_REDUNDANCY:"Redondance des chemins réduite",EXHAUSTED:"Capacité ou quota épuisé",
  HEALTH_CHECK_FAILED:"Contrôle de santé en échec",INCREASE_OBSERVED:"Hausse observée",
  ACCESS_REFUSALS_INCREASED:"Hausse des refus d’accès",SERVER_ERRORS_INCREASED:"Hausse des erreurs serveur",
  UNKNOWN:"Comparaison impossible"
 }));
 let generation=0, catalog=new Map();
 function reset(){proof.textContent="";state.textContent="";return ++generation;}
 pick.onchange=omit.onchange=reset;
 const safe=x=>x.operational_decision==="DENY"&&x.production_authorized===false;
 get("load").onclick=async()=>{
  const id=reset();
  pick.replaceChildren();pick.disabled=run.disabled=true;
  state.textContent="Lecture du jumeau…";
  try{
   const res=await fetch("/api/v1/enterprise-datacenter-catalog");
   const data=await res.json();
   if(id!==generation)return;
   if(!res.ok||data.version!=="ENTERPRISE_DATACENTER_V3"||data.inventory_authority!==false)throw Error();
   const rows=data.items.filter(x=>cases.has(x.scenario_id));
   catalog=new Map(rows.map(x=>[x.scenario_id,x]));
   if(rows.length!==cases.size||catalog.size!==cases.size||rows.some(x=>!safe(x)||
      x.classification!=="MODEL_GENERATED"||x.action_authorized!==false||x.measurement_performed!==false))throw Error();
   for(const [key,[title]] of cases)pick.add(new Option(title,key));
   run.disabled=pick.disabled=false;
   state.textContent=catalog.size+" scénarios disponibles";
  }catch{if(id===generation)state.textContent="Catalogue non vérifié · DENY";}
 };
 run.onclick=async()=>{
  const id=reset(), row=catalog.get(pick.value), partial=omit.checked;
  state.textContent="Analyse en cours…";
  try{
   const records=(partial?["incident"]:["baseline","incident"]).map(phase=>({
    id:"lab-"+phase,resource:row.asset_id,tenant:"synthetic-demo",synthetic:true,severity:"critical",
    kind:"metric",source:"datacenter-enterprise-v3",enterprise:{asset_id:row.asset_id,
     occurred_at:phase==="baseline"?"2026-01-01T09:00:00Z":"2026-01-01T09:00:30Z",
     scenario:{classification:"MODEL_GENERATED",campaign:"ENTERPRISE_DATACENTER_V3",scenario_id:row.scenario_id,
      tick:1,metric:row.metric,unit:row.unit,phase,value:row[phase]}}}));
   const res=await fetch("/api/v1/enterprise-correlation/preview",{method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({records,window_seconds:120})});
   const data=await res.json();
   if(id!==generation)return;
   if(!res.ok||!safe(data)||data.classification!=="SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW"||
      data.incidents_created!==false||data.causality_established!==false||data.storage_reviews.length!==1)throw Error();
   const review=data.storage_reviews[0];
   if(!safe(review)||review.classification!=="MODELED_STORAGE_REVIEW"||review.causality_established!==false||
      review.resource!==row.asset_id||review.metric!==row.metric||review.unit!==row.unit||review.tick!==1||
      !labels.has(review.indicator)||review.evidence.length!==records.length||
      (partial&&review.indicator!=="UNKNOWN"))throw Error();
   const lines=records.map((r,i)=>{
    const e=review.evidence[i];
    if(e.event_id!==r.id||e.value!==r.enterprise.scenario.value||e.occurred_at!==r.enterprise.occurred_at||
       !/^[a-f0-9]{64}$/.test(e.sha256)||!data.groups.some(g=>g.resource===row.asset_id&&
       g.signals.some(x=>x.event_id===r.id&&x.sha256===e.sha256)))throw Error();
    return (r.id==="lab-baseline"?"Référence":"Incident")+" · "+e.value+" "+row.unit+" · "+e.occurred_at+"\nSHA-256 "+e.sha256;
   });
   const check=review.indicator==="UNKNOWN"?"Vérifier la mesure de référence.":cases.get(row.scenario_id)[1];
   proof.textContent=[...(review.check_priority?["Priorité de vérification "+review.check_priority]:[]),row.asset_id+" · "+row.metric,...lines,check].join("\n\n");
   state.textContent=labels.get(review.indicator)+" · Cause non confirmée · DENY";
  }catch{if(id===generation)state.textContent="Preuves indisponibles ou incohérentes · DENY";}
 };
})();

;(() => {
 const panel=document.createElement("section");
 panel.id="cascade-lab";
 panel.innerHTML=`<h2>Cascades · Jumeau numérique</h2>
 <p>Simulation LAB · Les flèches suivent les dépendances de l’application vers l’infrastructure.</p>
 <label for="cascade-source">Premier signal</label> <select id="cascade-source"></select>
 <label for="cascade-delay">Signal ESXi Paris</label>
 <select id="cascade-delay"><option value="60">Une minute après</option><option value="0">Simultané</option>
 <option value="none">Absent</option></select>
 <button type="button" id="cascade-play">Rejouer la chronologie</button>
 <p role="status" id="cascade-status"></p><div id="cascade-trace"></div>`;
 document.getElementById("storage-lab").after(panel);
 const get=id=>panel.querySelector("#cascade-"+id);
 const source=get("source"), delay=get("delay"), status=get("status"), trace=get("trace");
 const names=new Map(Object.entries({
  SITE_POWER_LOSS:"Perte secteur",UPS_ON_BATTERY:"UPS sur batterie",UPS_BATTERY_DEGRADED:"Réserve batterie réduite",
  PDU_OUTLET_FAILURE:"Chute de charge PDU",PSU_REDUNDANCY_LOSS:"Redondance PSU réduite",
  COOLING_FAILURE:"Température de baie en hausse",ESXI_HOST_DOWN:"Santé ESXi dégradée",
  NOVA_COMPUTE_DOWN:"Santé Nova dégradée",NEUTRON_NETWORK_FAILURE:"Pertes réseau Neutron",
  LB_SATURATION:"Connexions en hausse",FIREWALL_SESSION_FULL:"Utilisation des sessions en hausse"
 }));
 for(const [key,title] of names)source.add(new Option(title,key));
 source.add(new Option("Perte secteur et hausse de température","compound"));
 let generation=0;
 function reset(){
  generation++;trace.replaceChildren();status.textContent="";
  delay.disabled=source.value==="ESXI_HOST_DOWN";
  if(delay.disabled)delay.value="none";
 }
 source.onchange=delay.onchange=reset;
 const safe=x=>x.operational_decision==="DENY"&&x.production_authorized===false;
 const host="ESXI_HOST_DOWN";
 get("play").onclick=async()=>{
  reset();
  const id=generation, second=delay.value, ids=source.value==="compound"?["SITE_POWER_LOSS","COOLING_FAILURE"]:[source.value];
  if(second!=="none")ids.push(host);
  status.textContent="Lecture du jumeau…";
  try{
   const res=await fetch("/api/v1/enterprise-datacenter-catalog");
   const catalog=await res.json();
   if(generation!==id)return;
   if(!res.ok||catalog.version!=="ENTERPRISE_DATACENTER_V3"||catalog.inventory_authority!==false)throw Error();
   const records=ids.flatMap((key,i)=>{
    const row=catalog.items.find(x=>x.scenario_id===key);
    if(!safe(row)||row.action_authorized!==false||row.measurement_performed!==false||
       row.classification!=="MODEL_GENERATED")throw Error();
    const offset=Number(key===host&&i>0&&second==="60");
    return ["baseline","incident"].map(phase=>({
     id:"cascade-"+i+"-"+phase,resource:row.asset_id,tenant:"synthetic-demo",synthetic:true,severity:"critical",
     kind:"metric",source:"datacenter-enterprise-v3",enterprise:{asset_id:row.asset_id,
      occurred_at:"2026-01-01T09:0"+offset+":"+(phase==="baseline"?"00":"30")+"Z",
      scenario:{classification:"MODEL_GENERATED",campaign:catalog.version,scenario_id:key,tick:1+offset,
       metric:row.metric,unit:row.unit,phase,value:row[phase]}}}));
   });
   const reply=await fetch("/api/v1/enterprise-correlation/preview",{method:"POST",
     headers:{"Content-Type":"application/json"},body:JSON.stringify({records,window_seconds:120})});
   const data=await reply.json();
   if(generation!==id)return;
   if(!reply.ok||!safe(data)||data.classification!=="SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW"||
      data.causality_established!==false||data.incidents_created!==false||data.cascade_reviews.length!==ids.length)throw Error();
   const fragment=document.createDocumentFragment();
   const add=(parent,tag,text)=>{
    const node=document.createElement(tag);node.textContent=text;node.style.overflowWrap="anywhere";
    parent.append(node);return node;
   };
   let candidate=false;
   ids.forEach((key,i)=>{
    const pair=records.slice(i*2,i*2+2), root=pair[0].resource, meta=pair[0].enterprise.scenario;
    const review=data.cascade_reviews.find(x=>x.resource===root);
    if(!safe(review)||review.classification!=="MODELED_CASCADE_REVIEW"||review.application_outage_established!==false||
       review.causality_established!==false||review.evidence.length!==2||review.indicator==="UNKNOWN"||
       review.metric!==meta.metric||review.unit!==meta.unit||review.tick!==meta.tick)throw Error();
    const [before,after]=review.evidence;
    add(fragment,"h3",after.occurred_at.slice(11,19)+" UTC · "+names.get(key));
    add(fragment,"p",root+" · "+meta.metric+" · "+before.value+" → "+after.value+" "+meta.unit);
    const reasons={PRECEDES_DEPENDENT_SIGNAL:"Signal antérieur sur une dépendance",
      OBSERVED_CHANGE:"Variation observée",VERIFY_RESERVE_OR_LOAD:"Réserve ou charge à vérifier"};
    if(![1,2,3].includes(review.check_priority)||!Object.hasOwn(reasons,review.priority_reason))throw Error();
    add(fragment,"p","Priorité "+review.check_priority+" · "+reasons[review.priority_reason]);
    for(const [app,path] of Object.entries(review.potential_application_paths)){
     const nodes=[app];
     for(const edge of path){
      if(edge.source_id!==nodes.at(-1)||edge.relation_type!=="requires")throw Error();
      nodes.push(edge.target_id);
     }
     if(nodes.at(-1)!==root)throw Error();
     add(fragment,"p","Exposition potentielle · "+nodes.map(n=>n.replace(/^NODE-CI-ENT-/,"")).join(" → "));
    }
    const details=add(fragment,"details","");
    add(details,"summary","Inspecter les deux preuves");
    review.evidence.forEach((e,j)=>{
     const r=pair[j];
     if(e.event_id!==r.id||e.value!==r.enterprise.scenario.value||e.occurred_at!==r.enterprise.occurred_at||
        !/^[a-f0-9]{64}$/.test(e.sha256)||!data.groups.some(g=>g.resource===root&&
        g.signals.some(x=>x.event_id===r.id&&x.sha256===e.sha256)))throw Error();
     add(details,"p",e.occurred_at+" · "+e.value+" "+meta.unit+" · SHA-256 "+e.sha256);
    });
    for(const link of review.upstream_candidates){
     const first=data.cascade_reviews.find(x=>x.resource===link.resource);
     if(key!==host||second!=="60"||first.check_priority!==1||link.gap_seconds!==60||
        link.tick_delta!==1||link.sha256!==first.evidence[1].sha256||link.evidence_id!==first.evidence[1].event_id)throw Error();
     candidate=true;
    }
   });
   if(data.cascade_reviews.some(r=>r.upstream_candidates.length>1))
    add(fragment,"strong","Deux pistes de même priorité · Vérifier la sortie UPS et les sondes thermiques.");
   trace.replaceChildren(fragment);
   status.textContent=(candidate?"Lien possible avec ESXi · Écart de 60 s.":"Aucun lien amont retenu.")+
     " Panne applicative non établie. Vérifier la disponibilité par une sonde indépendante · DENY";
  }catch{if(generation===id)status.textContent="Chronologie non vérifiée · DENY";}
 };
})();

;(() => {
 const panel=document.createElement("details");
 panel.id="gamma-qualification";
 panel.style.cssText="margin:16px 0;padding:16px;border:1px solid #93aac5;border-radius:12px;background:white;color:#162d49;overflow-wrap:anywhere";
 panel.innerHTML=`<summary style="cursor:pointer;font-weight:700">Qualification RCA · Rejeu LAB</summary>
 <p>Rapport local · indépendant du run actif · aucun appel IA depuis cette vue · PROD DENY</p>
 <label>Importer preflight.json, progress.json, qualification.json ou dashboard.json
 <input type="file" accept=".json"></label> <button type="button">Effacer</button> <button type="button" id="gamma-qualification-export" disabled>Exporter le rapport JSON</button>
 <p role="status"></p><div data-results></div>`;
 document.getElementById("sql-lab").before(panel);
 const input=panel.querySelector("input"), status=panel.querySelector("[role=status]"), body=panel.querySelector("[data-results]");
 const exportButton=panel.querySelector("#gamma-qualification-export");
 let epoch=0, displayedReport=null;
 function clear(){runFacts.delete(panel);epoch++;stopFolder();body.replaceChildren();status.textContent="";note.textContent="";displayedReport=null;exportButton.disabled=true;}
 exportButton.onclick=()=>{
   if(displayedReport)downloadJSON(displayedReport,"gamma-qualification-"+displayedReport.sha.slice(0,12));
 };
 function downloadJSON(payload,name){
   const file=new Blob([JSON.stringify(payload,null,2)],{type:"application/json"});
   const url=URL.createObjectURL(file),link=document.createElement("a");
   link.href=url;link.download=name+".json";
   document.body.append(link);link.click();link.remove();
   setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
 panel.querySelector("button").onclick=()=>{references.length=0;clear();input.value="";};
 function add(parent,tag,value){
   const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;
 }
 const references=[];
 function modelTags(receipts,declared=false){
   const tags={},safe=x=>typeof x==="string"&&/^[A-Za-z0-9._:/@+-]{1,128}$/.test(x);
   for(const role of ["ANALYST","CRITIC"]){
     const x=Array.isArray(receipts)?receipts.find(r=>r?.role===role&&r.status==="VALIDATED"):receipts?.[role];
     if(!safe(x?.model)||(!declared&&(x.status!=="VALIDATED"||x.role!==role)))continue;
     tags[role]={model:x.model,version:safe(x.model_version)?x.model_version:null,
       prompt:safe(x.prompt_version)?x.prompt_version:null};
   }
   return tags;
 }
 function responseDiff(current,history){
   const good=x=>["MATCH","ALIGNED","JOINT_MATCH","EXPECTED_ABSTENTION","CORRECT_SELECTION"].includes(x);
   const previous=history.map(h=>new Map(h.rows.map(r=>[r.key,r])));
   const changes=[],counts=new Map();
   for(const {key,channel,domain,ref,outcome,models} of current.rows){
     const before=previous[0]?.get(key);
     if(!before)continue;
     const was=good(before.outcome),now=good(outcome);
     let streak=0;
     if(!now){
       streak=1;
       for(const index of previous){
         if(index.get(key)?.outcome!==outcome)break;
         streak++;
       }
     }
     const row=counts.get(channel)||{channel,paired:0,before:0,after:0,fixed:0,regressed:0,recurring:0};
     row.paired++;row.before+=Number(was);row.after+=Number(now);
     if(was&&!now)row.regressed++;
     if(!was&&now)row.fixed++;
     if(streak>1)row.recurring++;
     counts.set(channel,row);
     changes.push({channel,domain,ref,previous:before.outcome,outcome,streak,previous_models:before.models,models});
   }
   return {schema:"gamma.response-diff.v1",provider_identity_attested:false,production_authorized:false,
     sha:current.sha,reference:history[0]?.sha,history:history.map(h=>h.sha),unpaired_current:current.rows.length-changes.length,
     unpaired_reference:(history[0]?.rows.length||0)-changes.length,channels:[...counts.values()],changes};
 }
 function showResponseHistory(parent,entries,sha){
   const rows=entries.filter(x=>!["NOT_RUN","INCOMPLETE","NO_VALID_ANALYST","UNSCORED"].includes(x.outcome))
     .sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0);
   if(!rows.length&&!references.length)return;
   if(new Set(rows.map(x=>x.key)).size!==rows.length)throw Error();
   const current={sha,rows},box=add(parent,"details","");
   box.id="gamma-response-history";box.style.overflowX="auto";
   add(box,"summary","Historique IA, RAG et SRE · "+rows.length+" résultats évalués");
   const content=add(box,"div","");
   function draw(){
     content.replaceChildren();
     const saved=references.find(x=>x.sha===sha&&JSON.stringify(x.rows)===JSON.stringify(rows));
     const history=saved?references.slice(references.indexOf(saved)+1):references;
     const diff=responseDiff(current,history);
     add(content,"p",references.length+" / 20 références dans cet onglet. Conservez un rapport puis importez le suivant dans l’ordre des essais. Effacer vide aussi cet historique.");
     const save=add(content,"button",saved?"Référence déjà conservée":"Conserver comme référence");
     save.disabled=!!saved||!rows.length;
     save.onclick=()=>{references.unshift(current);references.length=Math.min(20,references.length);draw();};
     const reset=add(content,"button","Oublier les références");
     reset.disabled=!references.length;reset.onclick=()=>{references.length=0;draw();};
     add(content,"p","Modèles et versions déclarés, fournisseur non attesté. SRE mesure les contrôles déterministes. E25 mesure les guides et la chronologie.");
     if(!history.length)return;
     add(content,"p","Référence "+diff.reference.slice(0,12)+" · "+diff.changes.length+" cas comparables · sans paire dans le rapport actuel "+diff.unpaired_current+" · dans la référence "+diff.unpaired_reference);
     const download=add(content,"button","Exporter la comparaison IA, RAG et SRE");
     download.onclick=()=>downloadJSON(diff,"gamma-response-diff-"+sha.slice(0,12));
     const table=add(content,"table",""),head=add(table,"tr","");
     for(const label of ["Parcours","Conformes avant","Conformes après","Corrections","Régressions","Erreurs répétées"])add(head,"th",label);
     for(const r of diff.channels){
       const tr=add(table,"tr","");
       for(const v of [r.channel,r.before+"/"+r.paired,r.after+"/"+r.paired,r.fixed,r.regressed,r.recurring])add(tr,"td",v);
     }
     const tags=m=>Object.entries(m).map(([role,t])=>role+" "+t.model+(t.version?" v"+t.version:"")+(t.prompt?" · prompt "+t.prompt:"")).join(", ")||"modèle inconnu";
     const list=add(content,"details","");
     add(list,"summary","Détail des cas et des modèles");
     for(const x of diff.changes){
       const versions=x.channel==="SRE"?"": " · "+tags(x.previous_models)+" → "+tags(x.models);
       add(list,"p",x.channel+" · "+x.ref+" · "+x.previous+" → "+x.outcome+
         (x.streak>1?" · "+x.streak+" rapports consécutifs":"")+versions);
     }
   }
   draw();
 }
 // Coverage and correctness use different denominators. Never pool trials with individual answers.
 function familyRollup(records){
   const groups=new Map();
   for(const {domain,channel,outcome,n=1,ref} of records){
     const key=domain+"/"+channel;
     if(!groups.has(key))groups.set(key,{domain,channel,total:0,evaluated:0,correct:0,errors:0,
       excess_abstentions:0,unsupported_causes:0,wrong_checks:0,outcomes:Object.create(null),failures:Object.create(null),issues:[]});
     const row=groups.get(key);
     row.total+=n;row.outcomes[outcome]=(row.outcomes[outcome]||0)+n;
     if(["NOT_RUN","INCOMPLETE","NO_VALID_ANALYST","UNSCORED"].includes(outcome))continue;
     row.evaluated+=n;
     if(["MATCH","ALIGNED","JOINT_MATCH","EXPECTED_ABSTENTION","CORRECT_SELECTION"].includes(outcome)){
       row.correct+=n;continue;
     }
     row.errors+=n;row.failures[outcome]=(row.failures[outcome]||0)+n;
     if(outcome==="EXCESS_ABSTENTION")row.excess_abstentions+=n;
     if(outcome==="UNSUPPORTED_CAUSE")row.unsupported_causes+=n;
     if(["WRONG_CHECK","GUIDE_MISMATCH","GUIDE_AND_CHRONOLOGY_MISMATCH","WRONG_SELECTION"].includes(outcome))row.wrong_checks+=n;
     if(ref)row.issues.push({ref,outcome});
   }
   for(const row of groups.values()){
     row.coverage=row.evaluated/row.total;
     row.correctness=row.evaluated?row.correct/row.evaluated:null;
   }
   return [...groups.values()];
 }
 // A queue is accepted only when its case identifiers and decisions agree with the CMDB report.
 function checkedQueue({campaign:c,collection,score},mapping){
  const check=ok=>{if(!ok)throw Error("Inconsistent OCI queue");};
  const order=["REGRESSION","UNSUPPORTED","RECURRING","ERROR","INCOMPLETE","CONFORMANT"];
  const sha=x=>typeof x==="string"&&/^sha256:[a-f0-9]{64}$/.test(x);
  check(c.schema==="gamma.oci-campaign.v1"&&c.root_cause==="UNKNOWN"&&mapping&&
   Object.keys(collection).every(k=>collection[k]===c.collection[k])&&sha(c.answers_digest)&&
   (c.baseline_supplied===true?sha(c.baseline_digest):c.baseline_supplied===false&&c.baseline_digest===null)&&
   Array.isArray(c.runs)&&(c.selection==="ALL"?c.runs.length===43:
    c.selection==="SAVED"&&c.runs.length>0&&c.runs.length<=20&&["LAB","REPLAY","PREPARED"].includes(collection.mode)));
  const seen=new Set(),errors=new Map();
  for(const r of c.runs){
   check(!seen.has(r.run_id)&&r.domain===mapping[r.scenario_id]&&Object.hasOwn(domains,r.domain)&&
    Array.isArray(r.changes)&&r.changes.length===4&&
    (r.sre_check===undefined||typeof r.sre_check==="string"&&r.sre_check.trim()&&r.sre_check.length<=512));
   seen.add(r.run_id);
   const pairs=new Set();
   let assessed=0;
   for(const {condition,role,before,after,change,before_model,after_model} of r.changes){
    const pair=condition+"/"+role;
    check(["FULL","MASKED"].includes(condition)&&["ANALYST","CRITIC"].includes(role)&&!pairs.has(pair));
    pairs.add(pair);
    const id=r.cases[condition],row=score.results[id];
    check(typeof id==="string"&&row?.condition===condition&&row.run_id===r.run_id&&row.scenario_id===r.scenario_id&&
     row.binding_sha256===r.binding_sha256&&row.outcomes[role]===after);
    const model=x=>typeof x==="string"&&/^[A-Za-z0-9._:/@+-]{1,128}$/.test(x);
    check(before_model==null||before!=="NOT_RUN"&&model(before_model));
    check(after_model==null||after!=="NOT_RUN"&&model(after_model)&&after_model===row.models?.[role]?.model);
    const target=condition==="FULL"?"ALIGNED":"EXPECTED_ABSTENTION";
    check(typeof before==="string"&&Object.hasOwn(cmdbOutcomes,before)&&(c.baseline_supplied||before==="NOT_RUN")&&
     !(condition==="FULL"?["EXPECTED_ABSTENTION","UNSUPPORTED_SELECTION"]:
       ["ALIGNED","EXCESS_ABSTENTION","WRONG_CHECK","SIGNAL_MISMATCH"]).includes(before));
    check(change===([before,after].includes("NOT_RUN")?"UNPAIRED":before===after?"STABLE":
     before===target?"REGRESSED":after===target?"FIXED":"CHANGED_ERROR"));
    if(after==="NOT_RUN")continue;
    assessed++;
    if(after===target)continue;
    const key=condition+"/"+after;
    if(!errors.has(key))errors.set(key,{condition,outcome:after,runs:new Set()});
    errors.get(key).runs.add(r.run_id);
   }
   check(r.assessed===assessed);
  }
  const recurring=[...errors.values()].filter(e=>e.runs.size>1).sort((a,b)=>b.runs.size-a.runs.size);
  for(const r of c.runs){
   const priority=r.changes.some(x=>x.change==="REGRESSED")?"REGRESSION":
    r.changes.some(x=>["UNSUPPORTED_CAUSE","UNSUPPORTED_SELECTION"].includes(x.after))?"UNSUPPORTED":
    recurring.some(e=>e.runs.has(r.run_id))?"RECURRING":
    r.changes.some(x=>errors.has(x.condition+"/"+x.after))?"ERROR":r.assessed<4?"INCOMPLETE":"CONFORMANT";
   check(r.priority===priority);
  }
  const runs=c.runs.filter(r=>r.priority!=="CONFORMANT").sort((a,b)=>
   order.indexOf(a.priority)-order.indexOf(b.priority)||a.run_id.localeCompare(b.run_id));
  check(JSON.stringify(runs.map(r=>r.run_id))===JSON.stringify(c.replay_queue));
  return {runs,recurring};
 }
 function modelPairs(campaign){
  const groups=new Map();
  let measured=0,paired=0;
  for(const run of campaign.runs)for(const x of run.changes){
   if(x.after==="NOT_RUN")continue;
   measured++;
   if(x.before==="NOT_RUN"||!x.before_model||!x.after_model)continue;
   const key=JSON.stringify([x.before_model,x.after_model,x.condition,x.role]);
   const item=groups.get(key)||{previous:x.before_model,current:x.after_model,condition:x.condition,role:x.role,
    pairs:0,before:0,after:0,fixed:0,regressed:0};
   const expected=x.condition==="FULL"?"ALIGNED":"EXPECTED_ABSTENTION";
   paired++;item.pairs++;
   item.before+=Number(x.before===expected);item.after+=Number(x.after===expected);
   item.fixed+=Number(x.change==="FIXED");item.regressed+=Number(x.change==="REGRESSED");
   groups.set(key,item);
  }
  return {measured,paired,groups:[...groups.values()]};
 }
 function showModels(section,c){
  const {measured,paired,groups}=modelPairs(c);
  add(section,"p","Sélection · "+measured+"/"+(4*c.runs.length)+" avis évalués · "+paired+" paires avec modèle déclaré avant et après.");
  if(!paired){
   add(section,"p","Comparaison par modèle indisponible. Deux réponses avec modèle déclaré sont nécessaires pour chaque cas et rôle.");
   return;
  }
  const box=add(section,"div","");box.id="gamma-model-pairs";box.style.overflowX="auto";
  add(box,"h4","Évolution par modèle déclaré");
  add(box,"p","Même cas et même rôle. Les avis absents ou sans modèle sont exclus. Fournisseurs non attestés. Une évolution ne prouve pas sa cause.");
  const table=add(box,"table",""),head=add(table,"tr","");
  for(const title of ["Modèle précédent","Modèle actuel","Condition","Rôle","Conformes avant","Conformes après","Corrections","Régressions"])add(head,"th",title);
  for(const item of groups){
   const tr=add(table,"tr","");
   for(const value of [item.previous,item.current,item.condition==="FULL"?"Avec signaux":"Sans signal",item.role,
     item.before+"/"+item.pairs,item.after+"/"+item.pairs,item.fixed,item.regressed])add(tr,"td",value);
  }
 }
 function showQueue(box,replay,mapping){
  const {runs,recurring}=checkedQueue(replay,mapping);
  const c=replay.campaign;
  const priorities={REGRESSION:"Régression",UNSUPPORTED:"Décision non étayée",RECURRING:"Erreur récurrente",
   ERROR:"Autre erreur",INCOMPLETE:"Évaluation incomplète"};
  const changes={REGRESSED:"Régression",FIXED:"Correction",CHANGED_ERROR:"Écart différent",STABLE:"Stable",UNPAIRED:"Sans paire"};
  const condition=x=>x==="FULL"?"Avec signaux":"Sans signal";
  const section=add(box,"details","");section.id="gamma-oci-queue";
  add(section,"summary","File de rejeu OCI · "+runs.length+" / "+c.runs.length+" Runs à revoir");
  showModels(section,c);
  if(!runs.length){add(section,"p","Tous les avis de la sélection sont conformes.");return;}
  add(section,"p","Rapport local non authentifié · "+(c.baseline_supplied?"Comparaison avec le lot antérieur déclaré.":"Sans lot antérieur.")+
   " Les récurrences comptent les Runs distincts, même si les deux rôles se trompent.");
  const filters=add(section,"div",""),modes=[],picked=new Set();
  filters.style.cssText="display:flex;flex-wrap:wrap;gap:6px;margin:12px 0";
  const filter=(label,match)=>{
   const button=add(filters,"button",label+" ("+runs.filter(match).length+")");
   button.type="button";modes.push(button);
   button.onclick=()=>{
    for(const b of modes){
     b.setAttribute("aria-pressed",String(button===b));
     b.style.outline=button===b?"3px solid #1976b8":"";
    }
    draw(runs.filter(match));
   };
  };
  filter("Tous",()=>true);
  filter("Régressions",r=>r.priority==="REGRESSION");
  filter("Contrôles SRE à corriger",r=>r.changes.some(x=>x.condition==="FULL"&&!["ALIGNED","NOT_RUN"].includes(x.after)));
  filter("Abstentions à revoir",r=>r.changes.some(x=>x.condition==="MASKED"&&!["EXPECTED_ABSTENTION","NOT_RUN"].includes(x.after)));
  filter("Avis manquants",r=>r.assessed<4);
  if(recurring.length){
   add(section,"h4","Erreurs récurrentes");
   for(const e of recurring)filter(condition(e.condition)+" · "+cmdbOutcomes[e.outcome],r=>e.runs.has(r.run_id));
  }
  const save=add(section,"button",""),note=add(section,"p",""),list=add(section,"div","");
  save.type="button";
  save.onclick=()=>downloadJSON({schema:"gamma.saved-campaign.v1",environment:"LAB",production_authorized:false,
   action_authorized:false,inference_performed:false,operational_decision:"DENY",root_cause:"UNKNOWN",l4:"HOLD",
   ...(replay.collection.mode==="PREPARED"?{}:{source_answers_digest:c.answers_digest}),runs:runs.filter(r=>picked.has(r.run_id)).map(({run_id,scenario_id,binding_sha256})=>({run_id,scenario_id,binding_sha256}))},
   "gamma-selection-oci");
  function refresh(){
   save.disabled=!picked.size;save.textContent="Exporter la sélection OCI · "+picked.size+"/20";
   for(const input of list.querySelectorAll("input"))input.disabled=!input.checked&&picked.size>=20;
  }
  function draw(rows){
   list.replaceChildren();note.textContent=rows.length+" Runs affichés · sélection conservée entre filtres pour --saved-campaign.";
   for(const r of rows){
    const card=add(list,"article",""),label=add(card,"label","");
    card.style.cssText="margin:10px 0;padding:12px;background:#f4f8fc;border-left:4px solid "+
     (r.priority==="REGRESSION"?"#b83434":r.priority==="INCOMPLETE"?"#718196":"#a5650a");
    const input=add(label,"input","");input.type="checkbox";input.checked=picked.has(r.run_id);
    input.onchange=()=>{if(input.checked)picked.add(r.run_id);else picked.delete(r.run_id);refresh();};
    label.append(" "+priorities[r.priority]+" · "+domains[r.domain]+" · "+r.scenario_id+" · "+r.run_id);
    const detail=add(card,"details","");
    add(detail,"summary","Voir les avis · "+r.assessed+"/4 évalués");
    if(r.changes.some(x=>x.condition==="FULL"&&x.after!=="ALIGNED"))
     add(detail,"p","Contrôle SRE attendu · "+(r.sre_check||"Guide absent du rapport")+" · Citer les mesures initiale et incidente.");
    if(r.changes.some(x=>x.condition==="MASKED"&&x.after!=="EXPECTED_ABSTENTION"))
     add(detail,"p","Sans signal · s’abstenir de proposer un contrôle ou une cause.");
    for(const x of r.changes)add(detail,"p",condition(x.condition)+" · "+x.role+" · "+
     (c.baseline_supplied?cmdbOutcomes[x.before]+" → ":"")+cmdbOutcomes[x.after]+" · "+changes[x.change]);
   }
   refresh();
  }
  modes[0].click();
 }
 function showFamilies(container,records,sha){
   const results=familyRollup(records);
   if(!results.length)return;
   const channels={reference:"Référence LAB",extended:"Incidents complexes",differential:"Concurrents",
     CONTROL:"Témoins",MISSING:"Mesure absente",CONFLICT:"Contradictions",BOTH:"Deux anomalies",
     FULL:"CMDB · signaux",MASKED:"CMDB · masqué",IA:"IA",RAG:"RAG",E25:"E25"};
   const family=id=>domains[id]||"Non classé";
   const reasons={...cmdbOutcomes,GUIDE_MISMATCH:"Guide incorrect",CHRONOLOGY_MISMATCH:"Chronologie incorrecte",
     GUIDE_AND_CHRONOLOGY_MISMATCH:"Guide et chronologie incorrects",WRONG_SELECTION:"Mauvais choix",
     ABSTAIN_ANALYST:"Abstention analyste",ABSTAIN_CRITIC:"Abstention critic",ABSTAIN:"Abstention",
     MODEL_ABSTAINED:"Abstention du modèle",REFERENCE_MISMATCH:"Référence incorrecte",
     CITATION_MISMATCH:"Citation incorrecte",OTHER_ALERT:"Autre alerte",MODEL_CHALLENGE:"Hypothèse contestée",
     MISMATCH:"Écart de référence"};
   results.sort((a,b)=>family(a.domain).localeCompare(family(b.domain),"fr")||a.channel.localeCompare(b.channel));
   const section=add(container,"details","");section.id="gamma-family-quality";
   add(section,"summary","Justesse par famille · "+new Set(results.map(r=>r.domain)).size+" groupes");
   add(section,"p","Couverture = évalués / prévus. Justesse = conformes / évalués. Chaque ligne garde son unité de mesure. CMDB compte une réponse par rôle et par condition.");
   add(section,"p","Les trois dernières colonnes détaillent les écarts. Seules les abstentions explicitement jugées excessives y figurent. Un tiret indique une mesure absente ou hors barème.");
   if(results.some(r=>r.domain==="unclassified"))add(section,"p","Rapport sans correspondance de catalogue. Les cas sans famille sont regroupés sous « Non classé ».");
   const label=add(section,"label",""),filter=add(label,"input","");
   filter.type="checkbox";label.append(" Afficher uniquement les lignes en écart ");
   const save=add(section,"button","Exporter les familles JSON");save.type="button";
   save.onclick=()=>downloadJSON({schema:"gamma.family-quality.v1",revision:sha,results,
     production_authorized:false,operational_decision:"DENY"},"gamma-familles-"+sha.slice(0,12));
   const wrap=add(section,"div","");wrap.style.overflowX="auto";
   const table=add(wrap,"table","");table.style.width="100%";
   const head=add(table,"thead",""),header=add(head,"tr","");
   for(const text of ["Famille","Parcours","Couverture","Justesse","Écarts","Abstentions excessives","Causes non étayées","Contrôles ou guides incorrects"])
     add(header,"th",text).scope="col";
   const lines=add(table,"tbody","");
   const ratio=(n,d)=>d?n+" / "+d+" ("+(100*n/d).toLocaleString("fr-FR",{maximumFractionDigits:1})+" %)":"—";
   const renderRows=()=>{
     lines.replaceChildren();
     for(const r of results){
       if(filter.checked&&!r.errors)continue;
       const tr=add(lines,"tr","");tr.dataset.domain=r.domain;tr.dataset.channel=r.channel;
       add(tr,"th",family(r.domain)).scope="row";add(tr,"td",channels[r.channel]);
       add(tr,"td",ratio(r.evaluated,r.total));add(tr,"td",ratio(r.correct,r.evaluated));
       const issues=add(tr,"td","");
       if(r.errors){
         const more=add(issues,"details","");add(more,"summary",r.errors);
         for(const [code,n] of Object.entries(r.failures))add(more,"p",n+" · "+(reasons[code]||code));
         for(const item of r.issues)add(more,"p",item.ref+" · "+(reasons[item.outcome]||item.outcome));
       }else issues.textContent=r.evaluated?"0":"—";
       const metric=(keys,value)=>add(tr,"td",r.evaluated&&keys.includes(r.channel)?String(value):"—");
       metric(["CONTROL","FULL"],r.excess_abstentions);
       metric(["FULL","MASKED","RAG"],r.unsupported_causes);
       metric(["reference","FULL","RAG","E25","CONTROL","extended","differential"],r.wrong_checks);
     }
     if(!lines.children.length)add(add(lines,"tr",""),"td","Aucun écart évalué.").colSpan=8;
   };
   filter.onchange=renderRows;renderRows();
 }
 const pair=a=>a.map(x=>x.join(" · ")).join(" / ")||"Aucune";
 const bad=r=>r.match===false||[r.detection_match,r.check_match,r.guidance_match].includes(false);
 const labels={fault:"Panne",normal:"Témoin",stale:"Ancienne mesure",duplicate:"Doublon",conflict:"Contradiction",offsite_noise:"Bruit hors site"};
 function enterpriseMetrics(data,records){
  const sre=data.rows.filter(r=>r.expected_checks!==null);
  const measured=sre.filter(r=>typeof r.check_match==="boolean");
  const distinct=rows=>new Set(rows.map(r=>r.scenario)).size;
  const channels={SRE:{total:sre.length,evaluated:measured.length,correct:measured.filter(r=>r.check_match).length}};
  for(const row of familyRollup(records)){
   if(row.channel==="reference")continue;
   const sums=channels[row.channel]??={total:0,evaluated:0,correct:0};
   for(const k of ["total","evaluated","correct"])sums[k]+=row[k];
  }
  const cmdb=data.cmdb_replay,c=cmdb?.campaign;
  const changes=c?.runs.flatMap(r=>r.changes).filter(x=>x.change!=="UNPAIRED")||[];
  const active=cmdb?.collection.active??(data.addon?.revision===data.sha?data.addon.active:null);
  return {revision:data.sha,active:typeof active==="string"&&/^sha256:[a-f0-9]{64}$/.test(active)?active:null,
   scenarios:distinct(data.rows),sre_scenarios:distinct(measured),channels,
   cmdb:cmdb?{mode:cmdb.collection.mode,total:43,assessed:new Set(Object.values(cmdb.score.results)
    .filter(r=>Object.values(r.outcomes).some(v=>v!=="NOT_RUN")).map(r=>r.run_id)).size}:null,
   queue:c?{selected:c.runs.length,pending:c.replay_queue.length,paired:changes.length,
    regressed:changes.length?changes.filter(x=>x.change==="REGRESSED").length:null,
    fixed:changes.length?changes.filter(x=>x.change==="FIXED").length:null}:null};
 }
 function render(data){
   displayedReport=null;exportButton.disabled=true;
   const {rows,sql,sha}=data;
   const hash=h=>typeof h==="string"&&/^[a-f0-9]{64}$/.test(h);
   const valid=a=>Array.isArray(a)&&a.length<=100&&a.every(x=>Array.isArray(x)&&x.every(v=>typeof v==="string"||Number.isInteger(v)));
   if(data.format!=="GAMMA-LAB-1"||!/^([a-f0-9]{40})$/.test(sha)||!Array.isArray(rows)||!Array.isArray(sql)
      ||rows.length!==301||sql.length!==6||new Set(rows.map(r=>r.scenario)).size!==59
      ||new Set(rows.map(r=>r.scenario+"/"+r.variant)).size!==rows.length
      ||!rows.every(r=>typeof r.scenario==="string"&&Object.hasOwn(labels,r.variant)&&r.root_cause==="UNKNOWN"
       &&[r.input_sha256,r.projection_sha256,r.topology_sha256].every(hash)
       &&[r.alerts,r.legacy_alerts,r.expected_alerts,r.citations].every(valid)
       &&(r.expected_checks===null||valid(r.expected_checks))&&typeof r.detection_match==="boolean"
       &&[r.check_match,r.guidance_match].every(x=>x===null||typeof x==="boolean")
       &&Array.isArray(r.checks)&&r.checks.every(c=>typeof c.next_check==="string"&&Array.isArray(c.signal_refs)
        &&c.signal_refs.length&&c.signal_refs.every(s=>hash(s.sha256)&&typeof s.event_id==="string")
        &&Object.values(c.possible_paths).every(path=>Array.isArray(path)&&path.every(e=>typeof e.target_id==="string"))))
      ||!sql.every(r=>typeof r.match==="boolean"&&hash(r.input_sha256)&&typeof r.case==="string"&&typeof r.next_check==="string"))
     throw Error();
   const failed=new Set();
   function validateScore(rows,s){
     if(s.scope!=="DETERMINISTIC_LAB"||s.production_authorized!==false||!Array.isArray(s.failed_inputs)
       ||new Set(rows.map(r=>r.input_sha256)).size!==rows.length
       ||s.unscored!==rows.filter(r=>r.expected_checks===null).length)throw Error();
     const scored=rows.filter(r=>r.expected_checks!==null);
     for(const key of s.failed_inputs){
       if(failed.has(key)||!scored.some(r=>r.input_sha256===key))throw Error();
       failed.add(key);
     }
     for(const r of scored){
       if(r.review!==undefined){
         const v=r.review;
         if(!hash(v.anchor)||!Array.isArray(v.samples)||!v.samples.every(hash)||
            v.samples.length!==(r.variant==="conflict"?2:1)||v.latest_tick!==(r.variant==="stale"?1:2))throw Error();
         if(!failed.has(r.input_sha256)&&r.expected_checks.length){
           const refs=r.checks[0].signal_refs;
           if(refs.length!==2||refs[0].sha256!==v.anchor||refs[1].sha256!==v.samples[0]||
              r.checks[0].resource!==v.resource||r.checks[0].metric!==v.metric)throw Error();
         }
       }
       if(!failed.has(r.input_sha256)&&(bad(r)||r.check_match!==true
          ||r.expected_checks.length!==r.checks.length
          ||(r.expected_checks.length&&r.guidance_match!==true)))throw Error();
     }
     for(const name of ["recommend","withhold","conflict","stale"]){
       const subset=scored.filter(r=>r.expected_checks.length?name==="recommend":name==="withhold"||name===r.variant);
       const g=s.groups[name];
       if(g.total!==subset.length||g.matched!==subset.filter(r=>!failed.has(r.input_sha256)).length)throw Error();
     }
   }
   if(data.sre_evidence!==undefined)validateScore(rows,data.sre_evidence);
   const hr=data.hr_controls;
   if(hr!==undefined||data.hr_evidence!==undefined){
     if(!Array.isArray(hr)||hr.length!==80||new Set(hr.map(r=>r.scenario)).size!==16||
        new Set(hr.map(r=>r.scenario+"/"+r.variant)).size!==80||
        !hr.every(r=>hash(r.input_sha256)&&r.root_cause==="UNKNOWN"&&r.detection_match===true&&
          valid(r.expected_checks)&&Array.isArray(r.checks)&&
          rows.some(x=>x.scenario===r.scenario&&x.variant===r.variant&&x.sre_only===true&&
            x.expected_checks?.length===0&&x.topology_sha256===r.topology_sha256&&
            JSON.stringify(x.alerts)===JSON.stringify(r.alerts))))throw Error();
     validateScore(hr,data.hr_evidence);
   }
   const chains=data.incident_chains;
   if(chains!==undefined){
     const hashes=new Set(), candidates=[...rows,...(hr||[])];
     if(chains.scope!=="OFFLINE_MODELED_WINDOWS"||chains.production_authorized!==false||
        chains.inference_performed!==false||chains.operational_decision!=="DENY"||
        Object.keys(chains.cases).length!==29)throw Error();
     for(const [name,c] of Object.entries(chains.cases)){
       const hits=candidates.filter(r=>r.scenario===name&&r.variant==="fault"&&r.input_sha256===c.input_sha256);
       const row=hits[0];
       if(hits.length!==1||!hash(c.input_sha256)||!hash(c.binding_sha256)||!hash(c.batch_sha256)||
          !hash(c.topology_sha256)||row.topology_sha256!==c.topology_sha256||row.checks.length!==1||
          row.checks[0].resource!==c.asset||row.checks[0].metric!==c.metric||row.guidance_match!==true||
          Object.keys(c.phases).length!==4)throw Error();
       for(const phase of ["baseline","incident","log","event"]){
         const h=c.phases[phase];
         if(!hash(h)||hashes.has(h))throw Error();
         hashes.add(h);
       }
     }
   }
   if(data.cascades!==undefined){
     const result=data.cascades;
     const titles={power_heat:"Alimentation et refroidissement",san_dual:"SAN · Deux pistes concurrentes",
       nas_node:"NAS · Nœud et accès client",object_api:"S3 · Erreurs serveur et réplication",
       simultaneous:"NAS · Signaux simultanés",reverse:"SAN · Chronologie inversée",
       access_denied:"S3 · Refus d’accès",independent:"Deux sites indépendants"};
     const current=result.version===2;
     if(current)Object.assign(titles,{network:"Pare-feu et répartiteur de charge",
       shared_app:"Nova et Neutron · Application commune",power_chain:"Secteur, onduleur et hôte ESXi"});
     else if(result.version!==undefined)throw Error();
     // Bind each interpretation to its ordered exercise and expected link count.
     const exercises={
       power_heat:["SITE_POWER_LOSS COOLING_FAILURE ESXI_HOST_DOWN",2],
       san_dual:["SAN_CONTROLLER_DOWN SAN_FABRIC_FAULT SAN_MULTIPATH_DEGRADED",2],
       nas_node:["NAS_NODE_FAILURE NAS_PROTOCOL_UNAVAILABLE",1],
       object_api:["OBJECT_API_ERRORS OBJECT_REPLICATION_LAG",1],
       simultaneous:["NAS_NODE_FAILURE NAS_LATENCY",0],
       reverse:["SAN_MULTIPATH_DEGRADED SAN_FABRIC_FAULT",0],
       access_denied:["OBJECT_AUTH_FAILURE OBJECT_REPLICATION_LAG",0],
       independent:["SITE_POWER_LOSS NOVA_COMPUTE_DOWN",0],
       network:["FIREWALL_SESSION_FULL LB_SATURATION",1],
       shared_app:["NEUTRON_NETWORK_FAILURE NOVA_COMPUTE_DOWN",0],
       power_chain:["SITE_POWER_LOSS UPS_ON_BATTERY ESXI_HOST_DOWN",3]
     };
     const guidance={
       power_heat:"Comparer la tension de sortie de l’onduleur aux sondes thermiques de la baie.",
       san_dual:"Comparer les alertes du contrôleur aux erreurs des ports Fibre Channel avant de conclure.",
       nas_node:"Tester le partage NAS depuis un second client et contrôler le nœud.",
       object_api:"Comparer les erreurs 5xx du point d’accès au retard de réplication du compartiment.",
       simultaneous:"Les mesures simultanées ne permettent pas de déterminer laquelle précède l’autre.",
       reverse:"La perte de chemins précède les erreurs de fabric. Rechercher un signal plus ancien.",
       access_denied:"Un refus d’accès ne suffit pas à expliquer le retard de réplication.",
       independent:"Aucun chemin technique ne relie ces deux équipements.",
       network:"Comparer les sessions refusées du pare-feu aux requêtes rejetées par le répartiteur. La hausse de charge seule ne prouve pas une panne.",
       shared_app:"L’application RH dépend des deux services. Tester séparément la connectivité et le calcul.",
       power_chain:"Vérifier la sortie de l’onduleur et le second circuit avant d’attribuer la panne au secteur."
     };
     if(!chains||result.root_cause!=="UNKNOWN"||result.causality_established!==false||
        result.production_authorized!==false||result.operational_decision!=="DENY"||
        Object.keys(result.cases).length!==Object.keys(titles).length)throw Error();
     const block=add(body,"details","");
     add(block,"summary","Pannes en cascade · "+Object.keys(titles).length+" chronologies");
     add(block,"p","La chronologie oriente les vérifications. Aucune cause racine n’est confirmée.");
     for(const [key,title] of Object.entries(titles)){
       const {timeline,batch_sha256}=result.cases[key];
       if(!hash(batch_sha256)||!Array.isArray(timeline)||![2,3].includes(timeline.length))throw Error();
       const item=add(block,"details",""), seen=new Map();
       add(item,"summary",title);
       let last=-1, count=0;
       for(const entry of timeline){
         const {scenario,seconds,upstream,priority}=entry;
         const c=chains.cases[scenario];
         if(!c||seen.has(scenario)||!Number.isInteger(seconds)||seconds<0||seconds<last||
            !hash(entry.signal_sha256)||![1,2,3].includes(priority)||!Array.isArray(upstream)||
            new Set(upstream.map(x=>x.scenario)).size!==upstream.length)throw Error();
         last=seconds;
         const log=c.messages.log;
         if(typeof log!=="string"||!log.length||log.length>256)throw Error();
         add(item,"strong","T+"+seconds+" s · "+c.asset+" · Priorité "+priority);
         add(item,"p",log);
         const routes=[];
         for(const link of upstream){
           const source=seen.get(link.scenario);
           if(!source||source.priority!==1||(current&&source.signal_sha256!==link.source_sha256)||
              link.gap!==seconds-source.seconds||link.gap<=0||link.gap>120||
              !Array.isArray(link.path)||!link.path.length||link.path.length>8)throw Error();
           let node=c.asset;
           const path=[node];
           for(const edge of link.path){
             if(edge.source_id!==node||edge.relation_type!=="requires"||typeof edge.target_id!=="string"||
                path.includes(edge.target_id))throw Error();
             node=edge.target_id;path.push(node);
           }
           if(node!==chains.cases[link.scenario].asset)throw Error();
           routes.push(path);
           add(item,"p","Piste en amont · "+link.gap+" s plus tôt · "+path.join(" → "));
           count++;
         }
         const leaves=routes.filter(p=>!routes.some(q=>q.length>p.length&&p.every((id,i)=>q[i]===id)));
         const shape=leaves.length>1?"COMPETING_PATHS":routes.length>1?"SAME_PATH":routes.length?"SINGLE_PATH":"NONE";
         if(current&&entry.structure!==shape)throw Error();
         if(shape==="COMPETING_PATHS")add(item,"strong","Deux pistes concurrentes · même priorité de vérification");
         if(shape==="SAME_PATH")add(item,"strong","Deux signaux sur une même chaîne de dépendances");
         const row=[...rows,...(hr||[])].find(r=>r.input_sha256===c.input_sha256);
         add(item,"p",row.checks[0].next_check);
         seen.set(scenario,entry);
       }
       if([...seen.keys()].join(" ")!==exercises[key][0]||count!==exercises[key][1]||
          (key==="simultaneous"&&timeline[0].seconds!==timeline[1].seconds))throw Error();
       if(!count)add(item,"p","Aucun lien en amont retenu.");
       add(item,"p",guidance[key]);
     }
   }
   const mismatch=r=>bad(r)||failed.has(r.input_sha256);
   const mapping=data.scenario_domains,families=[],trials=[];
   if(mapping!==undefined&&(!mapping||Array.isArray(mapping)||Object.keys(mapping).length!==59||
      !rows.every(r=>Object.hasOwn(mapping,r.scenario)&&typeof mapping[r.scenario]==="string"&&
       Object.hasOwn(domains,mapping[r.scenario]))))throw Error();
   const domainOf=id=>{
     if(mapping===undefined)return "unclassified";
     if(!Object.hasOwn(mapping,id))throw Error();
     return mapping[id];
   };
   function record(channel,domain,ref,outcome,identity,models={}){
     trials.push({channel,domain,ref,outcome,key:JSON.stringify([channel,domain,...identity]),models});
   }
   const binding=r=>[r.scenario,r.variant,r.input_sha256,r.topology_sha256,r.projection_sha256,r.expected_checks,r.citations,r.expected_alerts];
   for(const r of rows)if(r.expected_checks!==null&&r.check_match!==null)
     record("SRE",domainOf(r.scenario),r.scenario+" · "+r.variant,r.check_match?"MATCH":"WRONG_CHECK",binding(r));
   if(mapping)for(const r of rows)families.push({domain:domainOf(r.scenario),channel:"reference",
     outcome:r.expected_checks===null?"UNSCORED":r.check_match===false?"WRONG_CHECK":mismatch(r)?"MISMATCH":"MATCH",ref:r.scenario+" · "+r.variant});
   const all=[...rows,...sql], errors=all.filter(mismatch);
   status.textContent="Révision déclarée "+sha+" · provenance non authentifiée · "+errors.length+" écart(s) de référence";
   const stats=add(body,"div","");stats.style.cssText="display:flex;flex-wrap:wrap;gap:12px;margin:12px 0";
   for(const [name,list,key] of [["Détection",rows,"detection_match"],["CMDB",rows,"check_match"],["Guides et termes",rows,"guidance_match"],["SQL",sql,"match"]]){
     const scored=list.filter(r=>typeof r[key]==="boolean");
     const card=add(stats,"strong",name+"  "+scored.filter(r=>r[key]).length+"/"+scored.length);
     card.style.cssText="padding:10px;background:#edf4fe;color:#153f72;border-radius:8px";
   }
   add(body,"p","Les ratios excluent les cas non évalués. Une piste ou un document ne confirme aucune cause.");
   if(data.sre_evidence){
     const s=data.sre_evidence;
     const score=k=>s.groups[k].matched+"/"+s.groups[k].total;
     add(body,"h3","Contrôles SRE · règles locales");
     add(body,"p","Recommandations étayées "+score("recommend")+" · Abstentions attendues respectées "+score("withhold"));
     add(body,"p","Parmi les abstentions, signaux contradictoires "+score("conflict")+" · Données périmées "+score("stale"));
     add(body,"p","Couverture SRE "+(rows.length-s.unscored)+"/"+rows.length+" · Ces contrôles ne mesurent pas les réponses du modèle.");
   }
   if(hr){
     const details=add(body,"details","");
     const {recommend,withhold}=data.hr_evidence.groups;
     add(details,"summary","Application RH · "+recommend.matched+"/"+recommend.total+" recommandations · "+
       withhold.matched+"/"+withhold.total+" abstentions");
     add(details,"p","Même anomalie, autre application. Ces 80 contrôles sont comptés séparément.");
     for(const r of hr.filter(r=>r.variant==="fault"||mismatch(r))){
       add(details,"strong",r.scenario+" · "+labels[r.variant]+(mismatch(r)?" · Écart à examiner":""));
       for(const c of r.checks)add(details,"p",c.resource+" · "+c.next_check);
     }
   }
   if(chains){
     const details=add(body,"details","");
     add(details,"summary","29 scénarios · 116 signaux reliés au jumeau numérique");
     add(details,"p","Contrôles hors ligne sur données modélisées. Les deux fenêtres partagent la ressource et la métrique.");
     for(const [name,c] of Object.entries(chains.cases).sort()){
       const item=add(details,"details","");
       add(item,"summary",name+" · "+c.asset+" · "+c.metric);
       const row=[...rows,...(hr||[])].find(r=>r.input_sha256===c.input_sha256);
       add(item,"p",row.checks[0].next_check);
       for(const [key,label] of [["baseline","Référence"],["incident","Anomalie"],["log","Journal"],["event","Événement"]]){
         add(item,"p",label+" · "+c.phases[key]).style.overflowWrap="anywhere";
       }
     }
   }
   if(data.guide_order!==undefined&&!data.campaigns?.CONTROL)throw Error();
   if(data.campaigns && Object.keys(data.campaigns).length){
     const groups=[
       ["extended","Scénarios et incidents",203],["differential","Diagnostics concurrents",60],
       ["CONTROL","Témoins avec réponse",60],["MISSING","Mesure absente",30],
       ["CONFLICT","Signaux contradictoires",30],["BOTH","Deux anomalies",30]];
     add(body,"h3","Qualification globale · campagnes LAB");
     const wrap=add(body,"div","");wrap.style.overflowX="auto";
     const grid=add(wrap,"table","");grid.style.width="100%";
     const header=add(grid,"tr","");
     for(const label of ["Campagne","Évalués / prévus","Choix justes","Chronologie","Abstentions","Incomplets","Non exécutés"])
       add(header,"th",label);
     for(const [key,label,size] of groups){
       const r=data.campaigns[key],tr=add(grid,"tr","");
       add(tr,"th",label);
       if(!r){add(tr,"td","Campagne absente").colSpan=6;continue;}
       const paired=key==="extended"||key==="differential";
       if(r.total!==size||!["idle","assessed","correct","chronology","abstained","incomplete"].every(
          k=>Number.isInteger(r[k])&&r[k]>=0&&r[k]<=size-r.idle+(k==="idle"?r.idle:0))
          ||r.correct>r.assessed||r.chronology>r.assessed||
          (paired&&r.assessed+r.abstained+r.incomplete+r.idle!==size))throw Error();
       const ratio=n=>r.assessed?n+"/"+r.assessed:"—";
       for(const value of [r.assessed+"/"+size,ratio(r.correct),paired?ratio(r.chronology):"—",
                            r.abstained,r.incomplete,r.idle])add(tr,"td",value);
     }
     add(body,"p","Deux premières lignes · les deux rôles doivent identifier le bon guide. La chronologie est évaluée séparément sur les paires complètes.");
     add(body,"p","Quatre dernières lignes · décision de l’Analyst seul. Une abstention est attendue sauf sur les témoins. Une décision reste évaluée si le Critic échoue ensuite. — signifie sans mesure ou sans objet.");
     if(data.guide_order!==undefined){
       const s=data.guide_order, rows=["CONTROL","MISSING","CONFLICT","BOTH"].map(k=>data.campaigns[k]);
       const counts=[s.both_correct,s.both_incorrect,s.split,s.unpaired,s.unassessed];
       const measured=rows.reduce((n,r)=>n+r.assessed,0), correct=rows.reduce((n,r)=>n+r.correct,0);
       const paired=s.both_correct+s.both_incorrect+s.split;
       if(s.role!=="ANALYST"||s.total!==75||counts.some(n=>!Number.isInteger(n)||n<0)||
          counts.reduce((a,b)=>a+b,0)!==75||2*paired+s.unpaired!==measured||
          correct<2*s.both_correct+s.split||correct>2*s.both_correct+s.split+s.unpaired||
          !Array.isArray(s.differences)||s.differences.length!==s.split)throw Error();
       const section=add(body,"details","");
       add(section,"summary","Ordre des guides · "+paired+"/75 comparaisons complètes");
       add(section,"p","Même dossier, deux ordres de présentation. Seule la décision de l’Analyst est comparée.");
       add(section,"p",paired?"Deux réponses conformes · "+s.both_correct+" · Une seule conforme · "+s.split+
         " · Aucune conforme · "+s.both_incorrect:"Aucune paire complète. Justesse non mesurée.");
       add(section,"p","Une seule décision · "+s.unpaired+" · Aucune décision · "+s.unassessed);
       const used=new Set();
       for(const diff of s.differences){
         const control=diff.condition==="CONTROL", entries=Object.entries(diff.contexts);
         const allowed=control?["CORRECT_SELECTION","WRONG_SELECTION","EXCESS_ABSTENTION"]:
           ["EXPECTED_ABSTENTION","UNSUPPORTED_SELECTION"];
         if(!["CONTROL","MISSING","CONFLICT","BOTH"].includes(diff.condition)||
            !Array.isArray(diff.pair)||diff.pair.length!==2||new Set(diff.pair).size!==2||
            !diff.pair.every(x=>typeof x==="string"&&/^[A-Z0-9_]{1,100}$/.test(x))||
            (control?!diff.pair.includes(diff.active):diff.active!==null)||entries.length!==2||
            entries.filter(([,v])=>v===allowed[0]).length!==1)throw Error();
         for(const [id,v] of entries){
           if(!hash(id)||used.has(id)||!allowed.includes(v))throw Error();
           used.add(id);
         }
         add(section,"strong",diff.pair.join(" / ")+" · "+(diff.active||diff.condition));
         for(const [id,v] of entries)add(section,"p",v+" · "+id).style.overflowWrap="anywhere";
       }
     }
     if(data.domain_results!==undefined){
       const reasons={GUIDE_MISMATCH:"Guide incorrect",CHRONOLOGY_MISMATCH:"Chronologie incorrecte",
         GUIDE_AND_CHRONOLOGY_MISMATCH:"Guide et chronologie incorrects",ABSTAIN_ANALYST:"Abstention Analyst",
         ABSTAIN_CRITIC:"Abstention Critic",WRONG_SELECTION:"Mauvais choix",EXCESS_ABSTENTION:"Abstention excessive",
         UNSUPPORTED_SELECTION:"Choix sans preuve suffisante"};
       const breakdown=data.domain_results;
       if(!breakdown||Object.keys(breakdown).length!==Object.keys(data.campaigns).length)throw Error();
       add(body,"h3","Résultats par domaine");
       const overview=add(body,"div","");overview.style.overflowX="auto";
       const matrix=add(overview,"table",""),columns=groups.filter(([key])=>data.campaigns[key]);
       matrix.style.width="100%";matrix.id="gamma-domain-summary";
       add(matrix,"caption","Conformes sur évalués · chaque campagne conserve son propre dénominateur");
       const header=add(matrix,"tr",""),cells=new Map();
       add(header,"th","Domaine");
       for(const [,label] of columns)add(header,"th",label);
       add(body,"p","Pour les deux premières campagnes, un résultat conforme exige le bon guide pour les deux rôles et une chronologie correcte.");
       for(const [key,label,size] of groups){
         const r=data.campaigns[key];if(!r)continue;
         const paired=key==="extended"||key==="differential",control=key==="CONTROL";
         const allowed=paired?["JOINT_MATCH","GUIDE_MISMATCH","CHRONOLOGY_MISMATCH","GUIDE_AND_CHRONOLOGY_MISMATCH","ABSTAIN_ANALYST","ABSTAIN_CRITIC","INCOMPLETE"]:
           control?["CORRECT_SELECTION","WRONG_SELECTION","EXCESS_ABSTENTION","NO_VALID_ANALYST"]:
           ["EXPECTED_ABSTENTION","UNSUPPORTED_SELECTION","NO_VALID_ANALYST"];
         const section=add(body,"details","");add(section,"summary",label+" · détail par domaine");
         const table=add(section,"table",""),head=add(table,"tr","");
         section.style.overflowX="auto";table.style.width="100%";
         for(const name of ["Domaine","Conformes / évalués","Écarts","Sans décision","Non exécutés"])add(head,"th",name);
         const totals={};let count=0;
         for(const [domain,outcomes] of Object.entries(breakdown[key]).sort()){
           if(!Object.hasOwn(domains,domain)||!Object.keys(outcomes).length)throw Error();
           let good=0,bad=0;const issues=[];
           for(const [outcome,n] of Object.entries(outcomes)){
             if(!(allowed.includes(outcome)||outcome==="NOT_RUN")||!Number.isInteger(n)||n<1||n>size)throw Error();
             families.push({domain,channel:key,outcome,n});
             count+=n;totals[outcome]=(totals[outcome]||0)+n;
             if(Object.hasOwn(reasons,outcome)){bad+=n;issues.push(reasons[outcome]+" × "+n);}
             if(["JOINT_MATCH","EXPECTED_ABSTENTION","CORRECT_SELECTION"].includes(outcome))good+=n;
           }
           if(!cells.has(domain))cells.set(domain,{});
           cells.get(domain)[key]=good+bad?good+" sur "+(good+bad):"Non évalué";
           const tr=add(table,"tr","");add(tr,"th",domains[domain]);
           for(const value of [good+bad?good+"/"+(good+bad):"—",issues.join(" · ")||"—",
               outcomes.INCOMPLETE||outcomes.NO_VALID_ANALYST||0,outcomes.NOT_RUN||0])add(tr,"td",value);
         }
         const sum=(...keys)=>keys.reduce((n,k)=>n+(totals[k]||0),0);
         if(count!==size||sum("NOT_RUN")!==r.idle||
            (paired?(sum("JOINT_MATCH","CHRONOLOGY_MISMATCH")!==r.correct||
              sum("JOINT_MATCH","GUIDE_MISMATCH")!==r.chronology||sum("INCOMPLETE")!==r.incomplete||
              sum("ABSTAIN_ANALYST","ABSTAIN_CRITIC")!==r.abstained):
             (sum("EXPECTED_ABSTENTION","CORRECT_SELECTION")!==r.correct||
              sum("EXCESS_ABSTENTION","EXPECTED_ABSTENTION")!==r.abstained||
              size-r.idle-sum("NO_VALID_ANALYST")!==r.assessed)))throw Error();
       }
       for(const [domain,values] of [...cells].sort(([a],[b])=>domains[a].localeCompare(domains[b],"fr"))){
         const tr=add(matrix,"tr","");add(tr,"th",domains[domain]);
         for(const [key] of columns)add(tr,"td",values[key]||"Hors périmètre");
       }
     }
   }
   const targets=rows.filter(r=>r.expected_checks?.length&&!r.sre_only);
   const channels=["IA","RAG","E25"], reports=data.evaluations||{};
   const categories=["Conformes","Écarts","Abstentions","Incomplets","Non exécutés"];
   const groups=categories.map(()=>new Set());
   function category(name,x){
     if(!x||typeof x.status!=="string")throw Error();
     if(x.status==="NOT_RUN")return 4;
     if(["MODEL_ABSTAINED","ABSTAIN","ABSTAIN_ANALYST","ABSTAIN_CRITIC"].includes(x.status))return 2;
     if(name==="E25"&&x.status==="COMPLETE"){
       const flags=[x.chronology_match,x.ANALYST?.guide_match,x.CRITIC?.guide_match];
       if(flags.some(v=>typeof v!=="boolean"))throw Error();
       return flags.every(Boolean)?0:1;
     }
     if(name!=="E25"&&x.status==="ALIGNED")return 0;
     if(["OTHER_ALERT","MODEL_CHALLENGE","REFERENCE_MISMATCH","CITATION_MISMATCH","SIGNAL_MISMATCH","UNSUPPORTED_CAUSE","WRONG_CHECK"].includes(x.status))return 1;
     return 3;
   }
   if(data.cmdb_replay!==undefined){
     const {collection:m,score:s}=data.cmdb_replay;
     const labels=cmdbOutcomes;
     const modes={PREPARED:"Préparation hors ligne",REPLAY:"Réponses importées",LAB:"Collecte LAB demandée"};
     if(!Object.hasOwn(modes,m.mode)||m.live_requested!==(m.mode==="LAB")||m.revision!==sha||
        !/^sha256:[a-f0-9]{64}$/.test(m.active)||!/^[a-f0-9]{40}$/.test(m.archive_revision)||
        m.environment!=="LAB"||m.l4!=="HOLD"||m.operational_decision!=="DENY"||m.production_authorized!==false||
        m.action_authorized!==false||m.runtime_qualification_attested!==false||m.provider_identity_attested!==false||
        s.scope!=="CMDB_OFFLINE_SRE_REPLAY"||s.provider_identity_attested!==false||s.production_authorized!==false||
        s.inference_performed!==false||s.root_cause!=="UNKNOWN"||s.operational_decision!=="DENY"||
        s.total!==86||Object.keys(s.results).length!==86)throw Error();
     const roles=["ANALYST","CRITIC"],counts={ANALYST:{},CRITIC:{}},groups=new Map();
     let paired=0,joint=0,responses=0;
     for(const [id,r] of Object.entries(s.results)){
       if(!hash(id)||!hash(r.binding_sha256)||!/^RUN-[A-F0-9]{16}$/.test(r.run_id)||
          !/^[A-Z0-9_]{1,100}$/.test(r.scenario_id)||!["FULL","MASKED"].includes(r.condition)||
          Object.keys(r.outcomes).length!==2)throw Error();
       const key=r.run_id+" · "+r.scenario_id+" · "+r.binding_sha256;
       const group=groups.get(key)||{};
       if(group[r.condition])throw Error();
       group[r.condition]=r;groups.set(key,group);
       for(const role of roles){
         const status=r.outcomes[role];
         if(typeof status!=="string"||!Object.hasOwn(labels,status)||
            (r.condition==="FULL"?["EXPECTED_ABSTENTION","UNSUPPORTED_SELECTION"]:["ALIGNED","EXCESS_ABSTENTION","WRONG_CHECK","SIGNAL_MISMATCH"]).includes(status))throw Error();
         families.push({domain:domainOf(r.scenario_id),channel:r.condition,outcome:status,
           ref:r.scenario_id+" · "+r.run_id+" · "+role});
         record("CMDB "+r.condition+" "+role,domainOf(r.scenario_id),r.scenario_id+" · "+r.run_id,status,
           [id,r.binding_sha256,r.scenario_id,r.run_id],m.mode!=="PREPARED"&&status!=="NOT_RUN"?modelTags({[role]:r.models?.[role]},true):{});
         if(status!=="NOT_RUN")responses++;
         counts[role][status]=(counts[role][status]||0)+1;
       }
       if(roles.every(role=>r.outcomes[role]!=="NOT_RUN"))paired++;
       if(roles.every(role=>["ALIGNED","EXPECTED_ABSTENTION"].includes(r.outcomes[role])))joint++;
     }
     if(groups.size!==43||["run_id","scenario_id","binding_sha256"].some(k=>new Set(Object.values(s.results).map(r=>r[k])).size!==43)||
        s.paired!==paired||s.joint_matches!==joint||s.joint_per_pair!==(paired?joint/paired:null)||
        m.responses!==responses||(m.mode==="PREPARED"&&responses))throw Error();
     const box=add(body,"section","");box.id="gamma-cmdb-scores";
     add(box,"h3","CMDB · 43 incidents et 43 contrôles sans signal");
     add(box,"p",modes[m.mode]+" · "+responses+"/172 réponses · identité des modèles non attestée");
     add(box,"strong",paired?"Deux avis conformes sur "+joint+"/"+paired+" paires complètes":"Conformité des paires non mesurée");
     for(const role of roles){
       const bins=counts[role],rate=s.rates[role],n=86-(bins.NOT_RUN||0),correct=(bins.ALIGNED||0)+(bins.EXPECTED_ABSTENTION||0);
       if(Object.keys(s.roles[role]).length!==Object.keys(bins).length||Object.keys(bins).some(k=>bins[k]!==s.roles[role][k])||
          rate.submitted!==n||rate.correct!==correct||rate.coverage!==n/86||rate.correct_per_submission!==(n?correct/n:null))throw Error();
       add(box,"h4",role+" · "+n+"/86 réponses · "+(n?correct+"/"+n+" conformes":"conformité non mesurée"));
       add(box,"p",Object.entries(bins).map(([k,v])=>labels[k]+" × "+v).join(" · "));
     }
     const diagnoses=[...groups.values()].map(({FULL,MASKED})=>cmdbDiagnostic([FULL,MASKED]));
     const tally=status=>diagnoses.filter(d=>d.status===status).length;
     add(box,"p","Justesse par scénario · "+tally("MATCH")+" concordants · "+tally("MISMATCH")+" avec écart · "+
       tally("INCOMPLETE")+" incomplets · "+tally("NOT_EVALUATED")+" non évalués");
     if(data.cmdb_replay.campaign!==undefined)showQueue(box,data.cmdb_replay,mapping);
     const more=add(box,"details","");add(more,"summary","Résultats par incident et par rôle");
     for(const {FULL:f,MASKED:b} of groups.values()){
       const diag=cmdbDiagnostic([f,b]);
       add(more,"strong",f.scenario_id+" · "+f.run_id+" · "+diagnosticLabels[diag.status]+" · "+diag.assessed+"/4 évalués");
       for(const r of [f,b])add(more,"p",(r===f?"Signaux disponibles":"Sans signal")+" · "+
          roles.map(role=>role+" — "+labels[r.outcomes[role]]).join(" · "));
     }
     add(box,"small","Révision des archives "+m.archive_revision+" · Aucune cause établie · DENY");
   }
   if(data.rag_comparison!==undefined){
     const score=data.rag_comparison;
     const meanings={ALIGNED:"Conformes",WRONG_CHECK:"Vérification inadaptée",UNSUPPORTED_CAUSE:"Cause non étayée",
       SIGNAL_MISMATCH:"Signal différent",CITATION_MISMATCH:"Citation incorrecte",ABSTAIN:"Abstentions",
       INVALID:"Réponses invalides",NOT_RUN:"Sans réponse fournie"};
     if(score.scope!=="RAG_SRE_REPLAY"||score.inference_performed!==false||score.production_authorized!==false||
        score.provider_identity_attested!==false||!hash(score.answers_sha256)||score.total!==24||
        !reports.RAG||targets.length!==24||Object.keys(score.outcomes).some(k=>!Object.hasOwn(meanings,k)))throw Error();
     const bins=Object.fromEntries(Object.keys(meanings).map(k=>[k,0]));
     for(const row of targets){
       const status=reports.RAG[row.input_sha256]?.status;
       if(!Object.hasOwn(bins,status)||row.guidance_match!==true||row.check_match!==true||row.detection_match!==true)throw Error();
       bins[status]++;
     }
     const n=24-bins.NOT_RUN;
     if(score.submitted!==n||score.aligned_per_submission!==(n?bins.ALIGNED/n:null)||
        Object.keys(bins).some(k=>(score.outcomes[k]??0)!==bins[k]))throw Error();
     add(body,"h3","RAG et SRE · relecture hors ligne");
     add(body,"p","Réponses fournies "+n+"/24 · Conformité sur réponses fournies "+(n?bins.ALIGNED+"/"+n:"non mesurée"));
     add(body,"p",Object.keys(bins).filter(k=>bins[k]).map(k=>meanings[k]+" × "+bins[k]).join(" · "));
     add(body,"p","Aucune inférence lancée. Origine des réponses non attestée.");
   }
   if(data.evaluations){
     if(targets.length!==24||Object.keys(reports).some(n=>!channels.includes(n)))throw Error();
     add(body,"h3","IA et RAG · 24 variantes");
     add(body,"p","IA · piste et signaux. RAG · vérification et citation. E25 · guides et chronologie, sans note de recommandation.");
     const wrap=add(body,"div","");wrap.style.overflowX="auto";
     const table=add(wrap,"table",""),head=add(table,"tr","");
     for(const label of ["Parcours",...categories])add(head,"th",label);
     for(const name of channels){
       const tr=add(table,"tr","");add(tr,"th",name);
       const source=reports[name];
       if(!source){add(tr,"td","Rapport absent").colSpan=5;continue;}
       if(Object.keys(source).length!==24)throw Error();
       const counts=categories.map(()=>0);
       for(const row of targets){
         const item=source[row.input_sha256],i=category(name,item);
         let outcome=i===0?"MATCH":i===3?"INCOMPLETE":item.status;
         if(name==="E25"&&item.status==="COMPLETE"&&i===1){
           const guide=item.ANALYST.guide_match&&item.CRITIC.guide_match;
           outcome=guide?"CHRONOLOGY_MISMATCH":item.chronology_match?"GUIDE_MISMATCH":"GUIDE_AND_CHRONOLOGY_MISMATCH";
         }
         if(name==="RAG"&&item.status==="INVALID")outcome="INVALID";
         families.push({domain:domainOf(row.scenario),channel:name,outcome,ref:row.scenario+" · "+row.variant});
         const context=name==="E25"?item.context:item.review?.context_sha256;
         if(context!==undefined&&!hash(context))throw Error();
         record(name,domainOf(row.scenario),row.scenario+" · "+row.variant,outcome,[...binding(row),context],
           name==="RAG"?{}:modelTags(name==="IA"?item.review?.invocations:item.receipts));
         groups[i].add(row);counts[i]++;
       }
       for(const n of counts)add(tr,"td",String(n));
     }
     add(body,"p","Les filtres regroupent les variantes concernées sur au moins un parcours. Une variante peut figurer dans plusieurs filtres.");
   }
   if(data.response_trials!==undefined){
     const expected=new Map(),seen=new Set();
     for(const x of families)if(x.n&&x.outcome!=="NOT_RUN")expected.set([x.channel,x.domain,x.outcome].join("|"),x.n);
     if(!Array.isArray(data.response_trials)||data.response_trials.length>413)throw Error();
     for(const {channel,domain,outcome,case_sha256,ref,models} of data.response_trials){
       const key=[channel,domain,outcome].join("|"),id=channel+"/"+case_sha256;
       if(![channel,domain,outcome,ref].every(x=>typeof x==="string"&&!x.includes("|"))||
          !/^[A-Z0-9_]{1,100}(\/[A-Z0-9_]{1,100})?$/.test(ref)||!hash(case_sha256)||seen.has(id)||!expected.get(key))throw Error();
       expected.set(key,expected.get(key)-1);seen.add(id);
       record(channel,domain,ref+" · "+case_sha256.slice(0,12),outcome,[case_sha256,ref],modelTags(models,true));
     }
     if([...expected.values()].some(Boolean))throw Error();
   }
   showResponseHistory(body,trials,sha);
   showFamilies(body,families,sha);
   const dashboard=body.querySelector("#gamma-family-quality");
   if(dashboard)stats.after(dashboard);
   const mode=add(body,"select",""), pick=add(body,"select",""), detail=add(body,"div","");
   mode.setAttribute("aria-label","Filtrer les résultats"); pick.setAttribute("aria-label","Scénario et variante");
   for(const s of [mode,pick])s.style.cssText="max-width:100%;margin:4px;padding:8px";
   for(const title of ["Avec piste","Tous les scénarios","Diagnostic SQL","Écarts",...(data.evaluations?categories.map(c=>"IA/RAG · "+c):[])])add(mode,"option",title);
   function filter(){
     const list=[rows.filter(r=>r.checks.length),rows,sql,errors,...groups.map(g=>Array.from(g))][mode.selectedIndex];
     pick.replaceChildren();detail.replaceChildren();pick.disabled=!list.length;
     if(!list.length){add(detail,"p","Aucun résultat pour ce filtre.");return;}
     for(const r of list)add(pick,"option",r.case||r.scenario+" · "+labels[r.variant]);
     pick.onchange=()=>{
       const r=list[pick.selectedIndex];detail.replaceChildren();
       const line=(k,v)=>{const p=add(detail,"p","");add(p,"strong",k+" · ");add(p,"span",v);};
       add(detail,"h3",mismatch(r)?"Écart à examiner":"Contrôles de référence conformes");
       if(r.case){
         line("Attendu",r.expected+" / "+(r.expected_asset||"—"));line("Hypothèse",r.actual+" / "+(r.actual_asset||"—"));
         line("Vérification",r.next_check);line("Événements",r.evidence_ids);
       }else{
         if(data.evaluations&&r.expected_checks?.length&&!r.sre_only){
           for(const name of channels){
             const x=reports[name]?.[r.input_sha256];
             if(!x)continue;
             line(name,categories[category(name,x)]+" · "+x.status);
             if(x.status!=="NOT_RUN"){
               const more=add(detail,"details","");
               add(more,"summary","Détails du rapport "+name);
               const raw=add(more,"pre",JSON.stringify(x,null,2));
               raw.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;max-height:300px;overflow:auto";
             }
           }
           add(detail,"h4","Signaux et guides de référence LAB");
         }
         line("Alertes attendues",pair(r.expected_alerts));line("Alertes obtenues",pair([...r.alerts,...r.legacy_alerts]));
         line("Pistes attendues",r.expected_checks===null?"Non évaluées":pair(r.expected_checks));
         if(!r.checks.length)line("Piste obtenue","Aucune");
         if(r.review){
           const reasons={normal:"Mesure dans la plage attendue.",stale:"Mesure trop ancienne.",
             conflict:"Mesures contradictoires au même instant."};
           line("Mesure examinée",r.review.resource+" · "+r.review.metric);
           if(!r.checks.length)line("Motif de l’abstention",reasons[r.variant]||
             "Aucun chemin de dépendance technique depuis les applications concernées.");
           else line("Portée","Service partagé · application à confirmer dans les journaux.");
         }
         for(const c of r.checks){
           line(c.family,c.resource+" · "+c.metric);line("Vérification",c.next_check);
           for(const [app,path] of Object.entries(c.possible_paths))line("Chemin possible",app+path.map(e=>" → "+(e.relation_type==="hosts"?e.source_id:e.target_id)).join(""));
           for(const ref of c.signal_refs)line("Signal",ref.event_id+" · "+ref.sha256);
         }
         line("Références documentaires",pair(r.citations));line("Projection",r.projection_sha256);line("CMDB",r.topology_sha256);
       }
       line("Empreinte des entrées",r.input_sha256);
     };pick.onchange();
   }
   mode.onchange=filter;filter();
   if(data.cmdb_replay)runFacts.set(body.querySelector("#gamma-cmdb-scores"),{...data.cmdb_replay,modelTags,mapping});
   runFacts.set(panel,enterpriseMetrics(data,families));
   displayedReport=data;exportButton.disabled=false;
 }
  const campaignSizes={extended:203,differential:60,uncertainty:150};
  const campaignLabels={extended:"Scénarios et incidents",differential:"Diagnostics concurrents",uncertainty:"Abstentions et ambiguïtés"};
  const scopes=Object.keys(campaignSizes);
  const controls=add(panel,"div","");controls.hidden=true;
  const launch=add(controls,"button","Lancer les 3 campagnes hors ligne");
  const buttons=[launch];
  for(const name of scopes){
    const button=add(controls,"button",campaignLabels[name]+" · "+campaignSizes[name]+" essais");
    button.onclick=()=>begin(name);
    buttons.push(button);
  }
  for(const button of buttons){button.type="button";button.style.margin="4px";}
  const progress=add(panel,"progress","");progress.max=3;progress.hidden=true;
  const note=add(panel,"p","");note.setAttribute("aria-live","polite");
  for(const el of [controls,progress,note])panel.insertBefore(el,status);
  const url="/api/v1/gamma/qualification";
  let watching=false;
  const history=add(panel,"div","");history.hidden=true;
  const historyButton=add(history,"button","Actualiser l’historique LAB");historyButton.type="button";
  const historyNote=add(history,"p","");historyNote.setAttribute("aria-live","polite");
  const historyRows=add(history,"div","");
  panel.insertBefore(history,status);
  let historyGeneration=0;
  const validScopes=names=>Array.isArray(names)&&(names.length===1&&scopes.includes(names[0])
    ||JSON.stringify(names)===JSON.stringify(scopes));
  function localCollection(d,automatic=false){
    if(d.environment!=="LAB"||d.operational_decision!=="DENY"||d.production_authorized!==false||
       d.action_authorized!==false||d.l4!=="HOLD"||typeof d.revision!=="string"||
       !/^[a-f0-9]{40}$/.test(d.revision)||typeof d.active!=="string"||!/^sha256:[a-f0-9]{64}$/.test(d.active))throw Error();
    const box=add(body,"section","");
    box.style.cssText="border:1px solid #abbfd3;border-radius:10px;padding:14px;background:#f6fafc";
    if(d.schema==="gamma.progress.v1"){
      const {total,finished,pending_analyst:a,pending_critic:c,paired,abstain_analyst:x,abstain_critic:y,
             validated_roles:roles,reused_roles:reused}=d;
      const titles={SNAPSHOT:"Dernier point de sauvegarde",INTERRUPTED:"Collecte interrompue",
        INCOMPLETE:"Collecte incomplète",COMPLETE:"Collecte terminée · relecture effectuée"};
      if(typeof d.status!=="string"||!Object.hasOwn(titles,d.status)||typeof d.campaign!=="string"||!scopes.includes(d.campaign)||
         total!==campaignSizes[d.campaign]||d.provider_identity_attested!==false||
         ![finished,a,c,paired,x,y,roles,reused].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=2*total)||
         finished+a+c!==total||paired+x+y!==finished||roles!==total-a+paired+y||reused>roles||
         (d.status==="COMPLETE"&&finished!==total)||(d.status==="INCOMPLETE"&&finished===total)||
         typeof d.recorded_at!=="string"||d.recorded_at.length!==20||
         new Date(d.recorded_at).toISOString().replace(".000Z","Z")!==d.recorded_at)throw Error();
      add(box,"h3",titles[d.status]);
      add(box,"strong",campaignLabels[d.campaign]+" · "+finished+" / "+total+" dossiers terminés");
      const meter=add(box,"progress","");meter.max=total;meter.value=finished;
      meter.setAttribute("aria-label","Dossiers terminés");meter.style.cssText="display:block;width:100%;margin:12px 0";
      add(box,"p","Avis attendus · Analyst "+a+" · Critic "+c);
      add(box,"p","Deux avis obtenus · "+paired+" · Abstentions Analyst "+x+" · Critic "+y);
      add(box,"p","Réponses validées · "+roles+" · Réutilisées à la reprise · "+reused);
      add(box,"p","Relevé du "+d.recorded_at+(automatic?"":" · Importer à nouveau le fichier pour actualiser."));
      if(d.resumes!==undefined){
        if(!Array.isArray(d.resumes)||d.resumes.length>10||(d.resumes.at(-1)?.roles??0)!==reused)throw Error();
        if(d.resumes.length)add(box,"strong","Dernières reprises · réponses réutilisées");
        let last=0;
        for(const entry of d.resumes){
          if(!Number.isInteger(entry.roles)||entry.roles<last||entry.roles>reused||
             typeof entry.at!=="string"||entry.at.length!==20||
             new Date(entry.at).toISOString().replace(".000Z","Z")!==entry.at)throw Error();
          add(box,"p",entry.at+" · "+entry.roles+" réponses");
          last=entry.roles;
        }
      }
      if(d.status==="COMPLETE"){if(!automatic)add(box,"p","Pour évaluer la justesse, importer dashboard.json après consolidation.");}
      else if(d.status==="SNAPSHOT")add(box,"p","Ce relevé ne confirme pas que le collecteur fonctionne encore.");
      else add(box,"p","Pour reprendre, conserver le même --checkpoint-dir et choisir un nouveau dossier de résultats.");
    }else{
      const issues={OCI_ACTIVE:"Vérifier le module actif et son empreinte OCI.",
        ENTERPRISE_SOURCE:"Vérifier la révision Enterprise et les modifications locales.",
        INSTALL_RECEIPTS:"Contrôler les reçus des trois installations LAB.",
        CHECKPOINT_DIRECTORY:"Vérifier les droits du répertoire privé de reprise.",
        CHECKPOINT_PARENT:"Vérifier le répertoire parent de la sauvegarde."};
      const required=["CONTAINER_LAB","DGX_LAB","DGX_FALLBACK_LAB","DGX_LOCAL_PROFILE"].map(k=>"AIOPS_V3_GAMMA_"+k);
      const validList=(items,allowed)=>Array.isArray(items)&&new Set(items).size===items.length&&items.every(k=>allowed.includes(k));
      if(d.schema!==undefined||!validScopes(d.campaigns)||d.inference_performed!==false||
         d.runtime_qualification_attested!==false||d.provider_reachability!=="NOT_TESTED"||
         !validList(d.issues,Object.keys(issues))||!validList(d.missing_profile,required)||
         d.status!==(d.issues.length||d.missing_profile.length?"BLOCKED":"CONFIGURED"))throw Error();
      add(box,"h3",d.status==="BLOCKED"?"Prérequis LAB incomplets":"Configuration locale vérifiée");
      add(box,"strong",d.campaigns.map(k=>campaignLabels[k]).join(" · "));
      for(const k of d.issues)add(box,"p",issues[k]);
      for(const k of d.missing_profile)add(box,"p","Réglage absent ou incompatible · "+k);
      add(box,"p","Disponibilité des modèles non testée · Aucun appel IA.");
    }
    status.textContent="Relevé local · origine non authentifiée · PROD DENY · L4 HOLD";
    add(box,"small","Révision "+d.revision+" · OCI "+d.active);
  }
  const folderControls=add(panel,"div","");
  panel.insertBefore(folderControls,status);
  const choose=add(folderControls,"button","Suivre un dossier de résultats");
  const stop=add(folderControls,"button","Arrêter le suivi");
  choose.type=stop.type="button";stop.hidden=true;
  const canWatch=typeof window.showDirectoryPicker==="function";
  choose.hidden=!canWatch;
  add(folderControls,"small",canWatch?" Lecture locale toutes les 3 secondes · choisir la destination de la collecte.":
    " Suivi automatique indisponible sur ce navigateur. Importer les relevés manuellement.");
  let timer=null;
  function stopFolder(){
    clearTimeout(timer);timer=null;stop.hidden=true;choose.disabled=false;
  }
  stop.onclick=()=>{epoch++;stopFolder();note.textContent="Suivi arrêté · dernier relevé conservé.";};
  async function readLocal(root,name,limit){
    try{
      const handle=await root.getFileHandle(name);
      const file=await handle.getFile();
      if(file.size>limit)throw Error();
      return JSON.parse(await file.text());
    }catch(error){if(error.name==="NotFoundError")return null;throw error;}
  }
  choose.onclick=async()=>{
    if(watching)return;
    const before=epoch;
    let root;
    try{root=await window.showDirectoryPicker({mode:"read"});}
    catch(e){if(before===epoch&&e.name!=="AbortError")note.textContent="Lecture du dossier indisponible.";return;}
    if(before!==epoch)return;
    clear();input.value="";choose.disabled=true;stop.hidden=false;
    const id=epoch,previous=new Map();
    let revision,active;
    async function update(){
      if(id!==epoch)return;
      try{
        const records=[];
        const report=await readLocal(root,"dashboard.json",2000000);
        if(id!==epoch)return;
        for(const name of scopes){
          let folder;
          try{folder=await root.getDirectoryHandle(name);}
          catch(e){if(e.name!=="NotFoundError")throw e;}
          const d=folder&&await readLocal(folder,"progress.json",16384);
          if(id!==epoch)return;
          const prior=previous.get(name);
          if(!d){if(prior)throw Error();continue;}
          if(d.schema!=="gamma.progress.v1"||d.campaign!==name||
             (revision&&(revision!==d.revision||active!==d.active))||
             (prior&&(d.validated_roles<prior.validated_roles||d.finished<prior.finished)))throw Error();
          revision=d.revision;active=d.active;
          records.push(d);
        }
        body.replaceChildren();
        for(const d of records){localCollection(d,true);previous.set(d.campaign,d);}
        if(report){
          const meta=report.addon;
          if(!meta||meta.live_requested!==true||!validScopes(meta.campaigns)||
             report.sha!==revision||meta.revision!==revision||meta.active!==active||
             records.some(r=>!["COMPLETE","INCOMPLETE"].includes(r.status))||
             JSON.stringify(records.map(r=>r.campaign))!==JSON.stringify(meta.campaigns)||
             JSON.stringify(records.filter(r=>r.status==="INCOMPLETE").map(r=>r.campaign))!==JSON.stringify(meta.incomplete))throw Error();
          let groups=0;
          for(const d of records){
            const uncertain=d.campaign==="uncertainty";
            const keys=uncertain?["CONTROL","MISSING","CONFLICT","BOTH"]:[d.campaign];
            groups+=keys.length;
            const sum=k=>keys.reduce((n,key)=>n+report.campaigns[key][k],0);
            if(sum("idle")!==0||sum("incomplete")!==d.total-d.finished||
               sum("assessed")!==(uncertain?d.total-d.pending_analyst:d.paired)||
               sum("abstained")!==d.abstain_analyst+(uncertain?0:d.abstain_critic))throw Error();
          }
          if(!report.domain_results||Object.keys(report.campaigns).length!==groups)throw Error();
          render(report);stopFolder();note.textContent="Suivi terminé · tableau de bord chargé.";return;
        }
        if(records.some(d=>d.status==="INTERRUPTED")){
          stopFolder();note.textContent="Suivi arrêté · sélectionner la nouvelle destination après reprise.";return;
        }
        note.textContent=records.length?"Suivi local · actualisation toutes les 3 secondes.":"En attente du premier relevé de campagne.";
        timer=setTimeout(update,3000);
      }catch(e){
        if(id!==epoch)return;
        clear();status.textContent="Suivi arrêté · dossier inaccessible ou relevés incompatibles.";
      }
    }
    await update();
  };
  function validHistory(meta){
    return meta&&typeof meta.job==="string"&&/^[a-f0-9]{24}$/.test(meta.job)
      &&validScopes(meta.campaigns)
      &&typeof meta.revision==="string"&&/^[a-f0-9]{40}$/.test(meta.revision)
      &&typeof meta.active==="string"&&/^sha256:[a-f0-9]{64}$/.test(meta.active)
      &&typeof meta.completed_at==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(meta.completed_at);
  }
  function showFamilyHistory(box,diff,selectCase){
    const history=diff.family_history;
    if(history===undefined)return;
    const {families,priorities}=history;
    if(history.schema!=="gamma.family-history.v1"||history.channel!=="reference"||
       !Array.isArray(priorities)||!families)throw Error();
    const label=name=>Object.hasOwn(domains,name)?domains[name]:"Non classé";
    const area=add(box,"section","");area.id="gamma-family-history";
    add(area,"h4","Évolution par famille · références LAB");
    add(area,"p","Couverture et justesse portent sur chaque relevé. La variation en points compare uniquement les mêmes variantes à données, famille et barème constants. Un tiret indique une mesure indisponible.");
    const tableIn=parent=>{
      const wrap=add(parent,"div","");wrap.style.overflowX="auto";
      const table=add(wrap,"table","");table.style.width="100%";return table;
    };
    const table=tableIn(area),head=add(table,"tr","");
    const headers=["Couverture","Justesse","Comparables","Variation","Régressions","Corrections"];
    for(const text of ["Famille",...headers])add(head,"th",text);
    const ratio=(n,d)=>d?n+" / "+d+" · "+(100*n/d).toLocaleString("fr-FR",{maximumFractionDigits:1})+" %":"—";
    const cells=(row,p)=>{
      const change=p.comparable?(p.delta_pp>0?"+":"")+p.delta_pp.toLocaleString("fr-FR",{maximumFractionDigits:2})+" pt":"—";
      for(const value of [ratio(p.evaluated,p.total),ratio(p.correct,p.evaluated),p.comparable,change,
         p.comparable?p.regressions:"—",p.comparable?p.fixes:"—"])add(row,"td",value);
    };
    const detail=add(area,"div","");
    const entries=Object.entries(families).sort(([a],[b])=>label(a).localeCompare(label(b),"fr"));
    let active=null;
    for(const [name,series] of entries){
      if(!Array.isArray(series)||series.length!==diff.runs.length)throw Error();
      const row=add(table,"tr","");row.dataset.domain=name;
      const button=add(add(row,"th",""),"button",label(name));button.type="button";
      button.setAttribute("aria-expanded","false");
      cells(row,series[0]);
      button.onclick=()=>{
        detail.replaceChildren();active?.setAttribute("aria-expanded","false");
        if(active===button){active=null;return;}
        active=button;button.setAttribute("aria-expanded","true");
        const timeline=tableIn(detail);
        add(timeline,"caption","Historique · "+label(name));
        const first=add(timeline,"tr","");
        for(const text of ["Relevé",...headers])add(first,"th",text);
        series.forEach((point,i)=>{
          const run=diff.runs[i],line=add(timeline,"tr","");
          add(line,"th",run.completed_at+" · "+run.revision.slice(0,8)).title=run.job;
          cells(line,point);
        });
        detail.scrollIntoView({block:"nearest"});
      };
    }
    add(area,"h4","Scénarios à examiner · "+priorities.length);
    if(!priorities.length){add(area,"p","Aucun écart parmi les variantes évaluées du relevé sélectionné.");return;}
    add(area,"p","Priorité au nombre de nouvelles régressions, puis aux écarts persistants et aux écarts sans comparaison possible.");
    const list=add(area,"ol","");list.style.cssText="max-height:18rem;overflow:auto";
    for(const item of priorities){
      const line=add(list,"li","");
      add(line,"strong",label(item.domain)+" · "+item.scenario+" ");
      for(const [key,title] of [["regressions","Régression"],["persistent","Persistant"],["unpaired","Sans référence comparable"]]){
        for(const variant of item[key]){
          const button=add(line,"button",title+" · "+labels[variant]);
          button.type="button";button.onclick=()=>selectCase(item.scenario,variant);
        }
      }
    }
  }
  function showComparison(diff,job,report){
    if(diff===undefined)return;
    const {runs,cases}=diff;
    if(diff.schema!=="gamma.diagnostics.v1"||!Array.isArray(runs)||!runs.length||runs.length>20
      ||runs[0].job!==job||runs[0].revision!==report.sha||runs[0].active!==report.addon.active
      ||!runs.every(r=>validHistory(r)&&JSON.stringify(r.campaigns)===JSON.stringify(report.addon.campaigns))
      ||new Set(runs.map(r=>r.job)).size!==runs.length||!Array.isArray(cases)||!cases.length
      ||!cases.every(c=>Array.isArray(c.history)&&c.history.length===runs.length
        &&Array.isArray(c.regressions)&&Array.isArray(c.fixes)))throw Error();
    const states={initial:"Premier relevé",added:"Nouveau",removed:"Absent",historical:"Archivé",
      incomparable:"Contexte, famille ou barème différents",stable:"Sortie identique",changed:"Sortie modifiée"};
    const criteria={detection:"Détection",check:"Contrôles",guidance:"Consignes",sre:"Preuves SRE"};
    const count=key=>cases.filter(c=>c[key].length).length;
    const box=document.createElement("details");
    box.id="gamma-diagnostics";
    add(box,"summary","Diagnostics hors ligne · "+(runs.length===1?"Premier relevé":
      count("regressions")+" cas en régression · "+count("fixes")+" corrigés · "+
      cases.filter(c=>c.status==="incomparable").length+" non comparables"));
    box.open=count("regressions")>0;
    add(box,"p","Même sélection de campagnes · "+runs.length+" relevé(s), du plus récent au plus ancien. Les écarts portent sur les deux derniers relevés affichés. Aucune inférence IA.");
    showFamilyHistory(box,diff,(scenario,variant)=>{
      const index=ordered.findIndex(c=>c.scenario===scenario&&c.variant===variant);
      if(index<0)return;
      pick.selectedIndex=index;pick.onchange();pick.focus();pick.scrollIntoView({block:"center"});
    });
    const pick=add(box,"select","");
    pick.setAttribute("aria-label","Historique par scénario et variante");
    const rank=c=>c.regressions.length?0:c.fixes.length?1:c.status==="stable"?3:2;
    const ordered=cases.slice().sort((a,b)=>rank(a)-rank(b));
    for(const c of ordered)add(pick,"option",c.scenario+" · "+labels[c.variant]+" · "+
      (c.regressions.length?"Régression":c.fixes.length?"Correction":states[c.status]));
    const lines=add(box,"div","");
    pick.onchange=()=>{
      lines.replaceChildren();
      const c=ordered[pick.selectedIndex];
      add(lines,"strong",states[c.status]);
      for(const [key,title] of [["regressions","Régression"],["fixes","Correction"]]){
        if(c[key].length)add(lines,"p",title+" · "+c[key].map(k=>criteria[k]).join(", "));
      }
      runs.forEach((run,i)=>{
        const score=c.history[i];
        const values=score?Object.keys(criteria).map(k=>criteria[k]+" "+
          (score[k]===true?"conforme":score[k]===false?"en écart":"non évalué")).join(" · "):"Cas absent";
        add(lines,"p",run.completed_at+" · "+run.revision.slice(0,8)+" · "+values).title=run.job+" · "+run.active;
      });
    };
    pick.onchange();
    const save=add(box,"button","Exporter la comparaison JSON");
    save.type="button";save.onclick=()=>downloadJSON(diff,"gamma-diagnostics-"+job);
    body.prepend(box);
  }
  async function openHistory(meta){
    if(watching){historyNote.textContent="Attendre la fin de la campagne active.";return;}
    clear();input.value="";
    const id=epoch;
    historyNote.textContent="Lecture du rapport historique…";
    try{
      const response=await fetch(url,{headers:{"X-Gamma-History":meta.job},cache:"no-store"});
      if(!response.ok)throw Error();
      const record=await response.json();
      if(id!==epoch)return;
      const saved=record.metadata, report=record.report;
      if(!validHistory(saved)||saved.job!==meta.job||saved.revision!==meta.revision||saved.active!==meta.active
        ||saved.completed_at!==meta.completed_at||JSON.stringify(saved.campaigns)!==JSON.stringify(meta.campaigns)
        ||report?.sha!==saved.revision||report.addon?.revision!==saved.revision||report.addon.active!==saved.active
        ||report.addon.live_requested!==false||JSON.stringify(report.addon.campaigns)!==JSON.stringify(saved.campaigns))throw Error();
      render(report);showComparison(record.comparison,saved.job,report);
      note.textContent="Rapport historique hors ligne · "+saved.completed_at+" · aucune inférence.";
      historyNote.textContent="Rapport "+saved.job+" chargé. Empreinte OCI historique : "+saved.active;
    }catch{
      if(id===epoch){clear();historyNote.textContent="Rapport historique indisponible ou incompatible · DENY";}
    }
  }
  historyButton.onclick=async()=>{
    const generation=++historyGeneration;
    historyRows.replaceChildren();historyButton.disabled=true;
    historyNote.textContent="Lecture de l’historique…";
    try{
      const response=await fetch(url,{headers:{"X-Gamma-History":"list"},cache:"no-store"});
      if(generation!==historyGeneration)return;
      if(response.status===403){historyNote.textContent="Historique LAB non activé.";return;}
      if(!response.ok)throw Error();
      const data=await response.json();
      if(generation!==historyGeneration)return;
      const rows=data.history;
      if(!Array.isArray(rows)||rows.length>20||!rows.every(validHistory)
        ||new Set(rows.map(r=>r.job)).size!==rows.length)throw Error();
      historyNote.textContent=rows.length?rows.length+" qualification(s) hors ligne conservée(s).":"Aucun rapport historique.";
      for(const row of rows){
        const label=row.campaigns.length===3?"3 campagnes":campaignLabels[row.campaigns[0]];
        const button=add(historyRows,"button",row.completed_at+" · "+label+" · "+row.revision.slice(0,8)+" · "+row.campaigns.reduce((sum,n)=>sum+campaignSizes[n],0)+" essais");
        button.type="button";button.style.margin="4px";button.onclick=()=>openHistory(row);
      }
    }catch{
      if(generation===historyGeneration){historyRows.replaceChildren();historyNote.textContent="Historique LAB indisponible · DENY";}
    }finally{if(generation===historyGeneration)historyButton.disabled=false;}
  };
  async function follow(selection){
    if(watching)return;
    const start=selection!==undefined;
    watching=true;buttons.forEach(b=>b.disabled=true);
    const id=epoch;
    try{
      let response=await fetch(url,start?{method:"POST",headers:{"X-Gamma-Lab":"offline","X-Gamma-Campaign":selection}}:{});
      if(!start&&!response.ok)return;
      if(id!==epoch)return;
      controls.hidden=false;history.hidden=false;
      let job,names;
      while(id===epoch){
        if(!response.ok&&response.status!==409)throw Error();
        const state=await response.json();
        if(id!==epoch)return;
        if(state.status==="idle"&&!start&&!job)return;
        const selected=state.campaigns;
        if(typeof state.job!=="string"||!state.job||(job&&job!==state.job)
          ||!Array.isArray(selected)||!(selected.length===1&&scopes.includes(selected[0])
            ||JSON.stringify(selected)===JSON.stringify(scopes))
          ||state.total!==selected.length||!Number.isInteger(state.done)||state.done<0||state.done>state.total
          ||(names&&JSON.stringify(names)!==JSON.stringify(selected)))throw Error();
        if(start&&!job&&response.status===202&&JSON.stringify(selected)!==JSON.stringify(selection==="all"?scopes:[selection]))throw Error();
        job=state.job;names=selected;
        const count=names.reduce((sum,n)=>sum+campaignSizes[n],0);
        const label=names.length===3?"3 campagnes":campaignLabels[names[0]];
        if(state.status==="complete"){
          if(state.done!==state.total||state.report?.addon?.live_requested!==false
            ||JSON.stringify(state.report.addon.campaigns)!==JSON.stringify(names))throw Error();
          body.replaceChildren();render(state.report);showComparison(state.comparison,job,state.report);
          note.textContent=label+" · "+count+" essais préparés sans inférence.";
          return;
        }
        if(state.status!=="running")throw Error();
        progress.hidden=false;progress.max=state.total;progress.value=state.done;
        note.textContent=label+" · "+(state.done===state.total?"Consolidation du rapport…":state.done+" / "+state.total+" campagnes préparées");
        await new Promise(resolve=>setTimeout(resolve,750));
        if(id!==epoch)return;
        response=await fetch(url);
      }
    }catch{
      if(id===epoch){clear();note.textContent="Qualification indisponible. Vérifier la configuration OCI et les journaux du serveur.";}
    }finally{progress.hidden=true;buttons.forEach(b=>b.disabled=false);watching=false;}
  }
  function begin(selection){if(watching)return;clear();input.value="";follow(selection);}
  launch.onclick=()=>begin("all");
  panel.addEventListener("toggle",()=>{
    if(!panel.open&&!stop.hidden)stop.click();
    if(panel.open&&controls.hidden&&!input.files.length&&stop.hidden)follow();
  });
 input.onchange=async()=>{
   clear();const id=epoch,file=input.files[0];if(!file)return;
   try{
     if(file.size>2000000)throw Error();
     const data=JSON.parse(await file.text());
     if(epoch!==id)return;
     if(data.schema==="gamma.progress.v1"||data.missing_profile!==undefined)localCollection(data);
     else render(data);
   }
   catch{if(epoch===id){clear();status.textContent="Rapport incompatible ou incomplet.";}}
 };
})();

// Active DEMO package inventory. Metadata only, independent of the selected incident.
;(() => {
 const panel=document.createElement("details");
 panel.id="gamma-oci-catalog";
 panel.style.cssText="margin:12px 0;padding:14px;border:1px solid #93aac5;border-radius:12px;background:white;color:#162d49;overflow-wrap:anywhere";
 panel.innerHTML=`<summary style="cursor:pointer;font-weight:700">Catalogue OCI DEMO actif</summary>
 <p>Configuration LAB en lecture seule · PROD DENY · L4 HOLD</p>
 <button type="button" id="gamma-oci-refresh">Actualiser le catalogue</button>
 <p id="gamma-oci-state" role="status">Catalogue non chargé.</p>
 <div id="gamma-oci-results" hidden>
   <div id="gamma-oci-counts" style="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0"></div>
   <label for="gamma-oci-category">Catégorie</label>
   <select id="gamma-oci-category"></select>
   <label for="gamma-oci-search">Rechercher un module</label>
   <input id="gamma-oci-search" type="search" maxlength="81" placeholder="Ex. san, dns, novashop">
   <p id="gamma-oci-matches"></p>
   <label for="gamma-oci-module">Module</label>
   <select id="gamma-oci-module" style="max-width:100%"></select>
   <div id="gamma-oci-detail"></div>
 </div>`;
 document.getElementById("gx-launch").append(panel);
 const get=id=>document.getElementById(id);
 const refresh=get("gamma-oci-refresh"), state=get("gamma-oci-state"), results=get("gamma-oci-results"),
       counts=get("gamma-oci-counts"), category=get("gamma-oci-category"), search=get("gamma-oci-search"),
       matches=get("gamma-oci-matches"), pick=get("gamma-oci-module"), detail=get("gamma-oci-detail");
 const names={guided:"Scénarios guidés",instrumented:"Scénarios instrumentés",historical:"Scénarios historiques",
              qualification:"Campagnes de qualification",coverage:"Couverture déclarée"};
 const moduleName=s=>typeof s==="string"&&/^[a-z0-9][a-z0-9-]{0,80}$/.test(s);
 const digest=s=>typeof s==="string"&&/^sha256:[a-f0-9]{64}$/.test(s);
 let entries=[], filtered=[], generation=0, controller;
 function el(parent,tag,value){
   const node=document.createElement(tag);node.textContent=value;parent.append(node);return node;
 }
 function option(parent,key,label){
   const node=el(parent,"option",label);node.value=key;return node;
 }
 function validate(data){
   const rows=data.entries;
   if(data.schema!=="aiops.demo.operator-catalog.v1"||!digest(data.active)||data.environment!=="LAB"
     ||data.production_authorized!==false||data.action_authorized!==false||data.operational_decision!=="DENY"
     ||data.l4!=="HOLD"||data.runtime_qualification_attested!==false||
     !Number.isInteger(data.module_count)||data.module_count<1||data.module_count>512||
     !Array.isArray(rows)||!rows.length||rows.length>data.module_count||
     new Set(rows.map(r=>r.module)).size!==rows.length||
     !rows.every(r=>moduleName(r.module)&&digest(r.digest)&&Object.hasOwn(names,r.category)&&
       r.qualification_state==="NOT_ATTESTED"&&r.execution_authorized===false&&
       Array.isArray(r.requires_modules)&&r.requires_modules.length<data.module_count&&
       new Set(r.requires_modules).size===r.requires_modules.length&&
       r.requires_modules.every(d=>moduleName(d)&&d!==r.module)))throw Error();
   return rows;
 }
 function line(label,value){
   const p=el(detail,"p","");el(p,"strong",label+" · ");el(p,"span",value);
 }
 function showDetail(){
   detail.replaceChildren();
   const row=filtered.find(r=>r.module===pick.value);
   if(!row)return;
   el(detail,"h4",row.module);
   line("Catégorie",names[row.category]);
   line("Empreinte",row.digest);
   line("État","Qualification non attestée · exécution non autorisée");
   line("Modules requis",row.requires_modules.length?row.requires_modules.join(", "):"Aucun module requis déclaré");
   if(row.category==="qualification"){
     const link=el(detail,"a","Consulter les campagnes de qualification");
     link.href="#gamma-qualification";
     link.onclick=()=>{const p=get("gamma-qualification");if(p)p.open=true;};
   }
 }
 function filter(){
   const selected=pick.value, query=search.value.trim().toLowerCase();
   filtered=entries.filter(r=>(!category.value||r.category===category.value)&&(!query||
     [r.module,...r.requires_modules].some(n=>n.includes(query))));
   matches.textContent=filtered.length+" / "+entries.length+" modules affichés";
   pick.replaceChildren();
   for(const r of filtered)option(pick,r.module,r.module);
   if(filtered.some(r=>r.module===selected))pick.value=selected;
   pick.disabled=!filtered.length;showDetail();
   if(!filtered.length)el(detail,"p","Aucun module correspondant.");
 }
 function reset(){
   runFacts.delete(panel);entries=[];filtered=[];results.hidden=true;counts.replaceChildren();category.replaceChildren();
   pick.replaceChildren();detail.replaceChildren();matches.textContent="";
 }
 async function load(){
   const id=++generation;
   controller?.abort();controller=new AbortController();
   reset();refresh.disabled=true;
   state.textContent="Lecture de la configuration active…";
   try{
     const response=await fetch("/api/v1/gamma/demo/catalog",{cache:"no-store",
       signal:AbortSignal.any([controller.signal,AbortSignal.timeout(35000)])});
     if(!response.ok)throw Error();
     const data=await response.json();
     if(id!==generation)return;
     entries=validate(data);
     runFacts.set(panel,{active:data.active,modules:data.module_count,
      qualification:entries.filter(e=>e.category==="qualification").length});
     state.textContent=data.module_count+" modules dans l’OCI · "+entries.length+
       " entrées exposées · révision "+data.active;
     option(category,"","Toutes les catégories");
     search.value="";
     for(const [key,name] of Object.entries(names)){
       const n=entries.filter(r=>r.category===key).length;
       if(n){
         const card=el(counts,"strong",name+" "+n);
         card.style.cssText="padding:8px;background:#edf4fe;color:#153f72;border-radius:6px";
         option(category,key,name+" ("+n+")");
       }
     }
     results.hidden=false;filter();
   }catch{
     if(id===generation){reset();state.textContent="Catalogue OCI indisponible ou non vérifié · DENY";}
   }finally{if(id===generation)refresh.disabled=false;}
 }
 refresh.onclick=load;category.onchange=filter;search.oninput=filter;pick.onchange=showDetail;
 panel.addEventListener("toggle",()=>{
   if(panel.open)load();
   else{generation++;controller?.abort();reset();refresh.disabled=false;state.textContent="Catalogue non chargé.";}
 });
})();

// GAMMA adaptation of app/portal/demo_center_recorder.js (PR #388).
// Keep this block BEFORE the "Only reviewed LAB snapshots" section of #1198.
// Its offline exporter extracts the entire tail of the guide from that boundary.
// Capture stays in memory. The activity log records navigation, never an attestation.
;(()=>{
 const studio=document.createElement("section");
 studio.id="gx-studio";studio.setAttribute("aria-label","Pilotage des scénarios");
 studio.innerHTML=`<div class="gx-tools">
  <strong>Scénarios</strong>
  <button type="button" data-to="gx-launch">Générateur</button>
  <button type="button" data-to="gx-cmdb-history">CMDB</button>
  <button type="button" data-to="gx-played">NovaShop</button>
  <button type="button" data-to="replay">Relecture</button>
  <button type="button" data-to="gx-relations">Twin</button>
  <button type="button" data-to="gamma-qualification">Qualification IA</button>
  <button type="button" data-to="gx-capture" aria-controls="gx-capture" aria-expanded="false">Vidéo locale</button>
 </div>
 <details id="gx-enterprise">
  <summary>Pilotage Enterprise</summary>
  <div id="gx-enterprise-body"></div>
  <div class="gx-tools">
   <button type="button" data-panel="gamma-qualification">Voir la qualification</button>
   <button type="button" data-panel="gamma-oci-catalog">Voir le catalogue OCI</button>
   <button type="button" data-panel="gx-campaign">Voir la campagne locale</button>
   <button type="button" id="gx-enterprise-export">Exporter le pilotage JSON</button>
  </div>
  <small>LAB · PROD DENY · L4 HOLD · Sources indépendantes, sans décision opérationnelle.</small>
 </details>
 <div id="gx-choice-bar">
  <label for="gx-scenario-choice">Nouveau scénario ou dossier enregistré</label>
  <button type="button" id="gx-recent" aria-expanded="false" aria-controls="gx-scenario-choice gx-saved-preview">Scénarios joués</button>
  <select id="gx-scenario-choice"></select>
  <button type="button" id="gx-compare-local" hidden>Comparer au dossier actif</button>
  <button type="button" id="gx-scenario-go" disabled>Lancer en LAB</button>
 </div>
 <details id="gx-campaign">
  <summary>Campagne de rejeu IA et SRE</summary>
  <p>Relecture locale des bilans enregistrés. Le rapport CMDB chargé est comparé au dernier bilan de chaque Run. Sans rapport, les deux derniers bilans du Run sont comparés. Aucun appel IA ni création d’incident.</p>
  <button type="button" id="gx-campaign-start">Évaluer les bilans enregistrés</button>
  <button type="button" id="gx-campaign-clear">Fermer les résultats</button>
  <div id="gx-campaign-output" style="overflow:auto;overflow-wrap:anywhere" aria-live="polite"></div>
 </details>
 <div id="gx-saved-preview" hidden></div>
 <p id="gx-scenario-message" aria-live="polite"></p>
 <nav id="gx-path" aria-label="Parcours du dossier actif" hidden>
  <strong id="gx-path-title"></strong>
  <div><button type="button" data-step="proof"><b>Preuves</b><span></span></button><button type="button" data-step="smoke"><b>Smoke métier</b><span></span></button><button type="button" data-step="twin"><b>Twin</b><span></span></button><button type="button" data-step="diagnosis"><b>Diagnostic</b><span></span></button><button type="button" data-step="capture"><b>Vidéo</b><span></span></button><button type="button" data-step="review"><b>Bilan</b><span></span></button><button type="button" data-step="history"><b>Comparer</b><span></span></button></div>
 </nav>
 <details id="gx-run-review" hidden>
  <summary>Bilan d’exécution</summary>
  <p id="gx-run-note"></p>
  <section id="gx-diagnosis" aria-label="Justesse du diagnostic"></section>
  <div class="gx-run-scroll"><table><thead><tr><th>Contrôle</th><th>Attendu</th><th>Observé</th><th>Résultat</th></tr></thead><tbody></tbody></table></div>
  <p>Les archives locales ne sont pas authentifiées. Une concordance ne confirme ni la cause ni un impact métier. Lecture seule · DENY.</p>
  <button type="button" id="gx-run-export">Exporter le bilan JSON</button>
  <h4>Scénarios joués</h4>
  <p>Les 20 derniers bilans distincts restent dans ce navigateur, avec les références des preuves et sans le fichier vidéo. Le plus ancien est remplacé lorsque la limite est atteinte.</p>
  <button type="button" id="gx-save-run">Conserver le bilan actif</button>
  <button type="button" id="gx-list-runs">Afficher les bilans locaux</button>
  <button type="button" id="gx-hide-runs">Masquer la liste</button>
  <p id="gx-saved-note" aria-live="polite"></p><ol id="gx-saved-runs"></ol>
  <h4>Comparer avec un bilan enregistré</h4>
  <label>Référence du même scénario · JSON local
   <input type="file" id="gx-reference-file" accept=".json">
  </label>
  <button type="button" id="gx-reference-clear" hidden>Retirer la référence</button>
  <p id="gx-reference-note" aria-live="polite"></p>
  <div class="gx-run-scroll" id="gx-reference-table" hidden><table><thead><tr><th>Étape</th><th>Référence</th><th>Dossier actif</th><th>Évolution</th></tr></thead>
  <tbody id="gx-reference-delta"></tbody></table></div>
 </details>
 <div id="gx-capture" hidden>
  <p id="gx-clip-scope"></p>
  <p>Choisissez uniquement cet onglet GAMMA. Tout son contenu visible sera enregistré, sans audio. Masquez les informations sensibles. Limites de 5 minutes et 100 Mio.</p>
  <label><input id="recording-consent" type="checkbox" autocomplete="off"> J’autorise la capture locale de cet onglet pour ce dossier.</label>
  <div class="gx-tools">
   <button id="record-start" type="button" disabled>Démarrer la capture</button>
   <button id="record-clear" type="button">Effacer la vidéo</button>
   <a id="record-download" hidden>Télécharger la vidéo</a>
   <a id="gx-marks-download" hidden>Exporter les repères</a>
  </div>
  <label>Rouvrir une capture de ce dossier · sélectionnez ensemble la vidéo et ses repères JSON
   <input type="file" id="gx-archive" multiple accept=".webm,.mp4,.json" disabled>
  </label>
  <p id="recording-status" role="status"></p>
  <video id="record-preview" hidden controls playsinline muted></video>
  <p id="gx-position"></p>
  <div id="gx-clip-marks"></div>
 </div>
 <button id="record-stop" type="button" hidden>Arrêter la capture</button>`;
 $("gx-launch").before(studio);
 const consent=$("recording-consent"),start=$("record-start"),stop=$("record-stop"),clear=$("record-clear");
 const status=$("recording-status"),preview=$("record-preview"),download=$("record-download"),marks=$("gx-clip-marks");
 const metadata=$("gx-marks-download"),capture=$("gx-capture"),content=$("overview-content"),identity=$("overview-identity");
 const toggle=studio.querySelector('[data-to="gx-capture"]');
 const supported=()=>window.isSecureContext&&typeof navigator.mediaDevices?.getDisplayMedia==="function"&&
  typeof window.MediaRecorder==="function"&&typeof MediaRecorder.isTypeSupported==="function";
 function scope(){
  if(content.hidden||!/^RUN-[A-F0-9]{16}$/.test(selectedDynamicRun||"")||
     !overviewIncident||identity.textContent!==selectedDynamicRun+" · "+overviewIncident)return "";
  return identity.textContent;
 }
 let current=scope(),session=null,clip=false;
 // Resolve fresh references on each export. A detached card cannot contribute to another Run.
 const review=$("gx-run-review"),tbody=review.querySelector("tbody"),reportButton=$("gx-run-export");
 let videoInfo=null;
 function execution(){
  const identity=scope(),core=runFacts.get($("overview-context-summary").firstChild);
  if(!identity||identity!==current||core?.identity!==identity)return null;
  const {context:c}=core,run=selectedDynamicRun,incident=overviewIncident;
  const source=runFacts.get($("gx-source").firstChild);
  const launch=source?.context===c?source:null;
  const windowRow=runFacts.get($("gx-cmdb-phases"));
  const binding=windowRow?.context===c&&windowRow.binding.run_id===run&&
   windowRow.binding.incident_id===incident?windowRow.binding:null;
  const measured=runFacts.get($("gx-novashop-measurement"));
  const nova=measured?.context===c?measured:null;
  const local=runFacts.get($("gx-novashop-replay"));
  const archive=nova&&local?.context===c&&local.row.run_id===run?local:null;
  const checks=[];
  const add=(name,expected,observed,result)=>checks.push({name,expected,observed,
   status:result===true?"MATCH":result===false?"MISMATCH":result||"NOT_EVALUATED"});
  if(launch){
   add("Générateur",launch.evidence.length+" preuves du reçu",c.evidence.length+" preuves Core",
    sameEvidenceSet(launch.evidence,c.evidence));
   if(launch.modeled)add("Scénario",launch.scenario,binding?.scenario_id||"Association indisponible",
    binding?binding.scenario_id===launch.scenario:null);
  }
  const roots=c.affected.filter(n=>n.depth===0&&n.node_id).map(n=>n.node_id);
  const expectedRoot=binding?.root||c.root;
  add("Twin",expectedRoot||"Racine du dossier",roots.join(", ")||"Racine indisponible",
   expectedRoot&&roots.length?roots.includes(expectedRoot):null);
  if(binding){
   const match=runFacts.get($("gx-cmdb-match"));
   add("Archive CMDB","Actif, mesures et quatre preuves identiques",match===undefined?"Sans archive":
    match?"Relecture concordante":"Archive discordante",match);
  }
  if(nova){
   const o=nova.observation;
   const [unit,comparison,threshold]=nova.profile||[];
   add("Détection",nova.profile?(comparison==="lt"?"< ":"> ")+threshold+" "+unit:"Seuil non référencé",
    o.value+" "+o.unit,nova.profileMatch);
   for(const [key,name] of [["catalog","Catalogue"],["order_replay","Commande"]]){
    const value=archive?.row.incident_smoke?.[key];
    add("Smoke · "+name,nova.allowed.join(" / ")||"Sans profil",value===undefined?"Non enregistré":String(value),
     value===undefined?null:nova.allowed.includes(value));
   }
   add("Après incident","Retour dans la plage et commande HTTP 200",
    archive?archive.row.phases[2].value+" "+o.unit+" · HTTP "+archive.row.order_after_http:"Rapport concordant requis",
    archive?true:null);
  }else add("Smoke","Sondes métier du scénario","Sans rapport de sondes lié");
  const score=runFacts.get($("gamma-cmdb-scores"));
  const rows=binding&&score?Object.values(score.score.results).filter(r=>r.run_id===run&&
   r.scenario_id===binding.scenario_id&&r.binding_sha256===binding.binding_sha256):[];
  if(rows.length===2){
   for(const row of rows){
    const masked=row.condition==="MASKED",wanted=masked?"EXPECTED_ABSTENTION":"ALIGNED";
    for(const role of ["ANALYST","CRITIC"]){
     const result=row.outcomes[role];
     add((role==="ANALYST"?"Analyste":"Critic")+(masked?" · masqué":" · complet"),
      masked?"Abstention":"Contrôle pertinent",cmdbOutcomes[result],result==="NOT_RUN"?null:result===wanted);
    }
   }
  }else add("Qualification IA","Run, scénario et empreinte identiques","Aucun score lié");
  const assessment=runFacts.get($("overview-ai-cards").firstElementChild);
  const evidence=c.evidence.map(({evidence_id,payload_hash})=>({evidence_id,payload_hash}));
  const opinions={};
  if(assessment?.run_ids.includes(run)){
   for(const role of ["analyst","critic"]){
    const vote=assessment.assessment[role];
    if(!vote)continue;
    const cited=vote.evidence_ids.filter(id=>evidence.some(e=>e.evidence_id===id));
    if(cited.length||assessment.run_ids.length===1&&vote.verdict==="ABSTAIN")
     opinions[role]={verdict:vote.verdict,candidate:vote.candidate_id||null};
    add("Citations · "+role,"Au moins une preuve de ce Run",cited.join(", ")||"Aucune citation commune",
     cited.length?true:null);
   }
  }
  const scenario=binding?.scenario_id||nova?.observation.scenario_id||launch?.scenario||null;
  const trial=cmdbDiagnostic(rows);
  if(rows.length===2&&score.collection.mode!=="PREPARED"){
   for(const t of trial.trials){
    const row=rows.find(r=>r.condition===t.condition);
    const tag=score.modelTags(row.models,true)[t.role];
    if(tag&&t.outcome!=="NOT_RUN")t.declared_model=tag;
   }
  }
  const check=name=>checks.find(c=>c.name===name)?.status||"NOT_EVALUATED";
  const expected=nova?novaExpectedPath(scenario):null;
  const links=nova?.observation.potential_capabilities||[];
  const pathStatus=nova?novaPathStatus(expected,roots,links):"NOT_EVALUATED";
  if(expected){
   const observed=links.map(x=>x.node_id+" ("+(x.relation_type||"relation non renseignée")+")").sort();
   add("Relations Twin",expected.root+" → "+expected.targets.join(", ")+" ("+expected.relation+")",
    (roots.join(", ")||"Racine absente")+" → "+(observed.join(", ")||"aucun lien"),
    pathStatus==="MATCH"?true:pathStatus==="MISMATCH"?false:null);
  }
  const profile=nova?.profile;
  const phases=binding?.phases||[];
  const readings=["baseline","incident"].map(phase=>phases.find(p=>p.phase===phase)?.value);
  const transition=nova?nova.observation.value+" "+nova.observation.unit:
   readings.every(Number.isFinite)?readings.join(" → ")+" "+(binding.unit||""):
   launch?.latency?launch.latency.join(" → ")+" ms · entrée générée":"Mesures indisponibles";
  const sourceStatus=binding?check("Archive CMDB"):archive?"MATCH":check("Générateur");
  const scenarioStatus=launch?.modeled?diagnosticStatus([check("Générateur"),check("Scénario"),
   ...(sourceStatus==="NOT_EVALUATED"?[]:[sourceStatus])]):sourceStatus;
  const smoke=checks.filter(c=>c.name.startsWith("Smoke · ")).map(c=>c.status);
  const axes=[
   {key:"scenario",label:"Scénario attendu",status:scenarioStatus,
    detail:launch?.scenario||archive?.row.scenario_id||scenario||"Référence absente"},
   {key:"symptoms",label:"Symptômes",status:nova?check("Détection"):binding?check("Archive CMDB"):"NOT_EVALUATED",
    detail:transition+(profile?" · seuil "+(profile[1]==="lt"?"< ":"> ")+profile[2]:"")},
   {key:"twin",label:"Dépendances Twin",status:nova?diagnosticStatus([check("Twin"),pathStatus]):"NOT_EVALUATED",
    detail:expected?"Attendu · "+expected.root+" → "+expected.targets.join(", ")+" · "+expected.relation:
     "Racine contrôlée séparément · parcours attendu indisponible"},
   {key:"smoke",label:"Sondes métier",status:diagnosticStatus(smoke),
    detail:smoke.length?smoke.filter(s=>s!=="NOT_EVALUATED").length+" / "+smoke.length+" sondes renseignées":"Sans rapport lié"},
   {key:"sre",label:"Contrôle SRE avec signaux",status:diagnosticStatus(trial.trials.filter(t=>t.condition==="FULL").map(t=>t.status)),
    detail:nova?.advice|| (rows.length?"Signaux de référence et choix du contrôle par les deux rôles":"Réponse de référence absente")},
   {key:"masked",label:"Abstention sans signal",status:diagnosticStatus(trial.trials.filter(t=>t.condition==="MASKED").map(t=>t.status)),
    detail:"Abstention attendue de l’analyste et du critic"},
   {key:"recovery",label:"Rétablissement mesuré",status:check("Après incident"),
    detail:archive?archive.row.phases.map(p=>p.value).join(" → ")+" "+archive.row.unit+" · commande HTTP "+archive.row.order_after_http:
     "Aucun retour à la normale vérifié"}
  ];
  const diagnosis={schema:"gamma.diagnosis.v1",status:diagnosticStatus(axes.map(a=>a.status)),axes,
   ai:trial,expected_path:expected,observed_links:links.map(({node_id,relation_type})=>({node_id,relation_type:relation_type||null})),
   causal_assessment:"UNKNOWN",inference_performed:false};
  return {schema:"gamma.execution.v1",environment:"LAB",run_id:run,incident_id:incident,
   scenario_id:scenario,diagnosis,
   binding_sha256:binding?.binding_sha256||null,evidence,opinions,
   generator:launch?{scenario:launch.scenario,proof_count:launch.evidence.length}:null,
   observation:nova?{value:nova.observation.value,unit:nova.observation.unit,threshold:nova.observation.threshold,
    observed_at:nova.observation.observed_at,evidence_id:nova.observation.evidence_id}:null,
   twin:{roots,potential_nodes:c.affected.map(n=>n.node_id)},checks,
   recovery:archive?{archive_sha256:archive.row.archive_sha256,active:archive.active,revision:archive.revision,
    phases:archive.row.phases.map(({value,observed_at})=>({value,observed_at}))}:null,
   qualification:rows.length===2?{mode:score.collection.mode,active:score.collection.active,revision:score.collection.revision,
    domain:score.mapping?.[scenario]||"unclassified",
    cases:Object.fromEntries(Object.entries(score.score.results).filter(([,row])=>rows.includes(row)).map(([id,row])=>[row.condition,id]))}:null,
   video:videoInfo,classification:"LOCAL_REVIEW_ONLY",root_cause:"UNKNOWN",production_authorized:false,
   action_authorized:false,operational_decision:"DENY",l4:"HOLD"};
 }
 // Imported reviews are read-only snapshots, never a source for runFacts or execution().
 const referenceFile=$("gx-reference-file"),delta=$("gx-reference-delta"),referenceNote=$("gx-reference-note");
 let reference=null,referenceEpoch=0;
 function resetReference(message=""){
  savedReference=null;
  $("gx-reference-table").hidden=true;referenceEpoch++;reference=null;referenceFile.value="";delta.replaceChildren();
  referenceNote.textContent=message;$("gx-reference-clear").hidden=true;
 }
 $("gx-reference-clear").onclick=()=>resetReference();
 function validReference(r,now){
  const text=x=>typeof x==="string"&&x.trim().length>0&&x.length<=512;
  const nodes=a=>Array.isArray(a)&&a.length<=1000&&a.every(text);
  const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const same=r.run_id===now.run_id;
  if(r.opinions!==undefined){
   if(!r.opinions||typeof r.opinions!=="object"||Array.isArray(r.opinions))return false;
   for(const [role,vote] of Object.entries(r.opinions)){
    if(!["analyst","critic"].includes(role))return false;
    const allowed=role==="analyst"?["SELECT_CANDIDATE"]:["AGREE_CANDIDATE","CHALLENGE_CANDIDATE"];
    if(vote.verdict==="ABSTAIN"?vote.candidate!==null:!allowed.includes(vote.verdict)||!text(vote.candidate))return false;
   }
  }
  return r.schema==="gamma.execution.v1"&&r.environment==="LAB"&&r.classification==="LOCAL_REVIEW_ONLY"
   &&r.action_authorized===false&&r.production_authorized===false&&r.operational_decision==="DENY"
   &&r.l4==="HOLD"&&r.root_cause==="UNKNOWN"&&text(r.run_id)&&/^RUN-[A-F0-9]{16}$/.test(r.run_id)
   &&text(r.incident_id)&&r.scenario_id===now.scenario_id&&(text(r.scenario_id)||same&&r.scenario_id===null)
   &&(r.binding_sha256===null||hash(r.binding_sha256))
   &&sameEvidenceSet(r.evidence,same?now.evidence:r.evidence)
   &&(!same||r.incident_id===now.incident_id&&r.binding_sha256===now.binding_sha256)
   &&nodes(r.twin.roots)&&nodes(r.twin.potential_nodes)&&r.twin.roots.every(n=>r.twin.potential_nodes.includes(n))
   &&Array.isArray(r.checks)&&r.checks.length>0&&r.checks.length<=40&&new Set(r.checks.map(c=>c.name)).size===r.checks.length
   &&r.checks.every(c=>text(c.name)&&text(c.expected)&&text(c.observed)&&["MATCH","MISMATCH","NOT_EVALUATED"].includes(c.status))
   &&(r.video===null||(r.video.video_sha256===null||hash(r.video.video_sha256))&&Number.isInteger(r.video.marker_count)
     &&r.video.marker_count>0&&r.video.marker_count<=200)
   &&(r.recovery===null||hash(r.recovery.archive_sha256)&&Array.isArray(r.recovery.phases)&&r.recovery.phases.length===3
     &&r.recovery.phases.every(p=>Number.isFinite(p.value)&&Number.isFinite(p.observed_at))&&text(r.observation.unit));
 }
 function compareReview(now){
  if(!reference)return;
  const old=reference;
  if(!now||!validReference(old,now)){resetReference("Dossier modifié · référence retirée.");return;}
  const same=old.run_id===now.run_id;
  const equalNodes=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
  const twin=old.twin.roots.length&&equalNodes(old.twin.roots,now.twin.roots)
   &&equalNodes(old.twin.potential_nodes,now.twin.potential_nodes);
  const evidence=sameEvidenceSet(old.evidence,now.evidence);
  const comparable=same&&twin&&evidence&&old.binding_sha256===now.binding_sha256;
  const video=same&&old.video?.video_sha256&&old.video.video_sha256===now.video?.video_sha256
   &&old.video.marker_count===now.video.marker_count;
  referenceNote.textContent=[old.run_id,old.incident_id,same?"Même Run":"Run distinct",
   twin?"Mêmes nœuds Twin":"Périmètre Twin différent ou incomplet",
   comparable?"Preuves et liaison identiques":"Comparaison descriptive uniquement",
   video?"Vidéo du bilan reconnue":"Vidéo non reliée"].join(" · ");
  $("gx-reference-table").hidden=false;delta.replaceChildren();
  const line=(name,left,right,result)=>{
   const tr=delta.insertRow();
   for(const value of [name,left,right,result])tr.insertCell().textContent=value;
  };
  line("Racines Twin",old.twin.roots.join(", ")||"—",now.twin.roots.join(", ")||"—","Impact potentiel");
  if(!twin)line("Nœuds potentiels",old.twin.potential_nodes.join(", ")||"—",now.twin.potential_nodes.join(", ")||"—","Périmètre");
  const votes={SELECT_CANDIDATE:"Proposition",AGREE_CANDIDATE:"Accord",CHALLENGE_CANDIDATE:"Contestation",ABSTAIN:"Abstention"};
  const opinion=v=>v?[votes[v.verdict],v.candidate].filter(Boolean).join(" · "):"Non enregistré";
  for(const role of ["analyst","critic"]){
   const a=old.opinions?.[role],b=now.opinions?.[role];
   if(a||b)line(role==="analyst"?"Avis analyste":"Avis critic",opinion(a),opinion(b),
    !a||!b||!comparable?"Non comparable":a.verdict===b.verdict&&a.candidate===b.candidate?"Identique":"Avis modifié");
  }
  const declared=(r,role,condition)=>{
   const trials=r.diagnosis?.ai?.trials;
   if(!["LAB","REPLAY"].includes(r.qualification?.mode)||!Array.isArray(trials))return null;
   const tag=trials.find(t=>t?.role===role&&t.condition===condition)?.declared_model;
   if(!tag||typeof tag.model!=="string")return null;
   return [tag.model,tag.version,tag.prompt].filter(v=>typeof v==="string").join(" · ").slice(0,400);
  };
  for(const role of ["ANALYST","CRITIC"])for(const condition of ["FULL","MASKED"]){
   const a=declared(old,role,condition),b=declared(now,role,condition);
   if(a||b)line("Modèle déclaré · "+role+" · "+condition,a||"Inconnu",b||"Inconnu","Fournisseur non attesté");
  }
  const phase=(r,i)=>r.recovery?r.recovery.phases[i].value+" "+r.observation.unit:"—";
  if(old.recovery||now.recovery)["Avant","Incident","Reprise"].forEach((label,i)=>line(label,phase(old,i),phase(now,i),"Mesure"));
  const names=new Set([...old.checks,...now.checks].map(c=>c.name));
  const labels={MATCH:"Concordant",MISMATCH:"Écart",NOT_EVALUATED:"Non évalué"};
  const describe=c=>c?labels[c.status]+" · "+c.observed:"Absent";
  for(const name of names){
   const a=old.checks.find(c=>c.name===name),b=now.checks.find(c=>c.name===name);
   let result="Non comparable";
   const sameMode=!/^(Analyste|Critic) · /.test(name)||old.qualification?.mode===now.qualification?.mode;
   if(a&&b&&sameMode&&a.expected===b.expected&&comparable&&a.status!=="NOT_EVALUATED"&&b.status!=="NOT_EVALUATED"){
    result=a.status===b.status?(a.observed===b.observed?"Identique":"Observation modifiée"):
     b.status==="MISMATCH"?"Régression":"Correction";
   }
   line(name,describe(a),describe(b),result);
  }
 }
 // Only active execution() snapshots enter this store. Imports never feed the Run.
 function savedProgress(r){
  const summary=(name,pattern)=>{
   const checks=r.checks.filter(c=>pattern.test(c.name)&&c.status!=="NOT_EVALUATED");
   return name+" · "+(checks.length?checks.filter(c=>c.status==="MATCH").length+"/"+checks.length+" conformes":"non évalué");
  };
  return [r.evidence.length+" preuves",summary("Générateur",/^Générateur$/),summary("Smoke",/^Smoke · /),
   summary("Twin",/^(Twin|Relations Twin)$/),summary("IA",/^(Analyste|Critic) · /),
   summary("Rétablissement",/^Après incident$/),r.video?r.video.marker_count+" repères":"Sans vidéo"].join("  |  ");
 }
 function retainRun(rows,item){
  return rows.some(r=>r.id===item.id)?rows:[item,...rows].slice(0,20);
 }
 const shelf=$("gx-saved-runs"),shelfNote=$("gx-saved-note"),saveRun=$("gx-save-run");
 let shelfEpoch=0,savedReference=null;
 function closeShelf(){
  shelfEpoch++;shelf.replaceChildren();shelfNote.textContent="";
 }
 function storedRuns(change){
  return new Promise((resolve,reject)=>{
   const open=indexedDB.open("gamma-execution-reviews",1);
   open.onupgradeneeded=()=>open.result.createObjectStore("reviews");
   open.onerror=()=>reject(Error());
   open.onblocked=()=>{open.onsuccess=()=>open.result.close();reject(Error());};
   open.onsuccess=()=>{
    const db=open.result;
    try{
     const tx=db.transaction("reviews",change?"readwrite":"readonly"),store=tx.objectStore("reviews");
     const read=store.get("recent");
     let rows;
     tx.onabort=()=>reject(Error());
     tx.oncomplete=()=>resolve(rows);
     read.onsuccess=()=>{
      rows=read.result??[];
      if(!Array.isArray(rows)||rows.length>20){tx.abort();return;}
      if(change){
       rows=change(rows);
       store.put(rows,"recent");
      }
     };
    }catch(error){reject(error);}
    finally{db.close();}
   };
  });
 }
 async function readReview(row){
  try{
   if(typeof row?.payload!=="string"||!Number.isFinite(Date.parse(row.at)))return null;
   const blob=new Blob([row.payload]);
   if(blob.size>256*1024||await digest(blob)!==row.id)return null;
   const r=JSON.parse(row.payload);
   return r.scenario_id&&validReference(r,r)?r:null;
  }catch{return null;}
 }
 // Re-evaluate the saved role decisions, never the displayed aggregate or a free-text opinion.
 function savedDecisions(report){
  const trials=report?.diagnosis?.ai?.trials;
  if(!report?.binding_sha256||!["REPLAY","LAB"].includes(report.qualification?.mode)||
     !Array.isArray(trials)||trials.length!==4)return cmdbDiagnostic([]);
  const rows=[];
  for(const condition of ["FULL","MASKED"]){
   const outcomes={};
   for(const role of ["ANALYST","CRITIC"]){
    const t=trials.find(x=>x?.condition===condition&&x.role===role);
    const name=(role==="ANALYST"?"Analyste":"Critic")+(condition==="FULL"?" · complet":" · masqué");
    const check=report.checks.find(c=>c.name===name);
    const expected=condition==="FULL"?"ALIGNED":"EXPECTED_ABSTENTION";
    const status=t?.outcome==="NOT_RUN"?"NOT_EVALUATED":t?.outcome===expected?"MATCH":"MISMATCH";
    outcomes[role]=t&&typeof t.outcome==="string"&&Object.hasOwn(cmdbOutcomes,t.outcome)&&
     t.expected===expected&&check?.status===status&&check.observed===cmdbOutcomes[t.outcome]?t.outcome:"NOT_RUN";
   }
   rows.push({condition,outcomes});
  }
  return cmdbDiagnostic(rows);
 }
 function replayCampaign(reviews,source){
  const groups=new Map(),families=new Map(),errors=new Map(),runs=[];
  for(const r of reviews){
   if(!r)continue;
   if(!groups.has(r.run_id))groups.set(r.run_id,[]);
   groups.get(r.run_id).push(r);
  }
  const scores=Object.entries(source?.score.results||{});
  for(const [run_id,[latest,previous]] of groups){
   const {scenario_id,binding_sha256}=latest;
   const matches=scores.filter(([,r])=>r.run_id===run_id&&r.scenario_id===scenario_id&&r.binding_sha256===binding_sha256);
   const provider=novaExpectedPath(scenario_id)?.root.split("-").pop();
   const novaFamily={S3:"storage",REDIS:"cache",POSTGRES:"database",API:"application",NGINX:"loadbalancing"}[provider];
   const domain=source?.mapping?.[scenario_id]??latest.qualification?.domain??novaFamily;
   const family=typeof domain==="string"&&Object.hasOwn(domains,domain)?domain:"unclassified";
   const totals=families.get(family)||{family,runs:0,assessed:0,full:0,full_correct:0,masked:0,masked_correct:0,
    paired:0,fixed:0,regressed:0,smoke:0,twin:0,recovery:0};
   const coverage={};
   for(const [key,names] of [["smoke",["Smoke · Catalogue","Smoke · Commande"]],
       ["twin",provider?["Twin","Relations Twin"]:["Twin"]],["recovery",["Après incident"]]]){
    const checks=names.map(name=>latest.checks.find(c=>c.name===name)?.status||"NOT_EVALUATED");
    coverage[key]=diagnosticStatus(checks);
    if(!checks.includes("NOT_EVALUATED"))totals[key]++;
   }
   totals.runs++;families.set(family,totals);
   const baseline=source?latest:previous;
   const before=savedDecisions(baseline);
   const after=source?cmdbDiagnostic(matches.map(([,row])=>row)):savedDecisions(latest);
   const mode=source?source.collection.mode:latest.qualification?.mode;
   const compatible=baseline?.qualification?.mode===mode&&binding_sha256&&
    (source?matches.length===2:baseline&&validReference(baseline,latest)&&
     ["roots","potential_nodes"].every(k=>JSON.stringify([...baseline.twin[k]].sort())===JSON.stringify([...latest.twin[k]].sort())));
   if(after.assessed)totals.assessed++;
   const changes=[];
   for(const [index,t] of after.trials.entries()){
    const old=before.trials[index],metric=t.condition==="FULL"?"full":"masked";
    const caseId=source?matches.find(([,r])=>r.condition===t.condition)?.[0]:latest.qualification?.cases?.[t.condition];
    const priorId=baseline?.qualification?.cases?.[t.condition];
    const paired=Boolean(compatible&&typeof caseId==="string"&&/^[a-f0-9]{64}$/.test(caseId)&&priorId===caseId&&old.status!=="NOT_EVALUATED"&&t.status!=="NOT_EVALUATED");
    let change="UNPAIRED";
    if(t.status!=="NOT_EVALUATED"){
     totals[metric]++;
     if(t.status==="MATCH")totals[metric+"_correct"]++;
     else{
      const key=t.condition+"/"+t.outcome;
      if(!errors.has(key))errors.set(key,{condition:t.condition,outcome:t.outcome,ids:new Set()});
      errors.get(key).ids.add(run_id);
     }
    }
    if(paired){
     totals.paired++;
     if(old.status===t.status)change=old.outcome===t.outcome?"STABLE":"CHANGED_ERROR";
     else if(t.status==="MATCH"){totals.fixed++;change="FIXED";}
     else{totals.regressed++;change="REGRESSED";}
    }
    changes.push({role:t.role,condition:t.condition,before:old.outcome,after:t.outcome,change});
   }
   runs.push({run_id,scenario_id,binding_sha256,family,coverage,mode:mode||null,matched:source?matches.length===2:null,
    previous_revision:baseline?.qualification?.revision||null,revision:source?source.collection.revision:latest.qualification?.revision||null,
    assessed:after.assessed,correct:after.correct,changes});
  }
  const ranking=[...errors.values()].map(({condition,outcome,ids})=>({condition,outcome,runs:[...ids]}))
   .sort((a,b)=>b.runs.length-a.runs.length||a.outcome.localeCompare(b.outcome));
  return {schema:"gamma.saved-campaign.v1",source:source?"CMDB":"LOCAL",snapshots:reviews.length,
   unreadable:reviews.filter(r=>!r).length,runs,families:[...families.values()],ranking,
   environment:"LAB",inference_performed:false,action_authorized:false,production_authorized:false,
   operational_decision:"DENY",root_cause:"UNKNOWN",l4:"HOLD"};
 }
 const campaignView=$("gx-campaign-output"),campaignStart=$("gx-campaign-start");
 let campaignEpoch=0;
 function clearCampaign(){
  runFacts.delete(campaignView);campaignEpoch++;campaignView.replaceChildren();campaignStart.disabled=false;
 }
 $("gx-campaign-clear").onclick=clearCampaign;
 const campaignSource=()=>runFacts.get($("gamma-cmdb-scores"));
 let previousSource=campaignSource();
 new MutationObserver(()=>{
  const next=campaignSource();
  if(previousSource!==next){previousSource=next;clearCampaign();}
 }).observe($("gamma-qualification"),{childList:true,subtree:true});
 function drawCampaign(result){
  const add=(parent,tag,text="")=>{
   const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
  };
  const labels={FIXED:"Correction",REGRESSED:"Régression",STABLE:"Stable",CHANGED_ERROR:"Écart différent",UNPAIRED:"Non comparable"};
  const condition=c=>c==="FULL"?"SRE avec signaux":"Sans signal";
  const family=k=>domains[k]||"Non classé";
  const ratio=(n,d)=>d?n+"/"+d:"—";
  const assessed=result.runs.filter(r=>r.assessed).length;
  add(campaignView,"p",(result.source==="CMDB"?"Rapport CMDB chargé":"Bilans locaux")+" · "+assessed+"/"+result.runs.length+
   " Runs évalués · "+result.snapshots+" bilans · "+result.unreadable+" illisibles");
  if(!result.runs.length){add(campaignView,"p","Conservez un bilan d’exécution pour lancer la campagne.");return;}
  const save=add(campaignView,"button","Exporter la campagne JSON");
  save.type="button";save.onclick=()=>{
   const a=document.createElement("a");
   a.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));
   a.download="gamma-campagne-locale.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  const table=add(campaignView,"table"),head=add(table,"tr");
  for(const h of ["Famille","Runs avec avis","Smoke mesuré","Twin contrôlé","Reprise mesurée","SRE conformes","Abstentions correctes","Avis comparés","Corrections","Régressions"])add(head,"th",h);
  for(const f of result.families){
   const tr=add(table,"tr");
   for(const x of [family(f.family),ratio(f.assessed,f.runs),ratio(f.smoke,f.runs),ratio(f.twin,f.runs),ratio(f.recovery,f.runs),ratio(f.full_correct,f.full),ratio(f.masked_correct,f.masked),f.paired,f.fixed,f.regressed])add(tr,"td",x);
  }
  add(campaignView,"p","Un Run est évalué dès qu’un avis est disponible. Les ratios par rôle excluent les réponses absentes. Le tiret indique une absence de mesure.");
  add(campaignView,"h4","Écarts par nombre de Runs distincts");
  const list=add(campaignView,"ol");
  for(const e of result.ranking)add(list,"li",condition(e.condition)+" · "+cmdbOutcomes[e.outcome]+" · "+e.runs.length+
    (e.runs.length>1?" Runs · récurrent":" Run"));
  if(!result.ranking.length)add(campaignView,"p",assessed?"Aucun écart parmi les avis évalués.":"Aucun avis évaluable.");
  for(const r of result.runs){
   const detail=add(campaignView,"details");
   add(detail,"summary",r.scenario_id+" · "+r.run_id+" · "+(r.matched===false?"Sans liaison CMDB":r.assessed?r.correct+"/"+r.assessed+" conformes":"Non évalué"));
   add(detail,"p","Smoke · "+diagnosticLabels[r.coverage.smoke]+" · Twin · "+diagnosticLabels[r.coverage.twin]+" · Reprise · "+diagnosticLabels[r.coverage.recovery]);
   for(const t of r.changes)add(detail,"p",condition(t.condition)+" · "+t.role+" · "+cmdbOutcomes[t.before]+" → "+cmdbOutcomes[t.after]+" · "+labels[t.change]);
  }
 }
 campaignStart.onclick=async()=>{
  clearCampaign();campaignStart.disabled=true;
  const token=campaignEpoch,source=campaignSource();
  try{
   const reviews=await Promise.all((await storedRuns()).map(readReview));
   if(token!==campaignEpoch||source!==campaignSource())return;
   const result=replayCampaign(reviews,source);
   drawCampaign(result);runFacts.set(campaignView,result);
  }catch{if(token===campaignEpoch)campaignView.textContent="Campagne indisponible. Vérifiez le stockage local.";}
  finally{if(token===campaignEpoch)campaignStart.disabled=false;}
 };
 async function showShelf(action="list",key=null){
  closeShelf();
  const token=shelfEpoch,owner=scope(),active=()=>token===shelfEpoch&&owner===scope();
  try{
   let change;
   if(action==="save"){
    const report=execution();
    if(!report?.scenario_id||!validReference(report,report)){
     shelfNote.textContent="Scénario et preuves vérifiables requis.";return;
    }
    const payload=JSON.stringify(report),blob=new Blob([payload]);
    if(blob.size>256*1024){shelfNote.textContent="Bilan trop volumineux pour cet historique.";return;}
    const id=await digest(blob);
    if(!active()||payload!==JSON.stringify(execution()))return;
    change=rows=>retainRun(rows,{id,payload,at:new Date().toISOString()});
   }else if(action==="delete"){
    change=rows=>rows.filter(r=>r.id!==key);
   }
   const rows=await storedRuns(change);
   if(change)clearCampaign();
   if(!active())return;
   if(action==="delete"&&savedReference===key)resetReference();
   if(change&&recentButton.getAttribute("aria-expanded")==="true")hideRecent();
   const entries=await Promise.all(rows.map(readReview));
   if(!active())return;
   shelfNote.textContent=rows.length+" / 20 bilans locaux · seuls les bilans du même scénario peuvent être comparés.";
   const now=execution();
   rows.forEach(({id,at},i)=>{
    const r=entries[i],line=document.createElement("li"),use=document.createElement("button"),remove=document.createElement("button");
    line.textContent=r?[r.scenario_id,r.run_id,new Date(at).toLocaleString("fr-FR"),r.qualification?.mode||"Sans qualification",
      r.recovery?"Reprise documentée":"Reprise non documentée"].join(" · ")+" ":"Bilan illisible ";
    use.type=remove.type="button";use.textContent="Comparer";remove.textContent="Supprimer";
    use.disabled=!r||!now||!validReference(r,now);
    use.onclick=()=>{
     if(!active())return;
     const live=execution();
     resetReference();
     if(!live||!validReference(r,live)){referenceNote.textContent="Dossier incompatible.";return;}
     savedReference=id;reference=r;compareReview(live);$("gx-reference-clear").hidden=false;
    };
    remove.onclick=()=>{if(active())showShelf("delete",id);};
    line.append(use,remove);shelf.append(line);
   });
  }catch{
   if(active())shelfNote.textContent="Historique local indisponible. L’export JSON reste accessible.";
  }
 }
 saveRun.onclick=()=>showShelf("save");
 $("gx-list-runs").onclick=()=>showShelf();
 $("gx-hide-runs").onclick=closeShelf;
 referenceFile.onchange=async()=>{
  const file=referenceFile.files[0],owner=scope();
  resetReference();
  if(!file||!owner)return;
  const token=referenceEpoch;
  try{
   if(file.size>256*1024)throw Error();
   const data=JSON.parse(await file.text());
   if(token!==referenceEpoch||owner!==scope())return;
   const now=execution();
   if(!now||!validReference(data,now))throw Error();
   reference=data;compareReview(now);$("gx-reference-clear").hidden=false;
  }catch{if(token===referenceEpoch)resetReference("Bilan refusé · vérifiez le scénario, le Run et ses preuves.");}
 };
 function updateReview(){
  const report=execution();
  pathState(report);compareReview(report);
  review.hidden=!report;reportButton.disabled=!report;tbody.replaceChildren();
  const heading=review.querySelector("summary"),note=$("gx-run-note");
  const diagnosisView=$("gx-diagnosis");
  diagnosisView.replaceChildren();
  heading.textContent="Bilan d’exécution";note.textContent="";
  if(!report){review.open=false;return;}
  const {ai,axes,status:result}=report.diagnosis;
  const title=document.createElement("h4"),list=document.createElement("ul"),hint=document.createElement("p");
  title.textContent="Justesse du diagnostic · "+diagnosticLabels[result];
  hint.textContent=(report.qualification?"IA · "+diagnosticLabels[ai.status]+" · "+ai.assessed+"/4 réponses évaluées · "+
   (ai.assessed?ai.correct+"/"+ai.assessed+" conformes":"justesse non mesurée"):"IA · aucun barème lié au dossier · justesse non mesurée")+
   ". Une citation ou un accord entre modèles ne valide pas la cause.";
  for(const axis of axes){
   const item=document.createElement("li"),label=document.createElement("strong");
   label.textContent=axis.label+" · "+diagnosticLabels[axis.status];
   item.append(label," · "+axis.detail);list.append(item);
  }
  diagnosisView.append(title,hint,list);
  const count=status=>report.checks.filter(row=>row.status===status).length;
  heading.textContent+=" · "+count("MATCH")+" concordants · "+count("MISMATCH")+" écarts · "+count("NOT_EVALUATED")+" non évalués";
  note.textContent=[report.scenario_id,report.run_id,report.incident_id,report.twin.potential_nodes.length+" nœuds potentiels",
   report.video?"Vidéo locale · "+report.video.marker_count+" repères":"Sans vidéo"].filter(Boolean).join(" · ");
  for(const row of report.checks){
   const tr=tbody.insertRow();tr.dataset.status=row.status;
   for(const value of [row.name,row.expected,row.observed,{MATCH:"Concordant",MISMATCH:"Écart",NOT_EVALUATED:"Non évalué"}[row.status]])
    tr.insertCell().textContent=value;
  }
 }
 reportButton.onclick=()=>{
  const report=execution();
  if(!report)return;
  const link=document.createElement("a");
  link.download="GAMMA-"+report.run_id+"-bilan.json";
  link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
 };
 const changes=new MutationObserver(updateReview);
 for(const id of ["gx-source","overview-context-summary","overview-modeled-values","overview-ai-cards","gamma-qualification"]){
  changes.observe($(id),{childList:true,subtree:true});
 }

 // The active Run, stored snapshots, imported report and installed catalog have separate scopes.
 function enterpriseSnapshot(report,catalog,campaign,run){
  const compare=report?.active&&catalog?(report.active===catalog.active?"MATCH":"MISMATCH"):"NOT_EVALUATED";
  const stored=campaign?{source:campaign.source,runs:campaign.runs.length,unreadable:campaign.unreadable,
   families:campaign.families,paired:campaign.families.reduce((n,f)=>n+f.paired,0)}:null;
  const current=run?{run_id:run.run_id,scenario_id:run.scenario_id,evidence:run.evidence.length,
   nodes:run.twin.potential_nodes.length,axes:Object.fromEntries(run.diagnosis.axes.map(a=>[a.key,a.status])),
   probes:run.checks.filter(c=>c.name.startsWith("Smoke · ")).map(c=>({name:c.name,status:c.status})),
   recovery_archive:run.recovery?.archive_sha256||null}:null;
  return {schema:"gamma.enterprise.v1",environment:"LAB",production_authorized:false,action_authorized:false,
   operational_decision:"DENY",l4:"HOLD",root_cause:"UNKNOWN",runtime_qualification_attested:false,
   report:report||null,catalog:catalog||null,oci_comparison:compare,stored,current};
 }
 const board=$("gx-enterprise"),boardBody=$("gx-enterprise-body");
 function snapshotNow(){
  return enterpriseSnapshot(runFacts.get($("gamma-qualification")),runFacts.get($("gamma-oci-catalog")),
    runFacts.get(campaignView),execution());
 }
 function drawEnterprise(){
  if(!board.open)return;
  const state=snapshotNow(),{report,catalog,current,stored}=state;
  const add=(parent,tag,text="",className="")=>{
   const el=document.createElement(tag);el.className=className;el.textContent=text;parent.append(el);return el;
  };
  const ratio=(n,d)=>d?n+" / "+d:"Non évalué";
  boardBody.replaceChildren();
  const grid=add(boardBody,"div","","gx-metrics");
  function tile(label,value,detail,alert=false){
   const item=add(grid,"div","",alert?"gx-attention":"");
   add(item,"span",label);add(item,"strong",value);add(item,"small",detail);
  }
  const q=report?.queue;
  tile("Scénarios SRE",report?ratio(report.sre_scenarios,report.scenarios):"Sans rapport","Au moins un contrôle évalué");
  tile("Runs CMDB",report?.cmdb?ratio(report.cmdb.assessed,report.cmdb.total):"Non évalué","Au moins un avis évalué");
  tile("File OCI",q?ratio(q.pending,q.selected):"Non chargée","Runs à revoir dans la sélection");
  tile("Régressions CMDB",q?.regressed??"Non comparé",q?.paired?q.paired+" avis comparés · "+q.fixed+" corrections":"Deux lots requis",q?.regressed>0);
  const blocks=add(boardBody,"div","","gx-blocks");
  function block(title){
   const el=add(blocks,"div","","gx-block");add(el,"h4",title);return el;
  }
  function line(parent,label,value,alert=false){
   const p=add(parent,"div","","gx-stat");add(p,"span",label);add(p,"strong",value,alert?"gx-alert":"");
  }
  const quality=block("Justesse du rapport");
  if(report){
   add(quality,"small","Révision "+report.revision.slice(0,12)+" · résultats déclarés");
   const names={SRE:"Contrôles SRE",IA:"IA",RAG:"RAG",E25:"Guides et chronologie",FULL:"CMDB avec signaux",
    MASKED:"CMDB sans signal",extended:"Incidents complexes",differential:"Diagnostics concurrents",
    CONTROL:"Témoins",MISSING:"Signal absent",CONFLICT:"Signaux contradictoires",BOTH:"Double ambiguïté"};
   for(const [key,name] of Object.entries(names)){
    const row=report.channels[key];
    if(!row&&!["IA","RAG"].includes(key))continue;
    line(quality,name,row?ratio(row.correct,row.evaluated)+(row.evaluated?" conformes":"")+" · "+row.total+" cas":"Sans rapport",
     row&&row.correct<row.evaluated);
   }
   add(quality,"small","Le ratio exclut les cas non évalués. Le total inclut tous les cas du parcours.");
  }else add(quality,"p","Charger un rapport de qualification pour consulter les résultats.");
  const oci=block("Qualification OCI");
  line(oci,"Catalogue actif",catalog?catalog.modules+" modules":"Non chargé");
  if(catalog)line(oci,"Modules de qualification",catalog.qualification);
  const drift=state.oci_comparison==="MISMATCH";
  line(oci,"Empreintes OCI",drift?"Écart de version":state.oci_comparison==="MATCH"?"Identiques":"Non comparées",drift);
  if(catalog)line(oci,"Catalogue",catalog.active.slice(7,19));
  if(report?.active)line(oci,"Rapport",report.active.slice(7,19));
  if(report?.cmdb)line(oci,"Mode CMDB",({LAB:"Collecte LAB",REPLAY:"Rejeu local",PREPARED:"Préparation"})[report.cmdb.mode]);
  add(oci,"small","La présence des modules ne valide pas leur exécution. Qualification en fonctionnement non attestée.");
  const live=block("Preuves du Run actif");
  if(current){
   add(live,"small",[current.scenario_id,current.run_id].filter(Boolean).join(" · "));
   line(live,"Preuves Core",current.evidence);
   line(live,"Nœuds potentiels",current.nodes);
   for(const [key,name] of [["twin","Dépendances Twin"],["smoke","Smoke métier"],["recovery","Rétablissement"]])
    line(live,name,diagnosticLabels[current.axes[key]],current.axes[key]==="MISMATCH");
   for(const probe of current.probes)line(live,probe.name,diagnosticLabels[probe.status],probe.status==="MISMATCH");
  }else add(live,"p","Aucun dossier actif vérifié.");
  const history=block("Campagne des bilans enregistrés");
  if(stored){
   add(history,"small",stored.runs+" Runs distincts · "+stored.unreadable+" bilans illisibles");
   for(const [key,name] of [["twin","Twin contrôlé"],["smoke","Smoke mesuré"],["recovery","Reprise mesurée"]])
    line(history,name,ratio(stored.families.reduce((n,f)=>n+f[key],0),stored.runs));
   const errors=stored.families.reduce((n,f)=>n+f.regressed,0);
   line(history,"Régressions sur avis comparés",ratio(errors,stored.paired),errors>0);
   add(history,"small","Couverture du dernier bilan de chaque Run. Un contrôle mesuré peut être en écart.");
  }else add(history,"p","Évaluer les bilans enregistrés pour afficher leur couverture.");
 }
 board.ontoggle=drawEnterprise;
 $("gx-enterprise-export").onclick=()=>{
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(snapshotNow(),null,2)],{type:"application/json"}));
  link.download="gamma-enterprise.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
 };
 for(const button of board.querySelectorAll("[data-panel]"))button.onclick=()=>show($(button.dataset.panel));
 const boardChanges=new MutationObserver(drawEnterprise);
 for(const target of [campaignView,$("gamma-oci-state"),$("gamma-qualification"),$("gx-run-note")])
  boardChanges.observe(target,{childList:true,subtree:true});
 // When Chromium exposes Capture Handle, reject a different tab, even on the same origin.
 let handle=null;
 if(supported()&&typeof navigator.mediaDevices.setCaptureHandleConfig==="function"&&window.top===window.self){
  try{
   const token=crypto.randomUUID();
   navigator.mediaDevices.setCaptureHandleConfig({handle:token,permittedOrigins:[location.origin]});
   handle=token;
  }catch{ /* Unsupported context retains the manual tab picker. */ }
 }
 // A marker can move the local playhead only. Never dispatch archived clicks.
 let generation=0,activeMark=null,loading=false;
 const archive=$("gx-archive"),position=$("gx-position");
 const nocLabels=new Map([["wall-open","NOC"],["shot-ticket","NOC · GLPI"],["wall-ticket","NOC · GLPI"],
  ["wall-mm","NOC · Mattermost"],["wall-from","NOC · Référence"],["wall-close","Retour du NOC"]]);
 const historyLabels=new Map([
  ["relay-glpi","NOC · Relais HITL"],["relay-mattermost","NOC · Reprise Mattermost"],
  ["relay-return","NOC · Décision GLPI"],["review-3","NOC · Revue GLPI nº 3"],
  ["decision-3","NOC · Refus GLPI nº 3"],["review-4","NOC · Revue GLPI nº 4"],
  ["decision-4","NOC · Validation GLPI nº 4"]
 ].map(([file,label])=>["/demo-shots/"+file+".png",label]));
 const digest=async blob=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await blob.arrayBuffer())),
  n=>n.toString(16).padStart(2,"0")).join("");
 function timeline(rows){
  const buttons=rows.map(m=>{
   const b=document.createElement("button");b.type="button";b.textContent=(m.offset_ms/1000).toFixed(1)+" s · "+m.label;
   b.onclick=()=>{preview.currentTime=m.offset_ms/1000;preview.focus();};
   return b;
  });
  marks.replaceChildren(...buttons);
  function update(){
   let i=rows.length-1;
   while(i>=0&&rows[i].offset_ms>Math.round(preview.currentTime*1000))i--;
   // P0.34 recorded the encoder startup delay in the opening marker.
   if(i<0&&rows[0]?.label==="Dossier ouvert")i=0;
   const next=buttons[i]||null;
   if(activeMark===next)return;
   activeMark?.removeAttribute("aria-current");activeMark=next;
   activeMark?.setAttribute("aria-current","time");
   position.textContent=next?"Repère actif · "+next.textContent:"";
  }
  preview.ontimeupdate=preview.onseeked=preview.onloadedmetadata=update;
  update();
 }
 archive.onchange=async()=>{
  sync();
  if(archive.disabled||!archive.files.length)return;
  const files=Array.from(archive.files),token=++generation,owner=current;
  const valid=()=>token===generation&&owner===scope();
  archive.value="";loading=true;refresh();
  status.textContent="Vérification locale du dossier et des repères…";
  try{
   const index=files.find(f=>/\.json$/i.test(f.name)),video=files.find(f=>/\.(webm|mp4)$/i.test(f.name));
   if(files.length!==2||!index||!video||!video.size||video.size>100*1024*1024||index.size>256*1024)throw Error();
   const r=JSON.parse(await index.text());
   if(!valid())return;
   const stamp=new Date(r.started_at).toISOString();
   if(stamp!==r.started_at||r.run_id!==selectedDynamicRun||r.incident_id!==overviewIncident||
     r.classification!=="LOCAL_NAVIGATION_ONLY"||r.production_authorized!==false||
     r.video!==video.name||r.video!=="GAMMA-"+r.run_id+"-"+stamp.replace(/[:.]/g,"-")+video.name.slice(video.name.lastIndexOf("."))||
     !Array.isArray(r.markers)||!r.markers.length||r.markers.length>200||
     !r.markers.every((m,i)=>Number.isSafeInteger(m.offset_ms)&&m.offset_ms>=0&&m.offset_ms<=300000&&
       (!i||m.offset_ms>=r.markers[i-1].offset_ms)&&typeof m.label==="string"&&m.label.length<=90&&m.label.trim()))throw Error();
   const legacy=!Object.hasOwn(r,"video_sha256");
   if(!legacy&&r.video_sha256!==await digest(video))throw Error();
   if(!valid())return;
   loading=false;clip=true;
   preview.onerror=()=>{if(valid())cancel("Vidéo illisible · archive fermée.");};
   preview.onloadeddata=()=>{
    if(!valid())return;
    videoInfo={video_sha256:r.video_sha256||null,marker_count:r.markers.length};
    preview.hidden=false;timeline(r.markers);updateReview();
    status.textContent="Relecture locale · "+stamp+(legacy?" · ancienne archive sans empreinte vidéo":" · empreinte vidéo concordante")+
     " · navigation seule, sans action ni valeur de preuve.";
   };
   preview.src=URL.createObjectURL(video);refresh();
  }catch{if(valid())cancel("Archive refusée · vérifiez le dossier, la vidéo et ses repères JSON.");}
 };
 for(const b of studio.querySelectorAll("[data-to]")){
  if(b.dataset.to!=="replay"&&!$(b.dataset.to))b.hidden=true;
 }
 function refresh(){
  updateReview();
  archive.disabled=!current||!!session||clip||loading;
  $("gx-clip-scope").textContent=current||"Ouvrez d’abord un dossier vérifié.";
  consent.disabled=!current||!supported();
  start.disabled=loading||consent.disabled||!consent.checked||!!session||clip;
  stop.hidden=!session?.recorder;stop.disabled=session?.recorder?.state!=="recording";
  for(const key of ["gx-relations","replay"])studio.querySelector('[data-to="'+key+'"]').disabled=!current;
 }
 function discardVideo(){
  videoInfo=null;generation++;loading=false;archive.value="";activeMark=null;position.textContent="";
  preview.onerror=preview.onloadeddata=preview.ontimeupdate=preview.onseeked=preview.onloadedmetadata=null;
  if(preview.hasAttribute("src")&&!download.hasAttribute("href"))URL.revokeObjectURL(preview.src);
  preview.pause();preview.removeAttribute("src");preview.hidden=true;preview.load();marks.replaceChildren();
  for(const link of [download,metadata]){
   if(link.hasAttribute("href"))URL.revokeObjectURL(link.href);
   link.removeAttribute("href");link.removeAttribute("download");link.hidden=true;
  }
  clip=false;
 }
 function release(stream){for(const track of stream?.getTracks()||[])track.stop();}
 function cancel(message){
  const old=session;session=null;
  if(old){
   clearTimeout(old.timer);
   if(old.recorder?.state==="recording")try{old.recorder.stop();}catch{}
   release(old.stream);old.parts.length=0;
  }
  discardVideo();consent.checked=false;status.textContent=message;refresh();
 }
 function sync(){
  const next=scope();
  if(next!==current){
   closeShelf();resetReference();current=next;review.open=false;
   cancel("Dossier modifié · capture réinitialisée.");
  }
  if(!supported()&&!clip&&!loading)status.textContent="Capture indisponible. Utilisez un navigateur compatible sur HTTPS ou localhost.";
  refresh();
 }
 const observer=new MutationObserver(sync);
 observer.observe(content,{attributes:true,attributeFilter:["hidden"]});
 observer.observe(identity,{childList:true,subtree:true,characterData:true});
 function mark(label){
  const s=session;
  if(s?.recorder?.state!=="recording"||scope()!==s.scope||s.markers.length>=200)return;
  s.markers.push({offset_ms:Math.min(300000,Math.round(performance.now()-s.began)),label});
 }
 // A selection never creates a Run. Only the explicit button calls the existing handler.
 const picker=$("gx-scenario-choice"),go=$("gx-scenario-go"),message=$("gx-scenario-message");
 const options=new WeakMap();
 let opening=false;
 const selected=()=>options.get(picker.selectedOptions[0]);
 const savedGroup="Bilans locaux",recentButton=$("gx-recent"),localPreview=$("gx-saved-preview");
 let recentEpoch=0;
 function previewSaved(){
  const r=selected()?.snapshot;
  localPreview.hidden=!r;localPreview.replaceChildren();
  if(!r)return;
  const title=document.createElement("strong"),details=document.createElement("p");
  title.textContent="Bilan local non authentifié · "+r.scenario_id+" · "+r.run_id;
  details.textContent=savedProgress(r);
  localPreview.append(title,details);
 }
 function hideRecent(){
  recentEpoch++;recentButton.setAttribute("aria-expanded","false");
  recentButton.textContent="Scénarios joués";
  studioSource(savedGroup,[]);
 }
 async function listRecent(filter=null){
  const token=++recentEpoch,owner=scope();
  recentButton.setAttribute("aria-expanded","true");
  recentButton.textContent="Masquer les bilans";
  picker.selectedIndex=0;
  studioSource(savedGroup,[]);
  try{
   const rows=await storedRuns(),entries=await Promise.all(rows.map(readReview));
   if(token!==recentEpoch||filter&&owner!==scope())return;
   const items=[];
   for(const [i,r] of entries.entries()){
    if(!r||filter&&r.scenario_id!==filter)continue;
    const {id,at}=rows[i];
    items.push({id,snapshot:r,run:r.run_id,label:r.scenario_id+" · "+r.run_id+" · "+new Date(at).toLocaleString("fr-FR")});
   }
   studioSource(savedGroup,items);
   if(items.length){
    const first=[...picker.options].find(o=>options.get(o)===items[0]);
    first.selected=true;previewSaved();buttonState();show(picker);
    message.textContent=items.length+(items.length===1?" bilan disponible":" bilans disponibles")+" · sélection locale, sans création de Run.";
   }else message.textContent=filter?"Aucun bilan lisible pour ce scénario.":"Aucun bilan local lisible.";
  }catch{if(token===recentEpoch)message.textContent="Historique local indisponible. Utilisez le bilan JSON.";}
 }
 recentButton.onclick=()=>recentButton.getAttribute("aria-expanded")==="true"?hideRecent():listRecent();
 async function openSaved(entry,compare){
  const owner=scope();
  const r=await readReview((await storedRuns()).find(row=>row.id===entry.id));
  if(!r||entry!==selected()||owner!==scope()||session||loading)throw Error();
  if(!compare){
   invalidateCatalogueContext();selectDynamicRun(r.run_id,r.incident_id);resetDynamicApproval();
   $("enterprise-run-id").value=r.run_id;
   const pending=loadContext(false,r.run_id,r.evidence),generation=contextGeneration;
   await pending;
   if(generation!==contextGeneration||entry!==selected())throw Error();
  }
  const now=execution();
  if(!now||!validReference(r,now)||!compare&&now.run_id!==r.run_id)throw Error();
  resetReference();savedReference=entry.id;reference=r;
  compareReview(now);$("gx-reference-clear").hidden=false;
  show(referenceNote);
 }
 function buttonState(){
  const entry=selected();
  const now=entry?.snapshot&&execution();
  const compare=now&&validReference(entry.snapshot,now);
  recentButton.disabled=opening;
  go.textContent=entry?.snapshot?"Relire et comparer dans Core":entry?.run?"Relire dans Core":"Lancer en LAB";
  go.disabled=!entry||opening||$("gx-launch").getAttribute("aria-busy")==="true"||!!session||loading;
  $("gx-compare-local").hidden=!entry?.snapshot;
  $("gx-compare-local").disabled=!compare||go.disabled;
  picker.disabled=opening;
 }
 function rebuild(){
  const keep=selected();
  picker.replaceChildren(new Option("Choisir un scénario",""));
  for(const [name,entries] of studioSources){
   if(!entries.length)continue;
   const group=document.createElement("optgroup");group.label=name;
   for(const entry of entries){
    const option=new Option(entry.label,entry.snapshot?"saved-"+entry.id:entry.run||entry.label);
    options.set(option,entry);group.append(option);
    if(entry===keep)option.selected=true;
   }
   picker.append(group);
  }
  message.textContent="";previewSaved();buttonState();
 }
 studioChanged=rebuild;
 rebuild();
 new MutationObserver(buttonState).observe($("gx-launch"),{attributes:true,attributeFilter:["aria-busy"]});
 picker.onchange=()=>{
  recentEpoch++;previewSaved();
  message.textContent=selected()?.run?"Lecture seule · contrôle des preuves dans Core.":"";
  buttonState();
 };
 go.onclick=()=>openSelected(false);
 $("gx-compare-local").onclick=()=>openSelected(true);
 async function openSelected(compare){
  const entry=selected();
  if(!entry||go.disabled||compare&&(!entry.snapshot||$("gx-compare-local").disabled))return;
  recentEpoch++;opening=true;buttonState();
  message.textContent=entry.run?"Vérification du dossier…":"Création du dossier…";
  try{
   if(entry.snapshot){
    await openSaved(entry,compare);
    message.textContent="Bilan comparé en lecture seule.";
    return;
   }
   const run=await entry.open();
   if(entry!==selected())return;
   const report=execution();
   if(!run||run!==report?.run_id||entry.run&&entry.run!==run)throw Error();
   message.textContent="";
   picker.selectedIndex=0;
   if(entry.run)show($("gx-path"));
  }catch{
   if(entry===selected())message.textContent="Dossier non confirmé · consultez la source avant de réessayer · DENY";
  }finally{opening=false;buttonState();}
 };
 const path=$("gx-path"),steps=[...path.querySelectorAll("button")];
 function pathState(report){
  buttonState();
  path.hidden=!report;
  if(!report){$("gx-path-title").textContent="";for(const b of steps)b.lastElementChild.textContent="";return;}
  const checks=report.checks,smoke=checks.filter(c=>c.name.startsWith("Smoke · "));
  const rated=smoke.filter(c=>c.status!=="NOT_EVALUATED");
  const source=checks.find(c=>c.name==="Générateur"||c.name==="Archive CMDB");
  const label=source?.status==="MISMATCH"?"Liaison discordante":report.generator?"Générateur":
   report.recovery?"Archive NovaShop":source?.status==="MATCH"?"Archive CMDB":"Dossier Core";
  $("gx-path-title").textContent=[label,report.scenario_id,report.run_id].filter(Boolean).join(" · ");
  const verdicts=Object.keys(report.opinions).length;
  const scores=checks.filter(c=>/^(Analyste|Critic) · /.test(c.name)&&c.status!=="NOT_EVALUATED").length;
  const gaps=checks.filter(c=>c.status==="MISMATCH").length;
  const values=[report.evidence.length+" références",
   rated.length?rated.filter(c=>c.status==="MATCH").length+" / "+smoke.length+" conformes":
    report.observation&&!report.recovery?"Charger le rapport":"Non mesuré",
   report.twin.potential_nodes.length+" nœuds potentiels",
   scores?diagnosticLabels[report.diagnosis.ai.status]+" · "+scores+"/4 IA":verdicts?verdicts+" avis non notés":"IA non évaluée",
   session?"Capture en cours":report.video?report.video.marker_count+" repères":"Facultative",
   gaps?gaps+" écarts":"Consulter",report.scenario_id?"Bilans du scénario":"Scénario absent"];
  path.querySelector('[data-step="history"]').disabled=!report.scenario_id;
  steps.forEach((b,i)=>b.lastElementChild.textContent=values[i]);
 }
 for(const button of steps)button.onclick=()=>{
  const report=execution();
  if(!report)return;
  const key=button.dataset.step;
  if(key==="history"){
   if(!opening&&report.scenario_id)listRecent(report.scenario_id);
   return;
  }
  if(key==="capture"){
   if(capture.hidden)toggle.click();else show(capture);
   return;
  }
  mark(button.firstElementChild.textContent);
  if(["proof","smoke","twin","diagnosis"].includes(key)&&$("operator-overview").dataset.stage)
   document.querySelector('.gamma-journey [data-ux="1"]').click();
  const target={proof:$("overview-evidence"),smoke:$("gx-novashop-replay")||$("gx-novashop-measurement")||review,
   twin:$("gx-relations")||$("overview-impact"),
   diagnosis:$("gx-diagnosis"),
   review}[key];
  show(target);
 };
 function show(target){
  if(!target)return;
  for(let n=target;n;n=n.parentElement)if(n.tagName==="DETAILS")n.open=true;
  target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:"center"});
 }
 for(const button of studio.querySelectorAll("[data-to]"))button.onclick=()=>{
  const key=button.dataset.to;
  if(key==="gx-capture"){
   capture.hidden=!capture.hidden;toggle.setAttribute("aria-expanded",String(!capture.hidden));
   if(!capture.hidden)show(capture);
   return;
  }
  mark(button.textContent);
  if(["gx-launch","gx-relations","replay"].includes(key)&&$("operator-overview").dataset.stage)$("gx-all").click();
  show(key==="replay"?$("gx-cmdb-phases")||$("gx-novashop-replay")||$("gx-novashop-measurement")||$("overview-timeline-open"):$(key));
 };
 document.addEventListener("click",event=>{
  if(!session)return;
  const btn=event.target.closest?.("#gx-cmdb-phases button, #gx-novashop-replay button, .gamma-journey button, #overview-timeline-open");
  const id=event.target.closest?.("button")?.id||"";
  // Read only the board selected by the NOC, never infer a ticket from a previous scene.
  const board=/^(wall-grafana|shot-\d+|link-redis)$/.test(id)&&!$("wall-native")?.hidden;
  const image=board?$("wall-image"):null;
  const ticket=image?.dataset.ticket;
  let noc=nocLabels.get(id);
  if(image?.getAttribute("src")==="/demo-shots/gamma-redis.png")noc="NOC · Grafana Redis";
  else if(ticket&&/^[234]$/.test(ticket))noc="NOC · Grafana S3 nº "+ticket;
  else if(/^link-(relay|next|view-\d+)$/.test(id))
   noc=historyLabels.get($("link-image")?.getAttribute("src"))||"NOC · Écrans associés";
  if(/^vc-(start|back|forward|step-[0-5]|branch-[12])$/.test(id)&&!$("vc-walk")?.hidden){
   const step=/^vc-([12])-([0-5])$/.exec($("vc-walk")?.dataset.step||"");
   if(step)noc="vCenter · Cas "+(step[1]==="1"?"A":"B")+" · Étape "+(Number(step[2])+1);
  }
  if(/^gd-zone-\d+$/.test(id)){
   const area=/^(payment|latency|twin)-(\d+)-(\d+)-false$/.exec($("gd-title")?.dataset.step||"");
   if(area)noc="Référence · "+({payment:"Paiement",latency:"Latence",twin:"Twin"})[area[1]]+
    " · Étape "+(Number(area[2])+1)+" · Zone "+(Number(area[3])+1);
  }
  if(noc)mark(noc);
  else if(btn&&btn.textContent.trim())mark(btn.textContent.trim().slice(0,90));
 });
 async function finish(s){
  if(session!==s)return;
  clearTimeout(s.timer);release(s.stream);
  if(scope()!==s.scope||!consent.checked||!s.bytes){cancel("Capture vide ou dossier modifié · vidéo effacée.");return;}
  const blob=new Blob(s.parts,{type:s.recorder.mimeType||"video/webm"});
  let video_sha256;
  try{video_sha256=await digest(blob);}
  catch{if(session===s)cancel("Impossible de vérifier la vidéo locale.");return;}
  if(session!==s||scope()!==s.scope)return;
  session=null;
  const name="GAMMA-"+s.run+"-"+s.started.replace(/[:.]/g,"-");
  download.href=URL.createObjectURL(blob);download.download=name+(blob.type.includes("mp4")?".mp4":".webm");
  preview.src=download.href;preview.hidden=download.hidden=false;
  const record={run_id:s.run,incident_id:s.incident,started_at:s.started,video:download.download,
   video_sha256,markers:s.markers,classification:"LOCAL_NAVIGATION_ONLY",production_authorized:false};
  metadata.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:"application/json"}));
  metadata.download=name+".json";metadata.hidden=false;
  videoInfo={video_sha256,marker_count:s.markers.length};
  timeline(s.markers);
  clip=true;status.textContent="Vidéo locale · exportez-la avant de changer de dossier. Les repères ne constituent pas une preuve.";
  capture.hidden=false;toggle.setAttribute("aria-expanded","true");refresh();show(capture);
 }
 function end(s){
  if(!s||s!==session||s.recorder?.state!=="recording")return;
  try{s.recorder.stop();stop.disabled=true;status.textContent="Finalisation de la vidéo…";}
  catch{cancel("Capture interrompue.");}
 }
 consent.onchange=()=>consent.checked?refresh():cancel("Consentement retiré · vidéo effacée.");
 clear.onclick=()=>cancel("Vidéo et repères effacés.");
 stop.onclick=()=>end(session);
 start.onclick=async()=>{
  sync();
  if(start.disabled||!current)return;
  const s=session={scope:current,run:selectedDynamicRun,incident:overviewIncident,parts:[],bytes:0,markers:[]};
  status.textContent="Autorisation en attente · choisissez cet onglet GAMMA.";refresh();
  try{
   const stream=await navigator.mediaDevices.getDisplayMedia({video:{displaySurface:"browser"},audio:false,
    preferCurrentTab:true,surfaceSwitching:"exclude",monitorTypeSurfaces:"exclude"});
   if(session!==s){release(stream);return;}
   s.stream=stream;
   const [track]=stream.getVideoTracks();
   if(scope()!==s.scope||!consent.checked||stream.getTracks().length!==1||track?.getSettings().displaySurface!=="browser"){
    cancel("Seul le partage d’un onglet sans audio est accepté.");return;
   }
   if(handle&&track.getCaptureHandle?.()?.handle!==handle){
    cancel("Onglet différent ou non identifiable · capture refusée.");return;
   }
   if(handle)track.addEventListener("capturehandlechange",()=>{
    if(session===s&&track.getCaptureHandle?.()?.handle!==handle)cancel("Onglet modifié · vidéo effacée.");
   });
   const mimeType=["video/webm;codecs=vp9","video/webm","video/mp4"].find(type=>MediaRecorder.isTypeSupported(type));
   if(!mimeType)throw Error();
   const rec=s.recorder=new MediaRecorder(stream,{mimeType});
   rec.ondataavailable=event=>{
    if(session!==s||!event.data?.size)return;
    s.bytes+=event.data.size;
    if(s.bytes>100*1024*1024){cancel("Limite de 100 Mio dépassée · vidéo effacée.");return;}
    s.parts.push(event.data);
   };
   rec.onerror=()=>{if(session===s)cancel("Erreur de capture · vidéo effacée.");};
   rec.onstop=()=>finish(s);
   track.addEventListener("ended",()=>end(s),{once:true});
   s.started=new Date().toISOString();s.began=performance.now();
   rec.start(1000);s.markers.push({offset_ms:0,label:"Dossier ouvert"});s.timer=setTimeout(()=>end(s),300000);
   status.textContent="Capture locale en cours · aucun envoi au serveur.";refresh();
  }catch{if(session===s)cancel("Capture refusée ou indisponible.");}
 };
 window.addEventListener("pagehide",()=>cancel("Capture arrêtée et effacée."));
 sync();
})();

// #1198 at 1cc68edd. The host owns Run selection and stages. Keep the NOC export last.
;(()=>{
 if(document.currentScript?.dataset.noc!=="lab")return;
 $("gx-studio").querySelector(".gx-tools").classList.add("gamma-noc-shortcuts");
const stages=["Démos","Diagnostic","Décision","Vérification","Learn"];
let guidedStage=0;
// Historical references only. Never derive paths from the API or selected Run.
const demoScreens=(()=>{
 const lab="Archive LAB · campagne 49044515561";
 const nova=[
  ["NovaShop","Catalogue","Repérez les images, descriptions et vidéos des produits qui dépendent du stockage.","novashop-1920x1080",lab],
  ["Grafana","Vue NOC","Comparez la disponibilité de la boutique, le débit et la latence P95.","grafana-novashop-1920x1080",lab],
  ["Grafana","Santé S3","Repérez la chute du signal de santé du stockage et son retour à 1.","grafana-s3-1920x1080",lab],
  ["n8n","Référence NovaShop","Le déclencheur manuel mène à la lecture du lien Run–GLPI. Le triangle signale une configuration incomplète. Aucun identifiant configuré, aucune exécution.","n8n","Éditeur n8n · Workflow inactif · CI 52759627353"],
  ["GAMMA","Chronologie S3","Autre exécution E34. Les trois médias passent de 200 à 503 puis à 200 après intervention du banc LAB.","gamma-live-run-1920x1080","Archive distincte · RUN-19956F5714E403A2 · DENY"]
 ];
 const keep=[
  ["GAMMA · Keep","Brouillon refusé","L’instance Zabbix contient un espace. Le contrôle local refuse la configuration avant tout envoi.","keep-gamma-desktop","LAB · RUN-097A0EC04559ED33 · CI 51573391357"],
  ["GAMMA · Keep","Catalogue des connecteurs","La console distingue le brouillon de la configuration enregistrée. Les connecteurs restent désactivés.","keep-named-hd","Session synthétique · CI 51573391357 · DENY"]
 ];
 const fixture="GAMMA · CI 52752640208 · simulation historique · DENY";
 const vcenter=[
  ["vCenter","Diagnostic","L’API de gestion est indisponible. Comparez les avis Analyst et Critic. La cause reste inconnue.","enterprise-proxy-1920x1080",fixture],
  ["vCenter","Cas A · 0/5","Aucune sonde ne répond après l’intervention simulée. La panne persiste.","enterprise-dossier-not-recovered-1920x1080",fixture],
  ["vCenter","Cas B · 5/5","Dans cette autre simulation, les cinq sondes répondent après l’intervention. Learn reste inéligible.","enterprise-dossier-recovered-1920x1080",fixture]
 ];
 const hints=["Comparez les signaux et les dépendances touchées.","Examinez la décision Policy avant toute demande.","Comparez les observations avant et après intervention.","Consultez les références historiques disponibles."];
 const refs=new Map([["payment",4],["latency",1],["ENTERPRISE_DATACENTER_V3/NAS_1",1]]);
 function reference(key,i){
  if(!(i>=1 && i<=refs.get(key)))return null;
  const variant=key.includes("/")?"twin":key;
  const title={payment:"Paiement ralenti",latency:"Pic de latence",twin:"Twin NAS_1"}[variant];
  return ["GAMMA",title+" · "+stages[i],hints[i-1],"guided-1920-"+variant+"-"+i,"Exemple simulé · CI 52039306350 · indépendant du Run actif"];
 }
 const latency=[
  reference("latency",1),
  ["GLPI","Ticket de latence","Consultez le ticket AIOPS-V3-CI-TICKET et son suivi. Cet exemple indépendant n’a pas été créé par le Run affiché.","glpi","GLPI 12.0.2 · Ticket synthétique #1 · CI 52759325327"]
 ];
 $("gx-launch").insertAdjacentHTML("beforeend",`
 <div id="gx-stories"><button type="button" id="gx-nova" aria-haspopup="dialog"><strong>NovaShop · Incident S3</strong> Grafana → n8n → GAMMA <span>5 captures →</span></button>
 <button type="button" id="gx-vcenter" aria-haspopup="dialog"><strong>vCenter · API indisponible</strong> Comparer les deux résultats <span>3 captures →</span></button>
 <button type="button" id="gx-keep" aria-haspopup="dialog"><strong>Keep · Connecteurs</strong> Brouillon et catalogue <span>2 captures →</span></button>
 <button type="button" id="gx-itsm" aria-haspopup="dialog"><strong>Latence · Ticket GLPI</strong> Diagnostic et suivi <span>2 captures →</span></button></div>`);
 $("gx-all").insertAdjacentHTML("beforebegin",'<button type="button" id="gx-shot" aria-haspopup="dialog" hidden>Capture de référence</button>');
 document.body.insertAdjacentHTML("beforeend",`
 <style>
 #gx-stories{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
 #operator-overview #gx-stories button{display:grid;grid-template-columns:1fr auto;text-align:left;align-items:center;gap:6px;width:100%;margin:12px 0 0;padding:13px 20px;background:#112d50;color:#dcecff;border:0;border-radius:12px;font-size:15px}
 #operator-overview #gx-stories button:hover{background:#214978}
 #gx-stories strong{grid-column:1/-1;color:white;font-size:17px}#gx-stories span{margin-left:auto;color:#95f0de;font-weight:650}
 #gx-stories span{white-space:nowrap}
 #gx-viewer #gx-choice button[aria-pressed=true]{color:#102441;background:#b4f1de}
 #gx-choice{display:flex;gap:8px;margin-right:auto}
 #gx-viewer #gx-ticket{padding:10px 14px;background:#1b3d60;border-radius:8px;margin-bottom:10px;color:#e1efff}
 #gx-viewer:has(#gx-ticket:not([hidden])) #gx-frame{height:calc(88vh - 200px)}
 #gx-shot[hidden],#gx-viewer [hidden]{display:none!important}
 #gx-viewer{padding:18px 22px;width:min(94vw,1750px);border:0;border-radius:16px;background:#102441;color:white;box-sizing:border-box}
 #gx-viewer::backdrop{background:#051325c9}
 #gx-viewer .gx-row{display:flex;align-items:center;gap:12px}
 #gx-viewer button{margin:0;background:#254568;color:white;border:1px solid #6c89a9;border-radius:8px;padding:8px 14px;cursor:pointer}
 #gx-viewer button:disabled{opacity:.5;cursor:default}
 #gx-viewer #gx-forward{background:#b4f1de;color:#123443}
 #gx-viewer #gx-title{font-size:21px;margin-right:auto}
 #gx-viewer #gx-caption{margin:10px 0;color:#e2edff;font-size:16px}
 #gx-origin{margin-right:auto;color:#b4f1de}
 #gx-frame{overflow:auto;background:#09172a;border-radius:8px;margin-bottom:14px;height:calc(88vh - 135px);display:grid;place-items:center}
 #gx-frame img{width:100%;height:100%;object-fit:contain;min-height:0;min-width:0}
 #gx-frame.zoom img{width:auto;height:auto;max-width:none;max-height:none;justify-self:safe center;align-self:safe center}
 </style>
 <dialog id="gx-viewer" aria-labelledby="gx-title" aria-describedby="gx-caption">
  <div class="gx-row"><strong id="gx-title" aria-live="polite"></strong><button id="gx-zoom">Taille réelle</button><button id="gx-close" autofocus>Fermer</button></div>
  <div id="gx-caption"></div><div id="probe-strip" hidden></div>
  <div id="gx-ticket" hidden>Reçus historiques distincts · RUN-AA9E10DF0C1BDAC1 · GLPI #2 ouvert · n8n a référencé le ticket sans soumettre d’intervention.</div><div id="gx-frame"></div>
  <div class="gx-row"><span id="gx-origin"></span><div id="gx-choice" role="group" aria-label="Comparer les cas vCenter" hidden>
   <button id="gx-diagnosis">Diagnostic</button><button id="gx-down">Cas A · 0/5</button><button id="gx-up">Cas B · 5/5</button>
  </div><button id="gx-back">← Précédent</button><button id="gx-forward">Suivant →</button></div>
 </dialog>`);
 const viewer=$("gx-viewer"),frame=$("gx-frame"),shot=$("gx-shot");
 let key=null,index=0,slides=[];
 function zoom(on){
  frame.classList.toggle("zoom",on);
  $("gx-zoom").textContent=on?"Ajuster":"Taille réelle";
  frame.scrollTo(0,0);
 }
 function show(list,n){
  if(!list[n])return;
  slides=list;index=n;
  const [app,title,caption,file,origin]=slides[n];
  $("gx-title").textContent=(n+1)+" / "+list.length+" · "+app+" · "+title;
  $("gx-caption").textContent=caption;
  $("gx-origin").textContent=origin;
  const guidedEntry=/^guided-1920-(payment|latency|twin)-([1-4])$/.exec(file);
  const guidedTarget=guidedEntry?guidedEntry[1]+":"+(Number(guidedEntry[2])-1):list===latency&&n===1?"latency:1":"";
  const linkEntry=list===keep?"keep"+n:list===nova&&n===3?"workflow":"";
  $("wall-from").hidden=!linkEntry&&!guidedTarget&&list!==vcenter&&(list!==nova||n>2);
  $("wall-from").value=linkEntry||guidedTarget||((list===vcenter?"vc":"")+n);
  $("wall-from").textContent=linkEntry?"NOC · Intégrations":guidedTarget?"NOC · Parcours":list===vcenter?"NOC · vCenter":n===0?"NOC · Avant la panne":"NOC · Incident S3";
  $("probe-strip").hidden=list!==vcenter||n===0;
  if(list===vcenter&&n>0){
   $("probe-strip").replaceChildren();
   for(const [label,hits] of [["Avant",5],["Incident",0],["Après",n===2?5:0]]){
    const block=document.createElement("div");
    block.append(label+" · "+hits+"/5");
    for(let i=0;i<5;i++){
     const cell=document.createElement("i");
     cell.style.background=i<hits?"#54e4c6":"#ff7189";
     block.append(cell);
    }
    $("probe-strip").append(block);
   }
  }
  $("gx-ticket").hidden=list!==nova||n!==2;
  $("gx-choice").hidden=list!==vcenter;
  for(const [i,id] of ["gx-diagnosis","gx-down","gx-up"].entries()){
   $(id).setAttribute("aria-pressed",String(list===vcenter&&i===n));
  }
  $("gx-back").hidden=$("gx-forward").hidden=list.length===1;
  const focused=document.activeElement;
  $("gx-back").disabled=n===0;
  $("gx-forward").disabled=n===list.length-1;
  // A disabled boundary button loses keyboard focus in Chromium.
  if(viewer.open && (focused===$("gx-forward") || focused===$("gx-back")) && focused.disabled){
   $(n===0?"gx-forward":"gx-back").focus({preventScroll:true});
  }
  zoom(false);
  const img=new Image();
  img.alt=app+" · "+title;
  img.onerror=()=>{if(frame.firstChild===img)frame.textContent="Capture indisponible pour cette étape.";};
  frame.replaceChildren(img);
  img.src="/demo-shots/"+file+".png";
  if(!viewer.open)viewer.showModal();
 }
 $("gx-vcenter").onclick=$("gx-diagnosis").onclick=()=>show(vcenter,0);
 $("gx-down").onclick=()=>show(vcenter,1);
 $("gx-up").onclick=()=>show(vcenter,2);
 // Called only after enterpriseHistoryView has checked the complete dossier.
 window.appendVcenterReference=(result,incident,verdict,successes)=>{
  if(incident!=="VCENTER_API_DOWN"||!((verdict==="RECOVERED"&&successes===5)||(verdict==="NOT_RECOVERED"&&successes===0)))return;
  const button=document.createElement("button");
  button.type="button";
  button.textContent="Comparer avec la capture simulée · "+verdict;
  button.setAttribute("aria-haspopup","dialog");
  button.onclick=()=>show(vcenter,verdict==="RECOVERED"?2:1);
  result.append(button);
 };
 $("gx-itsm").onclick=()=>show(latency,0);
 $("gx-keep").onclick=()=>show(keep,0);
 const preview=$("keep-config-preview");
 if(preview){
  preview.insertAdjacentHTML("beforeend",'<button type="button" id="gx-keep-help" aria-haspopup="dialog">Voir les exemples Keep</button>');
  $("gx-keep-help").onclick=()=>show(keep,0);
 }
 $("gx-nova").onclick=()=>show(nova,0);
 shot.onclick=()=>show(key==="latency"&&guidedStage===1?latency:[reference(key,guidedStage)],0);
 $("gx-back").onclick=()=>show(slides,index-1);
 $("gx-forward").onclick=()=>show(slides,index+1);
 $("gx-close").onclick=()=>viewer.close();
 $("gx-zoom").onclick=()=>zoom(!frame.classList.contains("zoom"));
 viewer.addEventListener("keydown",event=>{
  if(event.key==="ArrowLeft"||event.key==="ArrowRight"){
   event.preventDefault();show(slides,index+(event.key==="ArrowRight"?1:-1));
  }
 });
 return {
  bind(value){key=value;},
  sync(i){
   if(viewer.open)viewer.close();
   frame.replaceChildren();
   shot.hidden=!reference(key,i);
   shot.textContent=key==="latency"&&i===1?"Voir GAMMA et GLPI":"Capture de référence";
   // The active guide owns its instructions.
  }
 };
})();


 window.gammaReferences={bind:demoScreens.bind,stage(i){guidedStage=i;demoScreens.sync(i);}};
 new MutationObserver(()=>{
  if($("gx-source").hidden){demoScreens.bind(null);demoScreens.sync(0);}
 }).observe($("gx-source"),{attributes:true,attributeFilter:["hidden"]});
})();
// Only reviewed LAB snapshots and synthetic fixture inputs enter this renderer.
// No measurements are inferred from the current incident selection.
(()=>{
 const data=[{"name": "S3 · Panne", "rows": [[[200, 10.638], [200, 9.569], [200, 8.601]], [[503, 11.088], [503, 6.991], [503, 10.525]], [[200, 9.709], [200, 8.37], [200, 9.443]]]}, {"name": "S3 · Latence", "rows": [[[200, 9.555], [200, 8.741], [200, 8.047]], [[200, 812.787], [200, 812.891], [200, 812.723]], [[200, 10.822], [200, 9.447], [200, 8.505]]]}, {"name": "Redis · Cache", "rows": [[[200, 15.158], [201, 18.175]], [[200, 19.505], [201, 17.905]], [[200, 14.833], [200, 15.335]]]}, {"name": "S3 · Objet absent", "rows": [null, [[404, 10.444], [200, 8.702], [200, 9.621]], null]}];
 const phases=["Avant","Incident","Après"];
 const colors=["#54d7ff","#af95ff","#f9bf66"];
 const green="#54e4c6",red="#ff7189",amber="#ffbe61";
 const ids=["RUN-AA9E10DF0C1BDAC1","RUN-7D7467F3E5D1AB57","NOVASHOP_REDIS_DOWN","RUN-AA13C79BD7899E99"];
 const findings=[
  "Les trois médias renvoient 503. Le catalogue répond 200 et la commande de test est créée avec le code 201. La panne touche la lecture des médias.",
  "Les trois médias restent accessibles. Chaque lecture dépasse 800 ms pendant le ralentissement, alors que le catalogue répond en 14,55 ms.",
  "Le signal de santé Redis passe de 1 à 0 puis revient à 1. Le catalogue répond pendant la panne et la commande de test est acceptée. Après le test, la commande est relue.",
  "Seule l’image manque. La description et la vidéo répondent 200. La sonde du stockage reste disponible. Cette vue ne contient que les mesures de l’incident."
 ];
 const label=n=>n.toLocaleString("fr-FR",{maximumFractionDigits:2});
 const ratio=(n,total,color)=>`<svg viewBox="0 0 82 82" aria-hidden="true">
  <circle cx="41" cy="41" r="32" fill="none" stroke="#283c54" stroke-width="8"/>
  <circle cx="41" cy="41" r="32" fill="none" stroke="${color}" stroke-width="8" pathLength="100" stroke-dasharray="${n*100/total} 100" transform="rotate(-90 41 41)"/>
  <text x="41" y="46" text-anchor="middle" fill="${color}" font-size="16" font-weight="700">${Math.round(100*n/total)}%</text></svg>`;
 function bars(values,color){
  const max=Math.max(...values,1);
  return `<svg viewBox="0 0 92 70" aria-hidden="true">${values.map((v,i)=>{
   const h=v===null?0:Math.max(3,56*v/max);
   return `<rect x="${7+30*i}" y="${64-h}" width="19" height="${h}" rx="4" fill="${color}" opacity="${i===phase?1:.4}"/>`;
  }).join("")}</svg>`;
 }
 const metric=(title,val,sub,color,icon)=>`<div class="tile metric"><div><div class="label">${title}</div><b style="color:${color}">${val}</b><div class="muted">${sub}</div></div>${icon}</div>`;
 const svg=(children,desc,w=780)=>`<svg class="plot" role="img" aria-label="${desc}" viewBox="0 0 ${w} 245">${children}</svg>`;
 function chart(rows){
  const max=Math.max(...rows.filter(Boolean).flat().map(x=>x[1]));
  const cap=[12,15,20,25,50,100,200,500,900,1000].find(x=>x>=max)||max;
  let s=`<defs>${colors.map((c,i)=>`<linearGradient id="bar-${i}" x2="0" y2="1"><stop stop-color="${c}"/><stop offset="1" stop-color="${c}" stop-opacity=".24"/></linearGradient>`).join("")}</defs>`;
  for(let i=0;i<=4;i++){
   const y=202-44*i;
   s+=`<path d="M56 ${y}H765" stroke="#31435b" stroke-dasharray="4 5"/><text x="46" y="${y+5}" font-size="14" text-anchor="end" fill="#9eb3cd">${label(cap*i/4)}</text>`;
  }
  rows.forEach((row,i)=>{
   const x=172+234*i;
   if(i===phase)s+=`<rect x="${x-111}" width="222" y="4" height="236" rx="12" fill="#65e5ff" opacity=".055"/>`;
   s+=`<text x="${x}" y="230" text-anchor="middle" fill="${i===phase?green:'#aac1de'}" font-size="16">${phases[i]}</text>`;
   if(!row){s+=`<text x="${x}" y="116" fill="#91a2bc" text-anchor="middle">Non mesuré</text>`;return;}
   row.forEach(([code,v],j)=>{
    const cx=x+(j-(row.length-1)/2)*67,h=Math.max(v/cap*176,2);
    s+=`<rect x="${cx-22}" y="${202-h}" width="44" height="${h}" rx="4" fill="url(#bar-${j})"><title>HTTP ${code} · ${v} ms</title></rect><text x="${cx}" y="${194-h}" fill="${colors[j]}" font-size="15" font-weight="600" text-anchor="middle">${label(v)}</text>`;
   });
  });
  return svg(s,"Durées HTTP en millisecondes par phase, erreurs comprises");
 }
 function topology(row,names,dependency){
  const node=(x,y,w,name,detail,c)=>`<g transform="translate(${x},${y})"><rect y="-29" width="${w}" height="58" fill="#101e32" rx="12" stroke="${c}" stroke-opacity=".7"/><circle cx="17" cy="-7" r="4" fill="${c}"/><text x="30" y="-2" font-size="16" font-weight="650" fill="#ecf4ff">${name}</text><text x="30" y="18" font-size="14" fill="${c}">${detail}</text></g>`;
  const link=(x,y,end,ey,c)=>`<path d="M${x} ${y} C${x+58} ${y} ${end-58} ${ey} ${end} ${ey}" stroke="${c}" stroke-width="2.5" fill="none" opacity=".72"/><circle cx="${end}" cy="${ey}" r="4" fill="${c}"/>`;
  let s=link(138,121,231,121,dependency[1])+node(2,121,136,"NovaShop","Parcours","#6cccf8")+node(231,121,154,scene===2?"Redis":"Stockage S3",dependency[0],dependency[1]);
  row.forEach(([code,v],j)=>{
   const y=121+(j-(row.length-1)/2)*84,c=code>=400?red:v>800?amber:green;
   s+=link(385,121,487,y,c)+node(487,y,180,names[j],`${code} · ${label(v)} ms`,c);
  });
  return svg(s,"Dépendances du scénario et résultats des requêtes",670);
 }

 let scene=1,phase=1;
 const toolbar=document.querySelector(".gamma-noc-shortcuts");
 if(!toolbar||!$("gx-zoom"))return;
 toolbar.insertAdjacentHTML("afterbegin",'<button type="button" aria-haspopup="dialog" id="wall-open">▥  Tableaux NOC</button>');
 $("gx-zoom").insertAdjacentHTML("beforebegin",'<button type="button" id="wall-from" hidden>Analyser dans le NOC</button>');
 document.body.insertAdjacentHTML("beforeend",`<style>#operator-overview .gamma-noc-intro{background:radial-gradient(ellipse at 92% 10%,#134f62,transparent 58%),linear-gradient(110deg,#08162e,#112948);border:1px solid #24415b;border-radius:14px}
#operator-overview .gamma-noc-shortcuts{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#operator-overview #wall-open,#gx-viewer #wall-from{background:#60ebcd;color:#072d36;border:0;margin:0;padding:9px 16px;font-weight:750;border-radius:7px;cursor:pointer}
#wall{--a:#54e4c6;--sub:#9db1ca;--edge:#283b54;--hot:#ff7189;--warn:#ffbe61;--panel:#101e32;width:100vw;height:100dvh;max-width:none;max-height:none;box-sizing:border-box;margin:0;padding:clamp(16px,2.1vh,28px) 2.3vw;border:0;background:radial-gradient(ellipse at 70% 0,#102d42,transparent 55%),#07111f;color:#f2f6ff;font:clamp(14px,.89vw,18px)/1.35 system-ui,sans-serif;font-variant-numeric:tabular-nums;overflow:auto;color-scheme:dark}
#wall::backdrop{background:#07111f}
#wall *{box-sizing:border-box}
#wall [hidden]{display:none!important}
#wall .bar,#wall .pair,#wall .tools,#wall .keys{display:flex;align-items:center;gap:.8em}
#wall .bar{justify-content:space-between}
#wall .mono{font:600 .8em ui-monospace,monospace;letter-spacing:.07em;color:var(--sub)}
#wall .brand{font-weight:750;letter-spacing:-.04em;font-size:1.55em}
#wall .muted{color:var(--sub)}
#wall button,#wall a{color:#c6d6eb;border:1px solid #344d6a;border-radius:9px;background:#132339;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;padding:.58em .93em;margin:0;white-space:nowrap;min-height:0}
#wall button:hover:enabled,#wall a:hover{background:#1b3c53;color:white}
#wall button[aria-pressed=true]{color:var(--a);border-color:#3ba994;background:#10383f}
#wall button:disabled{opacity:.42;cursor:default}
#wall button:focus-visible,#wall a:focus-visible{outline:2px solid #fff;outline-offset:3px}
#wall #wall-grafana{color:#ffc47d;border-color:#805638;background:#35291f}
#wall .tools{gap:.42em}
#wall .switch{margin:1.1em 0;flex-wrap:wrap;gap:.55em}
#wall .switch button{border-radius:24px;padding:.55em 1.15em}
#wall .pill{color:#8cdde6;background:#0d3445;border-radius:5px;font-size:.78em;letter-spacing:.08em;padding:.46em .7em;font-weight:750}
#wall .stats,#wall .graphs,#wall .lower{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1em;margin-bottom:1em}
#wall .graphs{grid-template-columns:1.15fr 1fr}
#wall .lower{grid-template-columns:1.15fr 1fr;margin-bottom:.6em}
#wall .tile{min-width:0;background:linear-gradient(125deg,#14274088,transparent 65%),var(--panel);border:1px solid var(--edge);border-radius:16px;padding:1.05em 1.25em;overflow:hidden}
#wall .metric{display:flex;align-items:center;justify-content:space-between;background:linear-gradient(125deg,#13253c,#101e32)}
#wall .metric b{display:block;font-size:clamp(29px,2.25vw,48px);letter-spacing:-.05em;line-height:1.22;margin:.07em 0}
#wall .metric svg{width:26%;max-height:86px}
#wall .label{font-size:.92em;color:#aac0db;font-weight:550}
#wall .title{font-weight:700;font-size:1.1em;letter-spacing:-.015em}
#wall .plot{width:100%;height:clamp(194px,25.2vh,360px);display:block;margin:.5em 0}
#wall .keys{font-size:.86em;gap:1.25em;color:#ccdaee}
#wall .keys i{display:inline-block;width:.65em;height:.65em;border-radius:3px;margin-right:.45em}
#wall .map{background-image:radial-gradient(#29425980 1px,transparent 1px);background-size:18px 18px}
#wall .cells{display:grid;gap:6px;grid-template-columns:1.2fr repeat(3,1fr);align-items:center;margin-top:.7em}
#wall .cells>div{padding:.44em .35em;border-radius:6px;text-align:center;font-size:.86em}
#wall .cells>div:nth-child(4n+1){text-align:left;color:#c9d8eb}
#wall .focus{box-shadow:inset 0 0 0 1px currentColor}
#wall .note{font-size:1.04em;line-height:1.48;margin:.75em 0;color:#dbe7fb;max-width:76ch}
#wall .rail{border-left:3px solid var(--a);padding-left:1em}
#wall .foot{font-size:.84em;color:var(--sub);flex-wrap:wrap}
#wall .foot a{font-size:.96em;padding:.42em .68em}
#wall #link-next{background:#74edcf;color:#07221e;font-weight:700}
#wall #link-relay{color:#65f0d7;border-color:#368a84;background:#103d42}
#wall #link-steps button em{font:600 .8em ui-monospace,monospace;color:#85b6df;margin-right:.8em}
#wall #link-record strong{display:block;font-size:1.75em;margin:.2em 0;color:var(--warn)}
#wall #link-record code{display:block;color:#9fdcff;font-size:.94em;margin-top:.36em}
#wall #link-record small{display:block;color:var(--a);margin-top:.7em}
#wall #link-steps button{display:block;text-align:left;width:100%;margin-top:.45em;padding:.5em .8em}
#wall #link-note{font-size:.92em;line-height:1.42}
#wall #link-frame{margin:.75em 0;border-radius:8px;overflow:auto;max-height:68vh}
#wall #link-image{width:100%;display:block}
#wall #link-frame.zoom #link-image{width:auto;max-width:none}
#wall .gd-layout{display:grid;grid-template-columns:23% minmax(0,1fr);gap:1em}
#wall .gd-side{display:flex;flex-direction:column;gap:.8em}
#wall .gd-side .tile{padding:1em}
#wall .gd-side .note{font-size:.96em;margin-bottom:0}
#wall #gd-values{margin-top:.7em}
#wall #gd-values strong{font-size:1.55em;color:var(--warn)}
#wall #gd-values small{display:block;color:#b9c9de;margin-top:.7em}
#wall .gd-track{background:#243951;border-radius:.3em;margin:.4em 0 .65em;overflow:hidden}
#wall .gd-track i{height:.52em;display:block;border-radius:.3em}
#wall #gd-steps button{margin-top:.6em;display:flex;align-items:center;gap:1em;width:100%;text-align:left}
#wall #gd-steps button span{font:600 .88em ui-monospace,monospace;color:#85abce}
#wall .gd-main{align-self:start;padding:.8em}
#wall #gd-inspect{margin-top:.7em;font-size:.88em}
#wall #gd-next{background:#63e7ca;color:#071b29;border-color:#63e7ca}
#wall #gd-detail{margin:1em 0;min-height:44vh}
#wall .gd-window{background:#071423;border:1px solid var(--edge);padding:1em;border-radius:12px}
#wall #gd-focus{display:block;width:100%;height:34vh;overflow:hidden}
#wall #gd-question{margin:1.2em 0 .45em;color:var(--a);text-transform:uppercase}
#wall #gd-answer{font-size:1.16em;max-width:62em}
#wall #gd-frame{margin:.75em 0;border-radius:8px;overflow:auto;max-height:61vh}
#wall #gd-image{width:100%;height:61vh;object-fit:contain;display:block}
#wall #gd-frame.zoom #gd-image{height:auto;width:auto;max-width:none}
#wall .vc-grid{display:grid;grid-template-columns:20% 1fr;gap:1em;height:70vh}
#wall #vc-nav{display:grid;gap:.65em;margin-top:1.6em}
#wall #vc-nav button{text-align:left;padding:1em}
#wall .vc-main{display:grid;grid-template-rows:auto auto 1fr auto;min-height:0;gap:1.2em;padding:1.6em}
#wall .vc-main h2{margin:.35em 0;font-size:1.85em;letter-spacing:-.03em}
#wall .vc-tally{min-width:11em;text-align:right}
#wall #vc-reading{display:block;font-size:2em}
#wall #vc-dots{display:flex;gap:.4em}
#wall #vc-dots i{flex:1;height:.5em;background:currentColor;border-radius:4px}
#wall .vc-window{min-height:0;background:#091627;border:1px solid var(--edge);border-radius:12px;padding:1em}
#wall #vc-focus{display:block;width:100%;height:100%;overflow:hidden}
#wall #vc-forward,#wall #vc-start{background:#63e7ca;color:#071b29;border-color:#63e7ca}
#wall #vc-cases{display:grid;grid-template-columns:1fr 1fr;gap:1em;margin:1em 0}
#wall .vc-case{white-space:normal;text-align:left;padding:.9em 1.25em}
#wall .vc-case[aria-pressed=true]{border-color:#5acff9;background:linear-gradient(110deg,#133954,#11273e);color:white}
#wall .vc-result{display:grid;grid-template-columns:1fr 5.3em;gap:2em;align-items:center;margin-top:.7em}
#wall .vc-row,#wall .vc-leds{display:grid;align-items:center;gap:.45em}
#wall .vc-row{grid-template-columns:5em 1fr 2.4em;font-size:.95em;line-height:1.75}
#wall .vc-leds{grid-template-columns:repeat(5,1fr)}
#wall .vc-leds i{height:.68em;border-radius:4px}
#wall .vc-row b{text-align:right}
#wall #vc-image{display:block;max-height:49vh;max-width:100%;margin:.8em auto;border-radius:10px}
#wall #vc-caption{max-width:54vw}
#wall #wall-replay{margin:1em 0}
#wall #trace-speed{font:inherit;color:#b8ede7;background:#132339;border:1px solid #344d6a;border-radius:9px;padding:.5em}
#wall #trace-play{min-width:6em;color:var(--a)}
#wall #trace-reading{border-left:3px solid var(--a);padding-left:.8em}
#wall .trace{display:grid;grid-template-columns:12em 1fr 8em;align-items:center;gap:1em;padding:.35em 1em;border-bottom:1px solid var(--edge)}
#wall .trace svg{display:block;width:100%;height:clamp(42px,5.8vh,92px);overflow:hidden;cursor:crosshair}
#wall .trace b{text-align:right;font-size:1.15em}
#wall .trace small{color:var(--sub);display:block}
#wall .trace input{width:100%;margin:.7em 0;accent-color:var(--a);cursor:ew-resize}
#wall .trace input:focus-visible{outline:2px solid white}
#wall .timeline{margin-top:.7em;background:#0b192c;border:1px solid var(--edge);border-radius:14px;overflow:hidden}
#wall .timeline>div:last-child{border-bottom:0}
#wall .jump{flex-wrap:wrap;margin-top:.85em}
#wall .jump button{font-size:.92em}
#wall .measure{padding:.75em 0 .25em;font-size:.92em;color:#bbd1e5}
#wall #wall-native .bar{margin-bottom:.55em}
#wall #wall-native img{max-height:73vh}
#wall #wall-image{display:block;max-height:78vh;max-width:100%;margin:auto;border-radius:9px}
#wall .native{margin:1em 0;text-align:center}
@media(max-height:940px){#wall .tile{padding:.8em 1em}#wall .switch{margin:.75em 0}#wall .plot{height:23.5vh}}
#run-bars:not([hidden]),#probe-strip:not([hidden]){display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px;border-radius:10px;background:#102441;color:#d9e8fc;align-items:center;padding:12px 20px;margin:6px 0;font-size:15px}
#run-bars>div>div{background:#324965;border-radius:5px;margin-top:5px}
#run-bars i{display:block;height:8px;border-radius:5px;background:#54e4c6}
#run-bars>div:last-child i{background:#ffbb5e}
#probe-strip>div{display:flex;align-items:center;gap:6px}
#probe-strip i{height:9px;flex:1;border-radius:3px}
#gx-viewer:has(#probe-strip:not([hidden])) #gx-frame{height:calc(88vh - 200px)}
</style>
 <dialog id="wall" aria-label="NOC des scénarios de démonstration">
  <div class="bar">
   <div class="pair"><svg width="48" height="48" viewBox="0 0 48 48" aria-hidden="true"><rect width="48" height="48" rx="14" fill="#144355"/><path d="M6 25H15L20 12 27 36 32 21 35 25H42" stroke="#55eed4" fill="none" stroke-width="3" stroke-linejoin="round"/></svg>
    <div><div class="mono">GAMMA &nbsp; / &nbsp; CENTRE DE CONDUITE</div><div class="brand" id="wall-brand">NovaShop · Supervision</div></div>
    <span class="pill">ARCHIVE LAB</span>
   </div>
   <div class="tools"><button id="wall-mm">Mattermost</button><button id="wall-integrations">Intégrations</button><button id="wall-guide">Parcours</button><button id="wall-switch">vCenter</button><button id="wall-history">Chronologie</button><button id="wall-grafana">◉ &nbsp; Vue Grafana</button><button id="wall-close" autofocus>Fermer &nbsp; ×</button></div>
  </div>
  <div id="wall-links" hidden>
   <div class="bar switch"><div class="tools" role="group" aria-label="Dossier de démonstration">
    <button id="link-0">S3 · Panne</button><button id="link-3">S3 · Objet absent</button><button id="link-1">S3 · Latence</button><button id="link-redis">Redis · Grafana ↗</button><button id="link-4">Keep · Connecteurs</button>
   </div><span class="mono" id="link-origin"></span></div>
   <div class="gd-layout">
    <div class="gd-side">
     <div class="tile" id="link-record"></div>
     <div class="tile"><div class="mono" id="link-label">ÉCRANS ASSOCIÉS</div><div id="link-steps"></div></div>
     <div class="tile"><div id="link-note" class="rail" aria-live="polite"></div></div>
    </div>
    <div class="tile gd-main"><div class="bar"><span class="title" id="link-title"></span><div class="tools"><button id="link-next" hidden>Étape suivante →</button><button id="link-relay" hidden>Revoir le relais HITL</button><button id="link-zoom">Taille réelle</button></div></div>
     <div id="link-frame"><img alt="" id="link-image"></div>
     <div class="bar foot"><span id="link-source"></span><span id="link-export"></span><span>LAB · Lecture seule · Production DENY</span></div>
    </div>
   </div>
  </div>
  <div id="wall-guided" hidden>
   <div class="bar switch"><div class="tools" aria-label="Parcours" role="group">
    <button id="gd-payment">Paiement ralenti</button><button id="gd-latency">Pic de latence</button><button id="gd-twin">Twin · NAS_1</button></div>
    <div class="tools"><button id="gd-board">Comparer dans Grafana</button><a download href="/noc/gamma-guided.json">↓ JSON Grafana</a></div>
   </div>
   <div class="gd-layout">
    <div class="gd-side">
     <div class="tile"><div class="mono" id="gd-metric"></div><div id="gd-values"></div></div>
     <div class="tile"><div class="mono">PARCOURS DE DÉMONSTRATION</div><div id="gd-steps"></div></div>
     <div class="tile"><div class="mono">À RETENIR</div><div class="note rail" aria-live="polite" id="gd-note"></div></div>
    </div>
    <div class="tile gd-main">
     <div class="bar"><span class="title" id="gd-title"></span><div class="tools"><button id="gd-prev">← Précédent</button><button id="gd-next">Suivant →</button><button id="gd-zoom">Taille réelle</button></div></div>
     <div class="tools" id="gd-inspect"><button id="gd-all">Capture complète</button><span id="gd-zones" class="tools"></span></div>
     <div id="gd-detail" hidden>
      <div class="gd-window"><svg id="gd-focus" role="img"><defs><clipPath id="gd-clip"><rect id="gd-rect"/></clipPath></defs><image id="gd-crop" clip-path="url(#gd-clip)" width="1920" height="1080"/></svg></div>
      <div class="mono" id="gd-question"></div><div id="gd-answer"></div>
     </div>
     <div id="gd-frame"><img alt="" id="gd-image"></div>
     <div class="bar foot"><span id="gd-source"></span><span>Simulation · Production DENY</span></div>
    </div>
   </div>
  </div>
  <div id="wall-vc" hidden>
   <div id="vc-walk" hidden>
    <div class="bar switch"><div class="tools"><button id="vc-branch-1">Cas A</button><button id="vc-branch-2">Cas B</button><span class="muted">Deux simulations indépendantes</span></div>
     <div class="tools"><button id="vc-full">Dossier complet</button><button id="vc-exit">Retour à la vue initiale</button></div></div>
    <div class="vc-grid">
     <div class="tile"><div class="mono">VCENTER_API_DOWN</div><div id="vc-nav"></div></div>
     <div class="tile vc-main">
      <div class="bar"><div><div id="vc-position" class="mono"></div><h2 id="vc-step-title" aria-live="polite"></h2></div>
      <div class="vc-tally"><span class="muted" id="vc-state"></span><strong id="vc-reading"></strong><div id="vc-dots"></div></div></div>
      <div class="rail" id="vc-explain"></div>
      <div class="vc-window"><svg id="vc-focus" role="img"><defs><clipPath id="vc-clip"><rect id="vc-rect"/></clipPath></defs><image clip-path="url(#vc-clip)" id="vc-crop" width="1556" height="728"/></svg></div>
      <div class="bar"><span class="mono">EXTRAIT E36 · CI 52752640208</span><div class="tools"><button id="vc-back">← Précédent</button><button id="vc-forward">Étape suivante →</button></div></div>
     </div>
    </div>
    <div class="bar foot"><span>Mesures archivées · 5 sondes par phase</span><span>Lecture seule · Production DENY</span></div>
   </div>
   <div id="vc-summary">
   <div id="vc-cases"></div>
   <div class="bar"><span id="vc-caption" class="rail" aria-live="polite"></span>
    <div class="tools"><button id="vc-start">Parcours guidé</button><button id="vc-0">Diagnostic IA</button><button id="vc-3">Vue Grafana</button><a download href="/noc/gamma-vcenter.json">↓ JSON Grafana</a></div>
   </div>
   <img id="vc-image" alt="Dossier vCenter">
   <div class="bar foot"><span>E36 · 52752640208 · Simulations indépendantes · Production DENY</span><span>Par dossier · 4 preuves initiales + 3 de comparaison · Cause inconnue · Learn inéligible</span></div>
  </div>
  </div>
  <div id="wall-shop">
  <div id="wall-explore">
   <div class="bar switch"><div class="tools" role="group" aria-label="Scénario">${data.map((d,i)=>`<button id="wall-s${i}">${d.name}</button>`).join("")}</div>
    <div class="tools" role="group" aria-label="Phase"><button id="wall-ticket" hidden></button>${phases.map((d,i)=>`<button id="wall-p${i}">${d}</button>`).join("")}</div></div>
   <div id="wall-body"></div>
  </div>
  <div id="wall-replay" hidden></div>
  <div id="s3-files" hidden>
   <a id="s3-file-redis" download href="/noc/gamma-redis.json">↓ JSON Redis</a>
   <a id="s3-file-2" download href="/noc/gamma-s3-2.json">↓ JSON S3 nº 2</a>
   <a id="s3-file-3" download href="/noc/gamma-s3-3.json">↓ JSON S3 nº 3</a>
   <a id="s3-file-4" download href="/noc/gamma-s3-4.json">↓ JSON S3 nº 4</a>
  </div>
  <div id="wall-native" class="native" hidden>
   <div class="bar"><span class="pill">GRAFANA 12.1.1 · CAPTURES LAB</span>
    <div class="tools"><button id="shot-3">S3 · Panne</button><button id="shot-4">S3 · Objet absent</button><button id="shot-5">S3 · Latence</button><button id="shot-6">Redis</button><button id="shot-0">Archive CSV</button><button id="shot-1">NovaShop</button><button id="shot-2">Core</button><button id="shot-ticket" hidden></button><span id="shot-export"></span></div>
   </div><img id="wall-image" alt="Grafana"></div>
  <div class="bar foot"><span id="wall-source"></span>
   <div class="tools">Télécharger pour Grafana
    <a download href="/noc/gamma-archive.json">Archive</a><a download href="/noc/gamma-shop-noc.json">NovaShop · Prometheus</a><a download href="/noc/gamma-core-noc.json">Core · Prometheus</a>
   </div></div>
  </div>
 </dialog>`);
 const wall=$("wall");
 function render(){
  const {rows,name}=data[scene],row=rows[phase],redis=scene===2;
  $("wall-ticket").hidden=!tickets[scene]||phase!==1;
  $("wall-ticket").textContent=tickets[scene]?"GLPI nº "+tickets[scene][0]+" ↗":"";
  $("wall-ticket").onclick=()=>linkOpen(scene);
  const names=redis?["Catalogue",phase===2?"Relecture":"Commande"]:["Image","Description","Vidéo"];
  const values=row.map(r=>r[1]),ok=row.filter(r=>r[0]<400).length,failed=row.length-ok;
  const peak=Math.max(...values),avg=values.reduce((n,x)=>n+x,0)/values.length;
  const dep=phase!==1?["Hors incident",green]:[["Indisponible",red],["Lecture lente",amber],["Indisponible",red],["Accessible",green]][scene];
  const anomaly=failed?red:peak>800?amber:green;
  data.forEach((s,i)=>$("wall-s"+i).setAttribute("aria-pressed",String(i===scene)));
  phases.forEach((s,i)=>{
   $("wall-p"+i).disabled=!rows[i];
   $("wall-p"+i).setAttribute("aria-pressed",String(i===phase));
  });
  const matrix=names.map((n,j)=>`<div>${redis&&j===1?"Commande / relecture":n}</div>`+rows.map((r,i)=>{
   if(!r)return "<div>—</div>";
   const [status,ms]=r[j],c=status>=400?red:ms>800?amber:green;
   return `<div class="${phase===i?"focus":""}" style="color:${c};background:${c}17">${status} · ${label(ms)} ms</div>`;
  }).join("")).join("");
  $("wall-body").innerHTML=`<div class="stats">
   ${metric("Réponses HTTP 2xx",ok+" / "+row.length,phases[phase]+" · échantillon",failed?red:green,ratio(ok,row.length,failed?red:green))}
   ${metric("Temps maximal",label(peak)+" ms",names[values.indexOf(peak)],anomaly,bars(rows.map(r=>r&&Math.max(...r.map(x=>x[1]))),anomaly))}
   ${metric("Temps moyen",label(avg)+" ms","Erreurs comprises",colors[0],bars(rows.map(r=>r&&r.reduce((n,x)=>n+x[1],0)/r.length),colors[0]))}
   ${metric("Erreurs HTTP",failed,failed?"Code "+row.find(r=>r[0]>=400)[0]:"Aucun code 4xx ou 5xx",failed?red:green,bars(rows.map(r=>r&&r.filter(x=>x[0]>=400).length),failed?red:green))}
  </div>
  <div class="graphs"><div class="tile">
   <div class="bar"><span class="title">Temps de réponse</span><span class="mono">MILLISECONDES</span></div>
   ${chart(rows)}
   <div class="keys">${names.map((n,i)=>`<span><i style="background:${colors[i]}"></i>${redis&&i===1?"Commande puis relecture":n}</span>`).join("")}</div>
  </div><div class="tile map"><div class="bar"><span class="title">Dépendances du scénario</span><span class="mono">${phases[phase].toUpperCase()}</span></div>
   ${topology(row,names,dep)}
   <div class="keys"><span><i style="background:${green}"></i>Réponse 2xx</span><span><i style="background:${amber}"></i>Plus de 800 ms</span><span><i style="background:${red}"></i>Échec</span></div>
  </div></div>
  <div class="lower"><div class="tile"><div class="bar"><span class="title">Résultats des sondes</span><span class="mono">HTTP &nbsp; / &nbsp; DURÉE</span></div>
   <div class="cells"><div></div>${phases.map(p=>`<div class="muted">${p}</div>`).join("")}${matrix}</div>
  </div><div class="tile"><div class="bar"><span class="title">Lecture de l’incident</span><span class="mono">${ids[scene]}</span></div>
   <div class="rail note">${findings[scene]}</div><div class="muted">${redis?"Après le test, la durée de relecture remplace celle de création.":"Les mesures concernent trois requêtes de test, sans estimation du nombre de clients touchés."}</div>
  </div></div>`;
 }
 // Aligned Prometheus range queries from one disposable campaign. Each point
 // is an evaluation on the same interval, never a new probe or live action.
 const replay={"S3":[1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,0.0,0.0,0.0,0.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0],"Redis":[1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,0.0,0.0,0.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0],"API":[0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,1.0,1.0,1.0,1.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0],"Media":[200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,503.0,503.0,503.0,200.0,200.0,404.0,404.0,200.0,200.0,200.0,200.0,200.0,200.0,504.0,504.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,504.0,504.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0,200.0],"Runs":[0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0],"Evidence":[0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0,3.0],"Services":[5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0,5.0]};
 const incidentRuns=[["S3 indisponible", "RUN-1AB68816086D30E4"], ["Objet absent", "RUN-34B4EB03B8F37A6C"], ["Latence S3", "RUN-C7FBBB827FB15FF0"]];
 const lanes=[
  ["Redis","Cache","Disponibilité",1,green],
  ["S3","Stockage S3","Disponibilité",1,green],
  ["Media","Médias","Code HTTP maximal",600,colors[0]],
  ["API","API NovaShop","Injection d’erreur",1,amber],
  ["Runs","Core","Runs enregistrés",3,colors[1]],
  ["Evidence","Evidence","Preuves enregistrées",Math.max(...replay.Evidence),colors[0]],
  ["Services","Collecte","Cibles accessibles",5,green]
 ];
 const last=replay.S3.length-1;
 const elapsed=i=>"+"+String(Math.floor(i*3/60)).padStart(2,"0")+":"+String(i*3%60).padStart(2,"0");
 const points=[
  ["Avant",0],["Redis",replay.Redis.indexOf(0)],["S3",replay.S3.indexOf(0)],
  ["HTTP 404",replay.Media.indexOf(404)],["HTTP 504",replay.Media.indexOf(504)],
  ["Core",replay.Runs.indexOf(3)],["Erreur API",replay.API.indexOf(1)],["Fin",last]
 ].filter(([,i])=>i>=0).sort((a,b)=>a[1]-b[1]);
 function anomaly(id,v){
  if(id==="Media")return v>=400;
  if(id==="API")return v>0;
  if(id==="Services")return v<5;
  return (id==="S3"||id==="Redis")&&v===0;
 }
 function lane([id,title,unit,cap,c]){
  const values=replay[id];
  const y=v=>55-48*v/cap;
  const path=values.map((v,i)=>i?"H"+(1000*i/last)+"V"+y(v):"M0 "+y(v)).join(" ");
  const bands=values.map((v,i)=>anomaly(id,v)?'<rect x="'+(1000*i/last)+'" width="'+(1000/last)+'" height="60" fill="#ff7189" opacity=".22"/>':"").join("");
  return '<div class="trace"><div>'+title+'<small>'+unit+'</small></div><svg aria-hidden="true" viewBox="0 0 1000 60" preserveAspectRatio="none">'+
   '<path d="M0 55H1000M0 31H1000M0 7H1000" stroke="#1c3550"/>'+bands+
   '<path d="'+path+' V58H0Z" fill="'+c+'" opacity=".12"/><path d="'+path+'" stroke="'+c+'" fill="none" stroke-width="2.3" vector-effect="non-scaling-stroke"/>'+
   '<line class="cursor" y1="0" y2="60" stroke="white" opacity=".75" vector-effect="non-scaling-stroke"/></svg><b id="read-'+id+'"></b></div>';
 }
 let cursor=null,timer=null;
 function stop(){
  if(timer===null)return;
  clearInterval(timer);
  timer=null;
  $("trace-play").textContent="▶ Lire";
 }
 function play(){
  if(timer!==null)return stop();
  if(cursor===last)seek(0);
  $("trace-play").textContent="Ⅱ Pause";
  timer=setInterval(()=>{
   seek(cursor+1);
   if(cursor===last)stop();
  },3000/Number($("trace-speed").value));
 }
 function reading(i){
  if(!replay.Redis[i])return "Redis indisponible · La sonde médias répond HTTP "+replay.Media[i]+".";
  if(!replay.S3[i])return "Stockage S3 indisponible · Réponse maximale des sondes médias HTTP "+replay.Media[i]+".";
  if(replay.Media[i]===404)return "HTTP 404 · Une ressource manque alors que la sonde S3 reste disponible.";
  if(replay.Media[i]===504)return "HTTP 504 · Délai dépassé sur les médias. La sonde S3 reste disponible.";
  if(replay.API[i])return "Test API distinct · Injection d’erreur active sur une réplique.";
  if(replay.Runs[i]===3)return "Core · Trois Runs S3 publiés ensemble et "+replay.Evidence[i]+" preuves enregistrées.";
  return "Redis et S3 accessibles · Les sondes médias répondent HTTP "+replay.Media[i]+".";
 }
 function seek(i){
  cursor=i;
  $("trace-reading").textContent=reading(i);
  $("trace-board").textContent="Grafana · "+(replay.Runs[i]===3&&!replay.API[i]?"Core":"NovaShop");
  $("trace-slider").setAttribute("aria-valuetext",elapsed(i)+" · "+reading(i));
  $("trace-slider").value=i;
  $("trace-clock").textContent=elapsed(i);
  for(const line of document.querySelectorAll("#wall-replay .cursor")){
   line.setAttribute("x1",1000*i/last);line.setAttribute("x2",1000*i/last);
  }
  for(const [id] of lanes){
   const v=replay[id][i],out=$("read-"+id);
   out.textContent=id==="S3"||id==="Redis"?(v?"Disponible":"En panne"):
    id==="API"?(v?"Active":"Inactive"):id==="Services"?v+" / 5":id==="Media"?"HTTP "+v:String(v);
   out.style.color=anomaly(id,v)?red:green;
  }
  $("trace-runs").hidden=replay.Runs[i]!==3;
  points.forEach(([,pos],n)=>$("jump-"+n).setAttribute("aria-pressed",String(pos===i)));
 }
 function selectInstant(i){
  stop();
  seek(i);
 }
 function timeline(){
  const target=$("wall-replay");
  target.innerHTML='<div class="bar"><span class="title">De l’incident aux preuves</span><div class="tools"><button id="trace-start" aria-label="Retour au début">↤ Début</button><button id="trace-play">▶ Lire</button><select id="trace-speed" aria-label="Vitesse de lecture"><option value="1">×1</option><option value="3">×3</option><option value="6" selected>×6</option></select><span class="mono">PROMETHEUS · PAS DE 3 S · '+elapsed(last)+'</span></div></div>'+
   '<div class="jump tools">'+points.map(([name,pos],n)=>'<button id="jump-'+n+'">'+name+' &nbsp; '+elapsed(pos)+'</button>').join("")+'</div>'+
   '<div class="timeline">'+lanes.map(lane).join("")+
   '<div class="trace"><label for="trace-slider">Instant sélectionné</label><input id="trace-slider" type="range" min="0" step="1" max="'+last+'"><b id="trace-clock"></b></div></div>'+
   '<div class="bar measure"><strong id="trace-reading"></strong><button id="trace-board"></button></div>'+
   '<div id="trace-runs" class="bar mono">'+incidentRuns.map(([label,id])=>'<span>'+label+' · '+id+'</span>').join("")+'</div>';
  for(const plot of target.querySelectorAll("svg")){
   plot.onclick=e=>{
    const rect=plot.getBoundingClientRect();
    selectInstant(Math.max(0,Math.min(last,Math.round(last*(e.clientX-rect.left)/rect.width))));
   };
  }
  points.forEach(([,pos],n)=>$("jump-"+n).onclick=()=>selectInstant(pos));
  $("trace-slider").oninput=e=>selectInstant(Number(e.target.value));
  $("trace-start").onclick=()=>selectInstant(0);
  $("trace-play").onclick=play;
  $("trace-speed").onchange=()=>{if(timer!==null){stop();play();}};
  $("trace-board").onclick=()=>native(true,false,replay.Runs[cursor]===3&&!replay.API[cursor]?2:1);
  // Separate campaign. Match the first observed signal, never copy a Run or timestamp.
  const signals=[replay.S3.indexOf(0),replay.Media.indexOf(504),replay.Redis.indexOf(0),replay.Media.indexOf(404)];
  seek(cursor??(phase===0?0:phase===2?last:signals[scene]));
 }

 const shots=[
  ["Archive CSV","/demo-shots/grafana-noc.png"],
  ["NovaShop","/demo-shots/gamma-shop-noc-0.png"],
  ["Core","/demo-shots/gamma-core-noc-0.png"],
  ["S3 · Panne","/demo-shots/gamma-s3-2.png",2],
  ["S3 · Objet absent","/demo-shots/gamma-s3-3.png",3],
  ["S3 · Latence","/demo-shots/gamma-s3-4.png",4],
  ["Redis · Commandes","/demo-shots/gamma-redis.png"]
 ];
 function source(prom){
  $("wall-source").textContent="Campagne "+(prom?"52804505439":"49044515561")+" · Mesures archivées · Production DENY";
 }
 function boardDownload(target,tid){
  target.replaceChildren();
  if(!tid)return;
  const a=$("s3-file-"+tid).cloneNode(true);
  a.removeAttribute("id");
  target.append(a);
 }
 function picture(n){
  source(n===1||n===2);
  const tid=shots[n][2];
  $("wall-image").dataset.ticket=tid||"";
  $("shot-ticket").hidden=!tid;
  if(tid){
   const selected=[0,3,1][tid-2];
   if(scene!==selected){scene=selected;phase=1;cursor=null;render();}
   $("wall-source").textContent="CI 49044515561 · GLPI nº "+tid+" · Lecture seule";
   $("shot-ticket").textContent="Ticket nº "+tid+" →";
   $("shot-ticket").onclick=()=>linkOpen(selected);
  }
  if(n===6){
   if(scene!==2){scene=2;phase=1;render();}
   cursor=null;
   $("wall-source").textContent="CI 49044515561 · Redis · Chronologie distincte (CI 52804505439)";
  }
  boardDownload($("shot-export"),n===6?"redis":tid);
  $("wall-image").alt="Grafana · "+shots[n][0];
  $("wall-image").src=shots[n][1];
  shots.forEach((_,i)=>$("shot-"+i).setAttribute("aria-pressed",String(n===i)));
 }
 wall.addEventListener("close",stop);
 document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
 function native(on,history=false,board=0){
  stop();
  $("wall-explore").hidden=on||history;
  $("wall-native").hidden=!on;
  $("wall-replay").hidden=!history;
  $("wall-grafana").textContent=on?"← Scénarios":"◉  Vue Grafana";
  $("wall-history").textContent=history?"← Scénarios":"Chronologie";
  source(history);
  if(on)picture(board);
  if(history)timeline();
  wall.scrollTop=0;
 }
 // E36 fixtures are independent. The diagnostic is not a trace of either dossier.
 const vcShots=[
  ["Diagnostic IA","/demo-shots/enterprise-proxy-1920x1080.png"],
  ["Cas A · Panne persistante","/demo-shots/enterprise-dossier-not-recovered-1920x1080.png"],
  ["Cas B · API rétablie","/demo-shots/enterprise-dossier-recovered-1920x1080.png"],
  ["Grafana · Comparaison","/demo-shots/grafana-vcenter.png"]
 ];
 function vcCase(n){
  const final=n===1?0:5,c=final?green:red;
  const rows=[5,0,final].map((hits,i)=>
   '<span class="vc-row"><span>'+["Avant","Incident","Après"][i]+'</span><span class="vc-leds" aria-hidden="true">'+
   ('<i style="background:'+(hits?green:red)+'"></i>').repeat(5)+'</span><b>'+hits+'/5</b></span>').join("");
  return '<button class="tile vc-case" id="vc-'+n+'"><span class="bar"><span class="title">'+vcShots[n][0]+'</span><span class="mono" style="color:'+c+'">'+(final?"RECOVERED":"NOT_RECOVERED")+'</span></span>'+
   '<span class="vc-result"><span>'+rows+'</span>'+ratio(final,5,c)+'</span></button>';
 }
 const vcSteps=[
  ["Référence","Les cinq sondes répondent","Avant l’incident, les cinq contrôles de l’API de gestion réussissent. Ce point de départ est commun aux deux simulations.",[20,477,742,60]],
  ["Incident","L’API de gestion ne répond plus","Les cinq contrôles échouent. Cette observation concerne l’API de gestion. Elle ne prouve pas une panne des machines virtuelles.",[20,477,742,87]],
  ["Analyse IA","La cause reste inconnue","Analyst et Critic confirment l’observation. Le dossier contient quatre preuves initiales. Aucun des deux avis ne démontre la cause de la panne.",[18,331,749,126]],
  ["Intervention","Le LAB simule une restauration","Le dossier consigne la fin de la restauration simulée du proxy HTTP de gestion. La fin de cette étape ne prouve pas que le service répond.",[788,331,750,126]],
  ["Vérification","","",[18,473,750,135]],
  ["Preuves","Quatre preuves initiales, trois de comparaison","Les deux références de Run sont celles du dossier affiché. L’identité du Worker reste non attestée. Learn reste inéligible dans les deux cas.",[788,473,750,135]]
 ];
 let vcSelected=3,vcBranch=1,vcIndex=0;
 function vcDetail(i){
  vcIndex=i;
  const [name,title,description,box]=vcSteps[i],a=vcBranch===1;
  const outcome=a?"Aucune sonde ne répond. La panne persiste malgré la fin de l’intervention simulée.":"Les cinq sondes répondent à nouveau. Ce résultat ne démontre pas la cause du rétablissement.";
  $("vc-step-title").textContent=i===4?(a?"Panne persistante":"API rétablie"):title;
  $("vc-explain").textContent=i===4?outcome:description;
  $("vc-position").textContent="CAS "+(a?"A":"B")+"   /   ÉTAPE "+(i+1)+" SUR 6   ·   "+name.toUpperCase();
  $("vc-focus").setAttribute("viewBox",box.join(" "));
  ["x","y","width","height"].forEach((key,j)=>$("vc-rect").setAttribute(key,box[j]));
  $("vc-focus").setAttribute("aria-label","Extrait du dossier "+(a?"A":"B")+" · "+name);
  $("vc-crop").setAttribute("href",vcShots[vcBranch][1]);
  $("vc-reading").textContent=i===0?"5 / 5":i<4?"0 / 5":a?"0 / 5":"5 / 5";
  $("vc-reading").style.color=i===0||(!a&&i>=4)?green:red;
  $("vc-state").textContent=i===0?"Avant la panne":i<4?"Pendant la panne":"Après intervention";
  $("vc-dots").innerHTML=Array.from({length:5},()=>'<i></i>').join("");
  $("vc-dots").style.color=$("vc-reading").style.color;
  $("vc-back").disabled=i===0;
  $("vc-forward").textContent=i===5?"Comparer dans Grafana →":"Étape suivante →";
  vcSteps.forEach((s,j)=>$("vc-step-"+j).setAttribute("aria-pressed",String(j===i)));
  for(const b of [1,2])$("vc-branch-"+b).setAttribute("aria-pressed",String(b===vcBranch));
  $("vc-walk").dataset.step="vc-"+vcBranch+"-"+i;
 }
 function vcWalk(on){
  $("vc-summary").hidden=on;$("vc-walk").hidden=!on;
  if(on){vcBranch=vcSelected===2?2:1;vcDetail(0);}
 }
 $("vc-nav").innerHTML=vcSteps.map(([label],i)=>'<button id="vc-step-'+i+'">0'+(i+1)+' · '+label+'</button>').join("");
 vcSteps.forEach((s,i)=>$("vc-step-"+i).onclick=()=>vcDetail(i));
 for(const b of [1,2])$("vc-branch-"+b).onclick=()=>{vcBranch=b;vcDetail(vcIndex);};
 $("vc-start").onclick=()=>vcWalk(true);
 $("vc-back").onclick=()=>vcDetail(vcIndex-1);
 $("vc-forward").onclick=()=>vcIndex<5?vcDetail(vcIndex+1):vcShow(3);
 $("vc-full").onclick=()=>vcShow(vcBranch);
 $("vc-exit").onclick=()=>vcShow(vcSelected);
 function vcShow(n){
  vcSelected=n;vcWalk(false);
  const labels=[
   "Diagnostic indépendant · Analyst et Critic ont examiné le candidat. La cause reste inconnue.",
   "Cas A · Aucune réponse après l’action simulée sur le proxy de gestion.",
   "Cas B · Les cinq sondes répondent après l’action simulée. Learn reste inéligible.",
   "Graphique des deux simulations · Chaque groupe représente cinq sondes par phase."
  ];
  for(let i=0;i<4;i++)$("vc-"+i).setAttribute("aria-pressed",String(i===n));
  $("vc-caption").textContent=labels[n];
  $("vc-image").alt=vcShots[n][0];
  $("vc-image").src=vcShots[n][1];
 }
 // Only exact captures from the guided fixtures. No selection writes to the live guide.
 const guidedCases={
  payment:[
   ["Diagnostic","/demo-shots/guided-1920-payment-1.png","La latence quadruple. Les trois nœuds sont potentiellement touchés. La cause reste inconnue."],
   ["Décision","/demo-shots/guided-1920-payment-2.png","Policy affiche UNKNOWN / DENY. Aucune simulation de décision demandée et aucune cible LAB vérifiée."],
   ["Vérification","/demo-shots/guided-1920-payment-3.png","Rétablissement non vérifié. Aucun suivi autonome consulté et aucune mesure après intervention dans cette capture."],
   ["Learn","/demo-shots/guided-1920-payment-4.png","Aucun historique consulté dans cet exemple. Une résolution passée ne prouve pas le rétablissement du service."]
  ],
  latency:[
   ["Diagnostic","/demo-shots/guided-1920-latency-1.png","Deux preuves de latence simulée. La topologie seule ne démontre pas une panne."],
   ["Ticket GLPI","/demo-shots/glpi.png","Le ticket synthétique nº 1 illustre le suivi dans GLPI. Il provient d’une autre campagne et ne correspond pas au Run affiché."]
  ],
  twin:[
   ["Diagnostic","/demo-shots/guided-1920-twin-1.png","Le périmètre initial contient un nœud et deux dépendances sont exposées. Aucune mesure de latence propre à NAS_1 dans cette capture."]
  ]
 };
 const gdBoard=["Comparaison des diagnostics","/demo-shots/grafana-guided.png","Les trois diagnostics sont indépendants. Les barres de latence ne concernent que Paiement et Pic de latence."];
 let guideKey="payment",guideIndex=0,comparing=false;
 const gdNames={payment:"Paiement",latency:"Pic de latence",twin:"Twin NAS_1"};
 const gdAreas={
  diagnostic:[
   ["Périmètre",321,530,750,277,"Un nœud initial et deux dépendances délimitent un périmètre potentiel. Une dépendance ne prouve pas une panne."],
   ["Hypothèse",1080,530,755,275,"Le diagnostic provient des règles. La cause reste inconnue et la capture ne montre aucune revue LLM liée à cette sélection."]
  ],
  decision:[
   ["Décision Policy",320,350,930,260,"UNKNOWN / DENY. Aucune simulation de décision n’a été demandée. Le contrôle humain porte uniquement sur une simulation."],
   ["Cible LAB",320,667,1480,260,"Aucune cible LAB vérifiée. Le dossier ne démontre ni approbation ni exécution."]
  ],
  verify:[
   ["Suivi",320,362,1130,308,"Aucun suivi autonome n’a été consulté pour ce Run. Une soumission ne suffit pas à démontrer le rétablissement."],
   ["Mesures",320,693,950,225,"Les archives de composants n’ont pas été consultées. Aucune mesure après intervention n’est disponible ici."]
  ],
  learn:[["Historique",320,363,870,267,"Aucun historique de résolution n’a été consulté pour cette sélection. Les références du LAB ne donnent aucun droit d’action."]],
  ticket:[["Ticket nº 1",439,138,695,317,"Le ticket et son suivi sont des exemples GLPI indépendants. Aucun lien avec le Run de latence n’est établi."]]
 };
 let gdAreasNow=[];
 function gdFocus(index){
  const on=index>=0;
  $("gd-frame").hidden=on;
  $("gd-detail").hidden=!on;
  $("gd-zoom").hidden=on;
  $("gd-all").setAttribute("aria-pressed",String(!on));
  gdAreasNow.forEach((a,i)=>$("gd-zone-"+i).setAttribute("aria-pressed",String(i===index)));
  $("gd-note").textContent=comparing?gdBoard[2]:guidedCases[guideKey][guideIndex][2];
  $("gd-title").dataset.step=guideKey+"-"+guideIndex+"-"+index+"-"+comparing;
  if(!on)return;
  const [label,x,y,w,h]=gdAreasNow[index];
  $("gd-focus").setAttribute("viewBox",[x,y,w,h].join(" "));
  $("gd-focus").setAttribute("aria-label","Extrait de la capture · "+label);
  ["x","y","width","height"].forEach((key,j)=>$("gd-rect").setAttribute(key,[x,y,w,h][j]));
  $("gd-crop").setAttribute("href",$("gd-image").getAttribute("src"));
  $("gd-question").textContent=label;
  $("gd-answer").textContent=gdAreasNow[index][5];
 }
 $("gd-all").onclick=()=>gdFocus(-1);
 $("gd-prev").onclick=()=>gdSelect(guideIndex-1);
 $("gd-next").onclick=()=>guideIndex+1<guidedCases[guideKey].length?gdSelect(guideIndex+1):gdSelect(guideIndex,true);
 function gdZoom(on){
  $("gd-frame").className=on?"zoom":"";
  $("gd-frame").scrollTop=$("gd-frame").scrollLeft=0;
  $("gd-zoom").textContent=on?"Ajuster":"Taille réelle";
 }
 function gdSelect(i,board=false){
  guideIndex=i;comparing=board;
  const [name,path]=board?gdBoard:guidedCases[guideKey][i];
  const ticket=guideKey==="latency"&&i===1&&!board;
  $("gd-image").alt=name;
  $("gd-image").src=path;
  $("gd-title").textContent=board?"Grafana · Comparaison des diagnostics":ticket?"GLPI · Exemple indépendant":gdNames[guideKey]+" · "+name;
  $("gd-prev").hidden=board||i===0;
  $("gd-next").hidden=board;
  $("gd-next").textContent=i+1<guidedCases[guideKey].length?"Suivant →":"Synthèse Grafana →";
  $("gd-inspect").hidden=board;
  gdAreasNow=board?[]:ticket?gdAreas.ticket:[gdAreas.diagnostic,gdAreas.decision,gdAreas.verify,gdAreas.learn][i];
  $("gd-zones").innerHTML=gdAreasNow.map((a,j)=>'<button id="gd-zone-'+j+'">'+a[0]+'</button>').join("");
  gdAreasNow.forEach((_,j)=>$("gd-zone-"+j).onclick=()=>gdFocus(j));
  $("gd-values").parentElement.hidden=ticket;
  gdFocus(-1);
  $("gd-source").textContent=ticket?"Ticket indépendant · CI 52759325327":"Données simulées · CI 52039306350";
  $("gd-board").textContent=board?"Retour à la capture":"Comparer dans Grafana";
  guidedCases[guideKey].forEach((_,j)=>$("gd-step-"+j).setAttribute("aria-pressed",String(!board&&i===j)));
  gdZoom(false);
 }
 function gdOpen(key,i=0){
  vcenterView(false);
  guideKey=key;
  $("wall-guided").hidden=false;
  $("wall-shop").hidden=$("wall-history").hidden=$("wall-grafana").hidden=true;
  $("wall-brand").textContent="Démos · Diagnostic et suivi";
  $("wall-guide").textContent="← NovaShop";
  for(const k of Object.keys(guidedCases))$("gd-"+k).setAttribute("aria-pressed",String(k===key));
  $("gd-metric").textContent=key==="twin"?"TWIN · INSTANT 1":"LATENCE SIMULÉE · DIAGNOSTIC";
  $("gd-values").innerHTML=(key==="twin"?'<strong>NAS_1</strong><small>1 nœud initial · 2 dépendances</small>':
   '<div class="bar"><strong>× 4</strong><span>+120 ms</span></div>'+
   [40,160].map((v,n)=>'<small>'+(n?"Incident":"Référence")+' · '+v+' ms</small><div class="gd-track"><i style="width:'+100*v/160+'%;background:'+(n?red:green)+'"></i></div>').join(""))+
   '<small>'+(key==="latency"?2:4)+' preuves · 3 nœuds potentiels</small>';
  $("gd-steps").innerHTML=guidedCases[key].map(([label],n)=>'<button id="gd-step-'+n+'"><span>0'+(n+1)+'</span>'+label+'</button>').join("");
  guidedCases[key].forEach((_,n)=>$("gd-step-"+n).onclick=()=>gdSelect(n));
  gdSelect(i);
 }
 for(const key of Object.keys(guidedCases))$("gd-"+key).onclick=()=>gdOpen(key);
 $("gd-zoom").onclick=()=>gdZoom($("gd-frame").className!=="zoom");
 $("gd-board").onclick=()=>gdSelect(guideIndex,!comparing);
 $("wall-guide").onclick=()=>$("wall-guided").hidden?gdOpen("payment"):vcenterView(false);
 // Receipt keys from #1042, indexed by the same scene as the NovaShop metrics.
 // Redis has no matching handoff. The GLPI latency fixture #1 belongs to another CI.
 const tickets={
  0:[2,"EVD-C22B5DAF901ED1D5",1,"/demo-shots/glpi-s3-2.png","Stockage indisponible · 0 sur 1"],
  3:[3,"EVD-DD01C92922FACC73",1,"/demo-shots/glpi-s3-3.png","Objet absent · indicateur à 1"],
  1:[4,"EVD-7FBF4F0DE2791545",2,"/demo-shots/glpi-s3-4.png","Latence · 811 ms pour un seuil de 500 ms"]
 };
 const keepViews=[
  ["GAMMA · Contrôle local","/demo-shots/keep-gamma-desktop.png","Le nom de l’instance Zabbix contient un espace. Le contrôle local refuse le brouillon avant son envoi.","RUN-097A0EC04559ED33 · 3 preuves"],
  ["Keep · Catalogue","/demo-shots/keep-named-hd.png","La session de test vérifie le rejet des révisions périmées et la prévention des doubles sauvegardes. Aucun fournisseur activé.","Portail Keep · session synthétique"]
 ];
 function linkZoom(on){
  $("link-frame").className=on?"zoom":"";
  $("link-frame").scrollTop=$("link-frame").scrollLeft=0;
  $("link-zoom").textContent=on?"Ajuster":"Taille réelle";
 }
 function linkOpen(k,step=0){
  const keep=k===4;
  if(!keep&&!tickets[k])return;
  vcenterView(false);
  $("wall-links").hidden=false;
  $("wall-shop").hidden=$("wall-history").hidden=$("wall-grafana").hidden=true;
  $("wall-brand").textContent=keep?"Keep · Connecteurs":"NovaShop · Suivi des incidents";
  $("wall-integrations").textContent="← NovaShop";
  $("link-origin").textContent=keep?"KEEP · CI 51573391357":"REÇUS GLPI ET N8N · CI 49044515561";
  for(const id of [0,3,1,4])$("link-"+id).setAttribute("aria-pressed",String(k===id));
  let views=keepViews;
  if(keep){
   $("link-record").innerHTML='<div class="mono">CONFIGURATION LAB</div><strong>3 fournisseurs</strong><div>3 aperçus locaux</div><small>Brouillon invalide refusé</small>';
  }else{
   const [tid,ev,count,png,signal]=tickets[k];
   $("link-record").innerHTML='<div class="bar"><span class="mono">TICKET GLPI</span><span class="pill">OUVERT</span></div>'+
    '<strong>nº '+tid+'</strong><div>'+signal+'</div><code>'+ids[k]+'</code><code>'+ev+'</code><small>'+count+' lecture'+(count===1?"":"s")+' n8n · 0 intervention soumise</small>';
   views=[
    ["GLPI · Ticket nº "+tid,png,"Le ticket a été recréé dans GLPI à partir des données archivées. Sa relecture confirme le Run, la preuve et le scénario.","GLPI 12.0.2 · Rejeu CI 52809755289"],
    ["n8n · Référence","/demo-shots/n8n.png","Le workflow lit la liaison entre le Run et le ticket. Les reçus historiques confirment un inventaire inchangé. Cette capture montre un éditeur indépendant, inactif.","n8n 2.40.6 · Éditeur de test · CI 52759627353"],
    ["Grafana · "+data[k].name,shots[tid+1][1],findings[k],"Grafana · CI 49044515561 · GLPI nº "+tid]
   ];
   if(k===0)views.push(
    ["Mattermost · Incident","/demo-shots/mattermost.png","Ouvrez le chatbot et saisissez /aiops evidence pour lire la preuve. La revue HITL de ce canal et du ticket nº 2 est commune dans cette démo.","Mattermost 12.1 · Canal simulé · CI 52852942369"],
    ["NovaShop · Catalogue","/demo-shots/novashop-1920x1080.png","Les produits utilisent des images, du texte et des vidéos stockés sur S3.","NovaShop · CI 49044515561"],
    ["Grafana · Santé S3","/demo-shots/grafana-s3-1920x1080.png","Le signal de santé passe de 1 à 0 puis revient à 1. Le ticket historique reste ouvert.","Grafana · CI 49044515561"]
   );
  }
  const screens=views;
  const replayScreens=keep?[]:k===3?[
   ["GLPI · Objet absent","/demo-shots/review-3.png","L’image renvoie HTTP 404. La vidéo et la description restent disponibles. La revue propose de vérifier le chemin de l’objet."],
   ["GLPI · Refus","/demo-shots/decision-3.png","Le relecteur refuse la proposition. À la réouverture, le refus reste associé au ticket nº 3. Aucun objet n’a été modifié."]
  ]:k===1?[
   ["GLPI · Latence S3","/demo-shots/review-4.png","Les trois médias répondent HTTP 200. La lecture prend 811 ms pour un seuil de 500 ms. Le relecteur examine la comparaison proposée."],
   ["GLPI · Validation","/demo-shots/decision-4.png","Le relecteur valide la simulation. Le ticket nº 4 reste ouvert et aucune intervention n’est lancée."]
  ]:[
   ["GLPI · Demande","/demo-shots/relay-glpi.png","La revue est ouverte dans GLPI. Le motif reste un brouillon dans cet onglet."],
   ["Mattermost · Reprise","/demo-shots/relay-mattermost.png","Mattermost retrouve la revue du ticket nº 2, sans le brouillon GLPI. Le relecteur saisit son propre motif avant de confirmer."],
   ["GLPI · Décision","/demo-shots/relay-return.png","GLPI affiche la décision simulée prise dans Mattermost. Le ticket reste ouvert. Son contenu et la liste des messages sont inchangés."]
  ];
  let replaying=false,previous=step;
  $("link-relay").hidden=keep;
  function showSteps(i){
   $("link-label").textContent=replaying?"REVUE HITL · CAPTURES LAB":"ÉCRANS ASSOCIÉS";
   $("link-relay").textContent=replaying?"Retour à la démo":k===0?"Revoir le relais HITL":"Revoir la décision HITL";
   $("link-steps").innerHTML=views.map(([name],j)=>'<button id="link-view-'+j+'">'+(replaying?'<em>0'+(j+1)+'</em>':"")+name+'</button>').join("");
   views.forEach((_,j)=>$("link-view-"+j).onclick=()=>select(j));
   select(i);
  }
  $("link-relay").onclick=()=>{
   if(keep)return;
   replaying=!replaying;
   views=replaying?replayScreens:screens;
   showSteps(replaying?0:previous);
  };
  function select(index){
   const [name,path,note,origin]=views[index];
   if(!replaying)previous=index;
   $("link-title").textContent=name;
   $("link-image").dataset.ticket=replaying?"archive":keep?"":String(tickets[k][0]);
   boardDownload($("link-export"),!keep&&!replaying&&index===2?tickets[k][0]:null);
   $("link-image").alt=name;
   $("link-image").src=path;
   $("link-source").textContent=replaying?"Lecture seule · CI "+(k===0?"52860786763":"52863946075"):origin;
   $("link-note").textContent=note;
   views.forEach((_,i)=>$("link-view-"+i).setAttribute("aria-pressed",String(index===i)));
   $("link-next").hidden=!replaying||index===views.length-1;
   $("link-next").onclick=()=>select(index+1);
   linkZoom(false);
  }
  showSteps(step);
 }
 for(const k of [0,3,1,4])$("link-"+k).onclick=()=>linkOpen(k);
 $("link-zoom").onclick=()=>linkZoom($("link-frame").className!=="zoom");
 $("link-redis").onclick=()=>{vcenterView(false);native(true,false,6);};
 $("wall-mm").onclick=()=>linkOpen(0,3);
 $("wall-integrations").onclick=()=>$("wall-links").hidden?linkOpen(tickets[scene]?scene:4):vcenterView(false);
 function vcenterView(on,n=3){
  $("wall-links").hidden=true;
  $("wall-integrations").textContent="Intégrations";
  $("wall-guided").hidden=true;
  $("wall-guide").textContent="Parcours";
  stop();
  $("wall-vc").hidden=!on;
  $("wall-shop").hidden=on;
  $("wall-history").hidden=on;
  $("wall-grafana").hidden=on;
  $("wall-switch").textContent=on?"← NovaShop":"vCenter";
  $("wall-brand").textContent=on?"vCenter · API de gestion":"NovaShop · Supervision";
  if(on){
   $("vc-cases").innerHTML=vcCase(1)+vcCase(2);
   for(let i=0;i<4;i++)$("vc-"+i).onclick=()=>vcShow(i);
   vcShow(n);
  }
  wall.scrollTop=0;
 }
 $("wall-switch").onclick=()=>vcenterView($("wall-vc").hidden);
 function open(i,stage=1){
  vcenterView(false);
  scene=i;phase=stage;cursor=null;native(false);render();wall.showModal();wall.scrollTop=0;
 }
 $("wall-open").onclick=()=>open(1);
 $("wall-from").onclick=()=>{
  const entry=$("wall-from").value;
  open(0,entry==="0"?0:1);
  const [key,index]=entry.split(":");
  if(Object.hasOwn(guidedCases,key)&&guidedCases[key][Number(index)])gdOpen(key,Number(index));
  if(entry==="workflow")linkOpen(0,1);
  if(entry==="keep0"||entry==="keep1")linkOpen(4,Number(entry.slice(-1)));
  if(entry.startsWith("vc"))vcenterView(true,Number(entry.slice(2)));
 };
 $("wall-close").onclick=()=>wall.close();
 $("wall-grafana").onclick=()=>native($("wall-native").hidden,false,tickets[scene]?tickets[scene][0]+1:6);
 $("wall-history").onclick=()=>native(false,$("wall-replay").hidden);
 shots.forEach((_,i)=>$("shot-"+i).onclick=()=>picture(i));
 data.forEach((d,i)=>$("wall-s"+i).onclick=()=>{scene=i;phase=1;cursor=null;render();});
 phases.forEach((d,i)=>$("wall-p"+i).onclick=()=>{if(data[scene].rows[i]){phase=i;cursor=null;render();}});
})();
