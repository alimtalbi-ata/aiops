// Local, static illustrations. All values from the API are inserted as text nodes.
"use strict";
const paymentButton=$("overview-create");
paymentButton.remove();
document.querySelector(".gamma-catalogue").insertAdjacentHTML("beforebegin",`<div id="gx-launch">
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
$("overview-twin-levels").insertAdjacentHTML("afterend",'<div id="gx-tree"></div>');
window.resetGuidedDemo=()=>{demoScreens.bind(null);demoScreens.sync(0);const source=$("gx-source");source.hidden=true;source.replaceChildren();$("gx-tree").replaceChildren();$("gx-guide").hidden=true;};
window.renderGuidedImpact=nodes=>{const tree=$("gx-tree"),initial=nodes.filter(n=>n.depth===0).length;tree.replaceChildren();for(const [label,count] of [["Impact potentiel",nodes.length],["Périmètre initial",initial],["Dépendances",nodes.length-initial]]){const el=document.createElement("div"),value=document.createElement("strong");value.textContent=count+" nœud"+(count===1?"":"s");el.append(label,value);tree.append(el);}};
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
  <div id="gx-caption"></div>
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
   if(i>0)$("gx-hint").textContent=hints[i-1]+" · DENY";
  }
 };
})();

window.syncGuidedStage=i=>{guidedStage=i;const bar=$("gx-guide");bar.hidden=i<=0||$("gx-source").hidden;if(!bar.hidden){$("gx-stage").textContent=stages[i];$("gx-hint").textContent="Navigation uniquement · commandes explicites · DENY";$("gx-next").textContent=i===4?"Retour aux démos":"Suivant · "+stages[i+1];}demoScreens.sync(i);};
$("gx-next").addEventListener("click",()=>window.openGuidedStage(guidedStage===4?0:guidedStage+1));
$("gx-all").addEventListener("click",()=>window.openGuidedFull());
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
  const request=createDynamic(enterprise,model,enterprise?$("overview-create"):$("gx-latency"),true),generation=dynamicGeneration;
  try{
   const receipt=await request,created=receipt?.run;
   if(receipt?receipt.generation!==dynamicGeneration:generation!==dynamicGeneration){message("");return;}
   if(!created||!/^RUN-[A-F0-9]{16}$/.test(created.run_id)||!/^INC-CI-INGEST-[a-f0-9]{32}$/.test(created.incident_id)){
    invalidateCatalogueContext();
    message("Création non confirmée. Actualisez la file avant de réessayer. · UNKNOWN / DENY");return;
   }
   message("Lecture du contexte et vérification des preuves…");
   // Pin the pair before rendering. Do not follow a newer selection.
   const boundGeneration=dynamicGeneration;
   const verified=await loadContext(false,created.run_id,receipt.evidence);
   if(boundGeneration!==dynamicGeneration){message(verified===false&&selectedDynamicRun===null?"Contexte non confirmé pour "+created.run_id+" · UNKNOWN / DENY":"");return;}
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
   demoScreens.bind(model?model.campaign+"/"+model.scenario_id:enterprise?"payment":"latency");
   source.hidden=false;
   message("");
   window.openGuidedStage(1);
  }finally{lock(false);}
 }
 $("overview-create").addEventListener("click",()=>launch(true));
 $("gx-latency").addEventListener("click",()=>launch(false));
 $("gx-start").addEventListener("click",()=>{
  const model=guidedModels.get(choices.value);
  if(model)launch(true,model);
 });
})();
