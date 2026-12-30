// Adapted from ec0b130d. Only bind captures to a newly created matching run.
window.e36Gallery=(()=>{
 const $=id=>document.getElementById(id);
 const stages=["File","Diagnostic","Décision","Vérification","Learn"];
 const lab="Archive LAB · campagne 49044515561";
 const nova=[
  ["NovaShop","Catalogue","Repérez les images, descriptions et vidéos des produits qui dépendent du stockage.","novashop-1920x1080",lab],
  ["Grafana","Vue NOC","Comparez la disponibilité de la boutique, le débit et la latence P95.","grafana-novashop-1920x1080",lab],
  ["Grafana","Santé S3","Repérez la chute du signal de santé du stockage et son retour à 1.","grafana-s3-1920x1080",lab],
  ["GAMMA","Chronologie S3","Autre exécution E34. Les trois médias passent de 200 à 503 puis à 200 après intervention du banc LAB.","gamma-live-run-1920x1080","Archive distincte · RUN-19956F5714E403A2 · DENY"]
 ];
 const hints=["Comparez les signaux et les dépendances touchées.","Examinez la décision Policy avant toute demande.","Comparez les observations avant et après intervention.","Consultez les références historiques disponibles."];
 const refs=new Map([["payment",4],["latency",1],["ENTERPRISE_DATACENTER_V3/NAS_1",1]]);
 function reference(key,i){
  if(!(i>=1 && i<=refs.get(key)))return null;
  const variant=key.includes("/")?"twin":key;
  const title={payment:"Paiement ralenti",latency:"Pic de latence",twin:"Twin NAS_1"}[variant];
  return ["GAMMA",title+" · "+stages[i],hints[i-1],"guided-1920-"+variant+"-"+i,"Exemple simulé · CI 52039306350 · indépendant du Run actif"];
 }
 document.querySelector(".gamma-catalogue").insertAdjacentHTML("afterbegin",`
 <div id="gx-archive" aria-label="Captures de démonstration">
 <strong>Archives LAB · HD</strong>
 <button type="button" id="gx-nova">NovaShop → Grafana → GAMMA</button>
 <button type="button" id="gx-payment">Paiement · 4 étapes</button>
 <button type="button" id="gx-latency">Latence</button>
 <button type="button" id="gx-nas">Twin NAS_1</button></div>`);
 $("ux-case").insertAdjacentHTML("beforeend",'<button type="button" id="gx-shot" aria-haspopup="dialog" hidden>Capture de référence</button>');
 document.body.insertAdjacentHTML("beforeend",`
 <style>
 #gx-archive{display:flex;align-items:center;gap:8px;flex-wrap:wrap;grid-column:1/-1;background:#102441;color:#b4f1de;padding:10px 16px;border-radius:12px}
 #gx-archive button{margin:0;color:white;background:#254568;border:1px solid #6c89a9;border-radius:8px;padding:8px 12px}
 #gx-archive button:hover{background:#35648f}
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
 #gx-frame.zoom img{width:1920px;height:1080px;max-width:none}
 </style>
 <dialog id="gx-viewer" aria-labelledby="gx-title" aria-describedby="gx-caption">
  <div class="gx-row"><strong id="gx-title" aria-live="polite"></strong><button id="gx-zoom">Taille réelle</button><button id="gx-close" autofocus>Fermer</button></div>
  <div id="gx-caption"></div><div id="gx-frame"></div>
  <div class="gx-row"><span id="gx-origin"></span><button id="gx-back">← Précédent</button><button id="gx-forward">Suivant →</button></div>
 </dialog>`);
 const viewer=$("gx-viewer"),frame=$("gx-frame"),shot=$("gx-shot");
 let bound=null,guidedStage=0,key=null,index=0,slides=[];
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
 $("gx-nova").onclick=()=>show(nova,0);
 $("gx-payment").onclick=()=>show([1,2,3,4].map(i=>reference("payment",i)),0);
 $("gx-latency").onclick=()=>show([reference("latency",1)],0);
 $("gx-nas").onclick=()=>show([reference("ENTERPRISE_DATACENTER_V3/NAS_1",1)],0);
 shot.onclick=()=>{if(!shot.hidden)show([reference(key,guidedStage)],0);};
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
  bind(run,value){
   bound=run;key=value;shot.hidden=true;
   if(viewer.open)viewer.close();
  },
  sync(i,run){
   if(viewer.open && (guidedStage!==i || run!==bound))viewer.close();
   guidedStage=i;
   shot.hidden=!bound || bound!==run || !reference(key,i);
   if(!shot.hidden)shot.textContent="Capture HD · "+stages[i];
  }
 };
})();
