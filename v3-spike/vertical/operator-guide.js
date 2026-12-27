// Local, static illustrations. All values from the API are inserted as text nodes.
"use strict";
$("gx-queue").insertAdjacentHTML("beforebegin",`<div id="gx-launch">
 <div class="gx-cards">
 <article class="gx-card">
  <svg class="gx-art" aria-hidden="true" viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"><rect x="14" y="12" width="72" height="48" rx="8" fill="white"/><path d="M15 25h70M22 19h1m6 0h1M39 68h23m-12-8v8"/><rect x="45" y="35" width="48" height="30" rx="5" fill="#d4e6ff"/><path d="M46 43h46M53 56h9m-37-22h12m-12 8h7"/><circle cx="84" cy="21" r="11" fill="#2464da"/><path d="M84 15v7m0 4v1" stroke="white"/></svg>
  <span>Application</span><h3>Paiement ralenti</h3><p>Suivez la latence de 40 à 160 ms, le signalement client et l’alerte.</p>
  <button type="button" id="overview-create" aria-label="Lancer la démo · Paiement ralenti"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9z"/></svg>Lancer la démo</button>
 </article>
 <article class="gx-card">
  <svg class="gx-art" aria-hidden="true" viewBox="0 0 100 76" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"><rect x="10" y="10" width="80" height="56" rx="8" fill="white"/><path d="M20 21v35h59" opacity=".3"/><path d="M21 47h13l6-8 7 10 8-24 8 12 8-15h9" stroke-width="3"/><circle cx="78" cy="22" r="5" fill="#b4f1de"/><path d="M23 47h55" stroke-dasharray="3 5" opacity=".5"/></svg>
  <span>Performance</span><h3>Pic de latence</h3><p>Comparez deux mesures synthétiques et examinez les preuves du diagnostic.</p>
  <button type="button" id="gx-latency" aria-label="Lancer la démo · Pic de latence"><svg class="gx-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9z"/></svg>Lancer la démo</button>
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
 <button type="button" id="gx-all">Vue complète</button>
 <button type="button" id="gx-next"></button>
</div>`);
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
   if(!guidedModels.size){message("Aucun scénario vérifié disponible. Les deux démos de latence restent accessibles. · DENY");return;}
   message("");$("gx-options").hidden=false;choices.focus();
  },{once:true});
  if(!$("discovery-load").disabled)$("discovery-load").click();
 });
 async function launch(enterprise,model=null){
  if(pending)return;
  lock(true);message("Création de l’incident synthétique…");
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
   const verified=await loadContext(false,created.run_id);
   if(generation!==dynamicGeneration&&verified!==false){message("");return;}
   if($("overview-content").hidden||selectedDynamicRun!==created.run_id||overviewIncident!==created.incident_id){
    message("Contexte non confirmé pour "+created.run_id+". Retrouvez ce Run dans la file. · UNKNOWN / DENY");return;
   }
   // Display the synthetic input sequence, never infer an observed result.
   const source=$("gx-source"),label=document.createElement("strong");
   label.textContent="Entrées de la démo";
   const signals=model?[model.scenario_id,"Instant "+model.tick]:receipt.rows.map(row=>{
    if(row.kind==="log")return "Signalement client";
    if(row.kind==="event")return "Alerte";
    return (row.observation.phase==="baseline"?"Référence ":"Incident ")+row.observation.value+" ms";
   });
   source.replaceChildren(label);
   for(const text of signals){
    const signal=document.createElement("span");signal.textContent=text;source.append(signal);
   }
   source.hidden=false;
   message("");
   document.querySelector('.gamma-journey [data-ux="1"]').click();
  }finally{lock(false);}
 }
 $("overview-create").addEventListener("click",()=>launch(true));
 $("gx-latency").addEventListener("click",()=>launch(false));
 $("gx-start").addEventListener("click",()=>{
  const model=guidedModels.get(choices.value);
  if(model)launch(true,model);
 });
})();

(()=>{
 const by=id=>document.getElementById(id);
 const content=by("overview-content"), steps=[...document.querySelectorAll(".gamma-journey [data-ux]")];
 const targets=[document.querySelector(".gamma-catalogue"),document.querySelector(".gamma-studio-context"),
  by("overview-policy").closest("section"),by("overview-journey-read").closest("section"),by("overview-memory-read").closest("section")];
 const workspace=by("operator-overview"),guideBar=by("gx-guide");
 const hints=[
  "",
  "Repérez les nœuds exposés, puis confrontez l’hypothèse aux preuves.",
  "Examinez la proposition. La simulation et la validation humaine sont distinctes.",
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
  by("gx-next").textContent=i===4?"Retour aux démos":"Suivant · "+names[i+1]+" →";
  guideBar.hidden=false;
  guideBar.focus({preventScroll:true});
  workspace.scrollIntoView({block:"start",behavior:"instant"});
 }
 guideBar.tabIndex=-1;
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
  by("ux-instruction").textContent=content.hidden?"Lancez une démo pour créer un incident synthétique ou reprenez un dossier dans la file.":"Dossier ouvert · Les étapes indiquent votre position dans le parcours. Chaque action reste explicite.";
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
