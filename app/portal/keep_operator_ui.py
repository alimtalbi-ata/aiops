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
<p>Enregistrement depuis cet écran indisponible : résolution des références de secrets à qualifier.</p>
</main><script src="/keep-ui.js" defer></script>
"""
SCRIPT = """
"use strict";
const by=id=>document.getElementById(id);
by("keep-refresh").addEventListener("click",async()=>{
 const status=by("keep-status"), rows=by("keep-items");
 rows.replaceChildren(); status.textContent="Chargement…";
 try {
  const response=await fetch("/api/portal/lab/keep",{credentials:"same-origin",cache:"no-store"});
  if(!response.ok)throw Error();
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
  status.textContent=data.items.length+" connecteur(s) désactivé(s)";
 }catch{rows.replaceChildren();status.textContent="Catalogue indisponible ou accès refusé";}
});
by("keep-preview").addEventListener("click",()=>{
 const instance=by("keep-instance").value,provider=by("keep-provider").value;
 by("keep-draft").textContent=/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(instance)&&["prometheus","grafana","zabbix"].includes(provider)
 ?JSON.stringify({instance,provider,enabled:false,state:"LOCAL_DRAFT",production_authorized:false},null,2):"Instance invalide";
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
