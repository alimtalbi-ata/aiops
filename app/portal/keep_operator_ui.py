"""Desktop LAB catalogue; no secret input or destructive replacement."""
MARKUP = """
<main><h2>Catalogue des connecteurs</h2>
<button id="keep-refresh" type="button">Actualiser</button>
<p id="keep-status" role="status" aria-live="polite"></p>
<table><thead><tr><th>Instance</th><th>Fournisseur</th><th>État</th></tr></thead>
<tbody id="keep-items"></tbody></table>
<h2>Préparer un connecteur</h2>
<label>Fournisseur <select id="keep-provider"><option>prometheus</option><option>grafana</option><option>zabbix</option></select></label>
<label>Instance <input id="keep-instance" maxlength="128"></label>
<button id="keep-preview" type="button">Prévisualiser</button>
<pre id="keep-draft" aria-live="polite"></pre>
<p>Le remplacement concerne tout le catalogue. Seules les références préautorisées sont acceptées.</p>
<button id="keep-add" type="button" disabled>Ajouter au brouillon</button>
<pre id="keep-plan" aria-live="polite"></pre>
<label>Instance à retirer <select id="keep-remove-instance"></select></label>
<button id="keep-remove" type="button" disabled>Retirer du brouillon</button>
<button id="keep-edit" type="button" disabled>Remplacer par la configuration saisie</button>
<p>Le retrait concerne uniquement la configuration désactivée, pas les preuves historiques.</p>
<label><input id="keep-confirm" type="checkbox"> Confirmer le remplacement du catalogue</label>
<button id="keep-diagnose" type="button" disabled>Vérifier la configuration</button>
<pre id="keep-diagnostic" aria-live="polite"></pre>
<button id="keep-save" type="button" disabled>Enregistrer</button>
<section aria-labelledby="keep-life-title">
<h2 id="keep-life-title">Cycle de vie des alertes — LAB</h2>
<p>Consultation en lecture seule. Une résolution source ne clôture pas un incident.</p>
<button id="keep-life-discover" type="button">Découvrir les instances et CI</button>
<label>Instance / CI détectés <select id="keep-life-scope" disabled></select></label>
<p id="keep-life-scope-status" role="status"></p>
<label>Instance <input id="keep-life-instance" maxlength="128"></label>
<label>CI <input id="keep-life-ci" maxlength="128"></label>
<button id="keep-life-list" type="button">Rechercher les cycles</button>
<label>Cycles disponibles <select id="keep-life-choice" disabled></select></label>
<p id="keep-life-list-status" role="status"></p>
<label>Identité du cycle <input id="keep-life-id" maxlength="64"></label>
<button id="keep-life-read" type="button">Consulter</button>
<pre id="keep-life-output" role="status" aria-live="polite"></pre>
</section>
</main><script src="/keep-ui.js" defer></script>
"""
SCRIPT = """
"use strict";
const by=id=>document.getElementById(id);
let plan=null,revision=null,busy=false;
const sync=()=>{by("keep-diagnose").disabled=busy||plan===null;const select=by("keep-remove-instance"),previous=select.value;select.replaceChildren();for(const item of plan||[]){const option=document.createElement("option");option.value=item.instance;option.textContent=item.instance;select.append(option);}if((plan||[]).some(x=>x.instance===previous))select.value=previous;select.disabled=busy||!plan?.length;by("keep-remove").disabled=busy||!plan?.length;by("keep-edit").disabled=busy||!plan?.length;by("keep-refresh").disabled=busy;by("keep-add").disabled=busy||plan===null;by("keep-save").disabled=busy||plan===null||!by("keep-confirm").checked;by("keep-plan").textContent=plan===null?"Actualiser le catalogue avant modification":JSON.stringify(plan,null,2);};
sync();
by("keep-refresh").addEventListener("click",async()=>{
 const status=by("keep-status"), rows=by("keep-items");
 if(busy)return;
 busy=true;plan=null;revision=null;by("keep-confirm").checked=false;sync();rows.replaceChildren(); status.textContent="Chargement…";
 try {
  const response=await fetch("/api/portal/lab/keep",{credentials:"same-origin",cache:"no-store"});
  if(!response.ok)throw Error();
  revision=response.headers.get("ETag");if(!revision)throw Error();
  const data=await response.json();
  if(data.production_authorized!==false||!Array.isArray(data.items))throw Error();
  for(const item of data.items){
   if(item.enabled!==false||item.production_authorized!==false)throw Error();
   const row=document.createElement("tr");
   for(const value of [item.instance,item.provider,item.state]){
    const cell=document.createElement("td");cell.textContent=value;row.append(cell);
   }
   rows.append(row);
  }
  plan=data.items.map(({provider,instance})=>({provider,instance}));sync();
  status.textContent=data.items.length+" connecteur(s) désactivé(s)";
 }catch{plan=null;revision=null;rows.replaceChildren();status.textContent="Catalogue indisponible ou accès refusé";}finally{busy=false;sync();}
});
by("keep-preview").addEventListener("click",()=>{
 const instance=by("keep-instance").value,provider=by("keep-provider").value;
 by("keep-draft").textContent=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(instance)&&["prometheus","grafana","zabbix"].includes(provider)
 ?JSON.stringify({instance,provider,enabled:false,state:"LOCAL_DRAFT",production_authorized:false},null,2):"Instance invalide";
});
by("keep-add").addEventListener("click",()=>{
 if(busy||plan===null)return;
 const provider=by("keep-provider").value,instance=by("keep-instance").value;
 if(!/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(instance)||!["prometheus","grafana","zabbix"].includes(provider)||plan.some(x=>x.instance===instance)||plan.length>=100)return;
 plan.push({provider,instance});by("keep-confirm").checked=false;sync();
});
by("keep-remove").addEventListener("click",()=>{
 if(busy||plan===null)return;
 const instance=by("keep-remove-instance").value;
 if(!plan.some(x=>x.instance===instance))return;
 plan=plan.filter(x=>x.instance!==instance);by("keep-confirm").checked=false;sync();
});
by("keep-edit").addEventListener("click",()=>{
 if(busy||plan===null)return;
 const old=by("keep-remove-instance").value,instance=by("keep-instance").value,provider=by("keep-provider").value;
 if(!plan.some(x=>x.instance===old)||!/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(instance)||!["prometheus","grafana","zabbix"].includes(provider)||plan.some(x=>x.instance===instance&&x.instance!==old)){
  by("keep-status").textContent="Modification invalide ou instance déjà présente";return;
 }
 plan=plan.map(x=>x.instance===old?{instance,provider}:x);
 by("keep-confirm").checked=false;sync();
 by("keep-status").textContent="Modification préparée — confirmation nécessaire";
});
for(const id of ["keep-refresh","keep-add","keep-remove","keep-edit","keep-save"]){
 by(id).addEventListener("click",()=>{by("keep-diagnostic").textContent="";});
}
by("keep-diagnose").addEventListener("click",async()=>{
 if(busy||plan===null)return;
 busy=true;sync();
 const output=by("keep-diagnostic");
 output.textContent="Vérification de la configuration…";
 try{
  const response=await fetch("/api/portal/lab/keep/diagnose",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(plan)});
  if(!response.ok)throw Error();
  const data=await response.json();
  if(data.production_authorized!==false||!Array.isArray(data.items)||data.items.length!==plan.length||data.items.some(x=>x.configuration!=="VALID"||x.reference_binding!=="PRESENT"||x.enabled!==false||x.connectivity!=="NOT_TESTED"||x.secret_resolution!=="NOT_TESTED"||!plan.some(p=>p.instance===x.instance&&p.provider===x.provider)))throw Error();
  output.textContent=data.items.map(x=>x.instance+" — "+x.provider+" : configuration valide, référence présente").join("\\n")+"\\nConnectivité et résolution du secret : non testées";
 }catch{output.textContent="Diagnostic indisponible ou configuration non autorisée";}
 finally{busy=false;sync();}
});
by("keep-confirm").addEventListener("change",sync);
by("keep-save").addEventListener("click",async()=>{
 if(busy||plan===null||!revision||!by("keep-confirm").checked)return;
 busy=true;
 const payload=JSON.stringify(plan);
 plan=null;by("keep-confirm").checked=false;sync();
 try{
  const response=await fetch("/api/portal/lab/keep",{method:"PUT",credentials:"same-origin",headers:{"Content-Type":"application/json","If-Match":revision},body:payload});
  if(response.status===409){by("keep-status").textContent="Catalogue modifié — actualiser avant de réessayer";return;}
  if(!response.ok)throw Error();
  by("keep-status").textContent="Enregistré — actualiser pour vérifier";
 }catch{by("keep-status").textContent="Enregistrement non confirmé — actualiser avant de réessayer";}finally{busy=false;revision=null;sync();}
});
by("keep-life-scope").addEventListener("change",()=>{
 const value=by("keep-life-scope").value;
 if(!value)return;
 const pair=JSON.parse(value);
 for(const [id,v] of [["keep-life-instance",pair.instance],["keep-life-ci",pair.ci]]){
  by(id).value=v;by(id).dispatchEvent(new Event("input"));
 }
});
by("keep-life-discover").addEventListener("click",async()=>{
 const button=by("keep-life-discover"),select=by("keep-life-scope"),status=by("keep-life-scope-status");
 if(button.disabled)return;
 button.disabled=true;select.replaceChildren();select.disabled=true;status.textContent="Recherche…";
 try{
  const response=await fetch("/api/portal/lab/keep/lifecycle",{credentials:"same-origin",cache:"no-store"});
  if(!response.ok)throw Error();
  const data=await response.json(),valid=v=>typeof v==="string"&&/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(v);
  if(data.production_authorized!==false||!Array.isArray(data.items)||data.items.length>100||data.items.some(x=>!valid(x.instance)||!valid(x.ci)))throw Error();
  const placeholder=document.createElement("option");placeholder.value="";placeholder.textContent="Sélectionner une instance et un CI";select.append(placeholder);
  for(const item of data.items){
   const option=document.createElement("option");option.value=JSON.stringify({instance:item.instance,ci:item.ci});option.textContent=item.instance+" · "+item.ci;select.append(option);
  }
  select.disabled=!data.items.length;status.textContent=data.items.length+" périmètre(s)"+(data.complete===true?"":" · Historique incomplet");
 }catch{status.textContent="Découverte indisponible ou accès refusé";}
 finally{button.disabled=false;}
});
const lifeScope=()=>["keep-life-instance","keep-life-ci"].map(id=>by(id).value);
let lifeGeneration=0;
for(const id of ["keep-life-instance","keep-life-ci"]){
 by(id).addEventListener("input",()=>{
  lifeGeneration++;by("keep-life-choice").replaceChildren();by("keep-life-choice").disabled=true;
  by("keep-life-id").value="";by("keep-life-output").textContent="";by("keep-life-list-status").textContent="";
 });
}
by("keep-life-choice").addEventListener("change",()=>{by("keep-life-id").value=by("keep-life-choice").value;by("keep-life-output").textContent="";});
by("keep-life-list").addEventListener("click",async()=>{
 const button=by("keep-life-list"),select=by("keep-life-choice"),status=by("keep-life-list-status"),values=lifeScope();
 if(button.disabled)return;
 select.replaceChildren();select.disabled=true;by("keep-life-id").value="";by("keep-life-output").textContent="";
 if(!values.every(v=>/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(v))){status.textContent="Instance ou CI invalide";return;}
 const generation=++lifeGeneration;button.disabled=true;status.textContent="Recherche…";
 try{
  const response=await fetch("/api/portal/lab/keep/lifecycle/"+values.map(encodeURIComponent).join("/"),{credentials:"same-origin",cache:"no-store"});
  if(!response.ok)throw Error();
  const data=await response.json();
  if(generation!==lifeGeneration)return;
  if(data.production_authorized!==false||!Array.isArray(data.items)||data.items.length>100||data.items.some(x=>!/^[a-f0-9]{64}$/.test(x.lifecycle_id)||!["SOURCE_FIRING","SOURCE_RESOLVED","AMBIGUOUS","UNKNOWN"].includes(x.state)||x.incident_closure_authorized!==false))throw Error();
  for(const item of data.items){
   const option=document.createElement("option");option.value=item.lifecycle_id;option.textContent=item.state+" · "+item.lifecycle_id.slice(0,12);select.append(option);
  }
  select.disabled=!data.items.length;by("keep-life-id").value=select.value;
  status.textContent=data.items.length+" cycle(s)"+(data.complete===true?"":" · Historique incomplet");
 }catch{if(generation===lifeGeneration)status.textContent="Catalogue indisponible ou accès refusé";}
 finally{button.disabled=false;}
});
let detailGeneration=0;
for(const id of ["keep-life-instance","keep-life-ci","keep-life-id","keep-life-choice"]){
 for(const event of ["input","change"])by(id).addEventListener(event,()=>{detailGeneration++;by("keep-life-output").textContent="";});
}
by("keep-life-list").addEventListener("click",()=>{detailGeneration++;});
by("keep-life-read").addEventListener("click",async()=>{
 const button=by("keep-life-read"),output=by("keep-life-output");
 if(button.disabled)return;
 const values=["keep-life-instance","keep-life-ci","keep-life-id"].map(id=>by(id).value);
 if(!values.slice(0,2).every(v=>/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(v))||!/^[a-f0-9]{64}$/.test(values[2])){
  output.textContent="Identifiants invalides";return;
 }
 const generation=++detailGeneration;
 button.disabled=true;output.textContent="Consultation…";
 try{
  const response=await fetch("/api/portal/lab/keep/lifecycle/"+values.map(encodeURIComponent).join("/"),{credentials:"same-origin",cache:"no-store"});
  if(!response.ok)throw Error();
  const data=await response.json();
  if(generation!==detailGeneration)return;
  if(data.production_authorized!==false||data.incident_closure_authorized!==false||!["SOURCE_FIRING","SOURCE_RESOLVED","AMBIGUOUS","UNKNOWN"].includes(data.state))throw Error();
  output.textContent=data.state+" — "+data.observations+" observation(s) · Incident : UNKNOWN · Clôture interdite";
 }catch{if(generation===detailGeneration)output.textContent="Cycle indisponible ou accès refusé";}
 finally{button.disabled=false;}
});
"""

STYLE = """
:root{color-scheme:dark;font:16px system-ui,sans-serif;background:#101722;color:#e5edf7}
body{max-width:1440px;margin:48px auto;padding:0 40px}
h1{font-size:30px}h2{font-size:20px;margin-top:32px}
main{background:#182334;border:1px solid #35445a;border-radius:12px;padding:28px}
table{width:100%;border-collapse:collapse;margin:20px 0}
th,td{text-align:left;padding:14px;border-bottom:1px solid #35445a}
button,input,select{font:inherit;color:inherit;background:#24344a;border:1px solid #536781;border-radius:6px;padding:10px 16px}
button{cursor:pointer}button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid #8bc7ff}
label{display:inline-block;margin:12px 20px 12px 0}
pre{white-space:pre-wrap;background:#101722;padding:16px;border-radius:6px}
a{color:#8bc7ff}
"""
