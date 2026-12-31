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
$("overview-content").insertAdjacentHTML("beforebegin",`<div id="gx-source" hidden></div><div id="run-bars" hidden></div><div id="gx-guide" hidden>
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
window.resetGuidedDemo=()=>{$("run-bars").hidden=true;$("run-bars").replaceChildren();demoScreens.bind(null);demoScreens.sync(0);const source=$("gx-source");source.hidden=true;source.replaceChildren();$("gx-tree").replaceChildren();$("gx-guide").hidden=true;};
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
   const bars=$("run-bars");
   bars.hidden=true;bars.replaceChildren();
   if(!model){
    const pair=["baseline","incident"].map(phase=>receipt.rows.find(r=>r.observation?.metric==="latency_ms"&&r.observation.phase===phase)?.observation.value);
    if(pair.every(v=>Number.isFinite(v)&&v>0)){
     const title=document.createElement("strong");
     title.textContent="Latence simulée · × "+(pair[1]/pair[0]).toLocaleString("fr-FR");
     bars.append(title);
     pair.forEach((v,i)=>{
      const group=document.createElement("div"),track=document.createElement("div"),fill=document.createElement("i");
      group.append((i?"Incident":"Référence")+" · "+v+" ms");
      fill.style.width=(100*v/Math.max(...pair))+"%";
      track.append(fill);group.append(track);bars.append(group);
     });
     bars.hidden=false;
    }
   }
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
  if(!keep){
   const tid=tickets[k][0];
   const notes={2:"/demo-shots/journal-2.png",3:"/demo-shots/journal-3.png",4:"/demo-shots/journal-4.png"};
   views.push(["GLPI · 7 suivis privés",notes[tid],"Le LAB a ajouté sept suivis privés au ticket nº "+tid+". La capture montre la fin du fil. Dossier GLPI ouvre votre exercice local, indépendant de cette archive.","GLPI 12 · CI 52984359044 · Ticket ouvert"]);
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
