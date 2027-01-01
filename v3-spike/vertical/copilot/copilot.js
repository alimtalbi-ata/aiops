// LAB only. No transport, model invocation, credentials, server writes or action capability.
(()=>{
 "use strict";
 const by=id=>document.getElementById(id);
 const embedded=!!by("wall")&&!!by("wall-brand");
 const origin=location.origin;
 const native=origin==="http://127.0.0.1:18080"?"GLPI":origin==="http://127.0.0.1:18065"?"Mattermost":
  ["http://127.0.0.1:13000","http://127.0.0.1:3000"].includes(origin)?"Grafana":"";
 if((!embedded&&!native)||by("gamma-assistant"))return;
 // Matched on ticket, Run, Evidence, case digest and identical ledger assessment in #1042.
 const dossiers={
  2:["Panne S3","RUN-AA9E10DF0C1BDAC1","EVD-C22B5DAF901ED1D5","a2169a7bdedb","Les trois médias répondent HTTP 503. Le catalogue répond HTTP 200.","Relire la disponibilité S3 et vérifier les trois médias."],
  3:["Objet absent","RUN-AA13C79BD7899E99","EVD-DD01C92922FACC73","0a524586abd5","L’image répond HTTP 404. La description et la vidéo répondent HTTP 200.","Vérifier la présence de l’objet image et son chemin, sans modification."],
  4:["Latence S3","RUN-7D7467F3E5D1AB57","EVD-7FBF4F0DE2791545","edf28b17593a","La mesure S3 atteint 811 ms pour un seuil de 500 ms. Les trois lectures répondent HTTP 200.","Comparer les temps de lecture des trois médias à la référence."]
 };
 function context(){
  if(!embedded){
   const url=new URL(location.href);
   if(native==="Grafana"){
    if(url.pathname.startsWith("/d/gamma-redis/")){
     const body=document.body.innerText;
     return body.includes("CI 49044515561")&&body.includes("redis.json")&&body.includes("Continuité des commandes")?[native,0,url.pathname]:null;
    }
    const match=url.pathname.match(/^\/d\/gamma-s3-([234])\//);
    if(match){
     const id=Number(match[1]),d=dossiers[id],body=document.body.innerText;
     const runs=new Set(body.match(/RUN-[A-F0-9]{16}/g)||[]);
     const proofs=new Set(body.match(/EVD-[A-F0-9]{16}/g)||[]);
     return runs.size===1&&runs.has(d[1])&&proofs.size===1&&proofs.has(d[2])&&
      body.includes("GLPI nº "+id)&&body.includes("49044515561")?[native,id,url.pathname]:null;
    }
    return /^\/d\/gamma-(archive|core-noc|shop-noc|vcenter|guided)\//.test(url.pathname)?[native,0,url.pathname]:null;
   }
   const mm=native==="Mattermost";
   const channel=mm&&/^\/aiops-lab\/channels\/incident-lab(?:-([34]))?$/.exec(url.pathname);
   if(mm?!channel:url.pathname!=="/front/ticket.form.php")return null;
   const key=mm?(channel[1]||"2"):url.searchParams.get("id"),d=dossiers[key];
   const content=document.body.innerText.replace(/[\u200b\u00ad]/g,"");
   const runs=new Set(content.match(/RUN-[A-F0-9]{16}/g)||[]);
   const proofs=new Set(content.match(/EVD-[A-F0-9]{16}/g)||[]);
   if(!Array.isArray(d)||runs.size!==1||proofs.size!==1||(!mm&&url.searchParams.getAll("id").length!==1)||!content.includes(d[1])||!content.includes(d[2])||(!mm&&(!content.includes("NOVASHOP_S3_LAB_HISTORICAL")||!content.includes("POLICY=DENY"))))return [native,0,url.href];
   return [native,Number(key),url.href];
  }
  const wall=by("wall"),viewer=by("gx-viewer");
  if(wall.open||wall.tagName==="DIV"){
   if(!by("wall-links").hidden&&by("link-image").dataset.ticket==="archive")return null;
   if(!by("wall-links").hidden)return [by("link-title").textContent.split(" · ")[0],Number(by("link-image").dataset.ticket||0),by("link-title").textContent];
   if(!by("wall-guided").hidden){
    const title=by("gd-title").textContent;
    return [title.startsWith("Grafana")?"Grafana":title.startsWith("GLPI")?"GLPI":"GAMMA",0,title,by("gd-title").dataset.step];
   }
   if(!by("wall-vc").hidden&&!by("vc-walk")?.hidden&&by("vc-walk"))return ["vCenter",0,by("vc-position").textContent];
   if(!by("wall-vc").hidden)return [by("vc-image").alt.startsWith("Grafana")?"Grafana":"vCenter",0,by("vc-image").alt];
   if(!by("wall-native").hidden)return ["Grafana",Number(by("wall-image").dataset.ticket||0),by("wall-image").alt];
   return ["Portail",0,by("wall-replay").hidden?"NovaShop":"Chronologie"];
  }
  if(viewer?.open)return [by("gx-title").textContent.split(" · ")[1],0,by("gx-title").textContent];
  return ["Portail",0,"GAMMA"];
 }
 const host=document.createElement("div");
 host.id="gamma-assistant";
 const root=host.attachShadow({mode:"open"});
 root.innerHTML=`<style>
 :host([hidden]){display:none!important}:host{all:initial;position:fixed;right:26px;bottom:22px;z-index:2147483646;font:15px/1.45 system-ui,sans-serif;color:#e3efff;color-scheme:dark}
 *{box-sizing:border-box}[hidden]{display:none!important}
 button,input,textarea{font:inherit;color:inherit;border:1px solid #375474;border-radius:10px;padding:9px 13px;background:#172e49}
 button{cursor:pointer;font-weight:650}button:hover{border-color:#65eed9}button:focus-visible,input:focus-visible,textarea:focus-visible{outline:2px solid #5de3ff}
 #launch{display:flex;align-items:center;gap:10px;float:right;background:linear-gradient(115deg,#49e2c2,#70dfff);color:#082137;border:1px solid #b1fff6;border-radius:28px;padding:13px 20px;box-shadow:0 6px 24px #00162c66;font-size:16px}
 section{width:min(440px,93vw);max-height:calc(100vh - 60px);display:flex;flex-direction:column;background:#0a182b;border:1px solid #37617e;border-radius:19px;box-shadow:0 18px 80px #00112788;overflow:hidden}
 header{background:linear-gradient(120deg,#123049,#133854);padding:16px 18px;display:flex;align-items:center;justify-content:space-between}
 small{display:block;color:#a6bfd7;font-size:13px}header b{font-size:20px}#close{font-size:21px;padding:2px 10px}
 #feed{overflow:auto;padding:14px 18px 4px;min-height:110px;overscroll-behavior:contain}
 p{margin:0 0 11px;background:#152b44;padding:11px 13px;border-radius:4px 13px 13px;white-space:pre-line;overflow-wrap:anywhere}
 p.me{background:#154944;margin-left:35px;border-radius:13px 4px 13px 13px}
 p.state{color:#7ff6db;border-left:3px solid #54e6cc}
 #review{margin:0 18px 8px;padding:13px;background:#192c40;border-radius:12px;border:1px solid #49637d}
 #review b{color:#ffce82}textarea{width:100%;margin:7px 0;resize:vertical;min-height:62px;background:#0a182b}
 #quick,form,.row{display:flex;gap:6px;flex-wrap:wrap}#quick{margin:10px 18px}#quick button{padding:7px 10px;font-size:13px}
 #propose,#yes,#send{background:#63e7cd;color:#062435}#no{color:#ffa7b5}
 form{padding:0 18px 12px}input{flex:1;min-width:0;background:#081323}footer{padding:0 18px 14px;color:#a6bfd7;font-size:12px}
 #progress{background:#10263b;padding:9px 18px;font-size:13px;color:#a6d9fc;display:flex;align-items:center;justify-content:space-between}
 #progress[data-state=waiting]{color:#ffcb78}
 #progress[data-state=done]{color:#72ebca}
 #handoff{font-size:13px;padding:5px 9px}
 </style>
 <button id="launch" aria-expanded="false" aria-controls="panel"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 4h16v13H9l-5 4zM7 10h2m2 0h2m2 0h2"/></svg>Chatbot IA</button>
 <section hidden id="panel" role="region" aria-label="Copilote GAMMA">
  <header><div><b>GAMMA Copilot</b><small id="scope"></small></div><button id="close" aria-label="Fermer le chatbot">×</button></header>
  <div id="progress" hidden><b id="status" role="status"></b><button id="handoff"></button></div>
  <div id="feed" role="log" aria-live="polite"></div>
  <div id="quick"><button id="audit-chat" hidden>Journal IA</button><button id="summary">Résumer</button><button id="proof">Preuves</button><button id="critic">Avis Critic</button><button id="propose">Revue HITL</button></div>
  <div id="review" hidden><b>Validation humaine · simulation</b><div id="plan"></div>
   <textarea id="reason" aria-label="Motif de la décision" placeholder="Motif de votre décision (obligatoire)" maxlength="240" rows="2"></textarea>
   <div class="row"><button id="yes">Valider la simulation</button><button id="no">Refuser</button></div></div>
  <form><input id="ask" aria-label="Question" maxlength="300" autocomplete="off" placeholder="Votre question…"><button id="send">Envoyer</button></form>
  <footer>Réponses locales · Avis IA archivés · Aucune exécution</footer>
 </section>
 <style>
 #flow-open{float:right;clear:right;margin-top:8px;background:#102842;color:#a6f6eb;border-color:#52847e;box-shadow:0 6px 20px #0004}
 #casebook{width:min(1450px,96vw);height:min(910px,94vh);max-width:96vw;max-height:94vh;padding:0;border:1px solid #33526d;border-radius:20px;background:#091628;color:#f0f7ff;font:16px/1.48 system-ui,sans-serif;overflow:hidden}
 #casebook::backdrop{background:#020a17cf;backdrop-filter:blur(4px)}
 #casebook[open]{display:grid;grid-template-rows:auto auto 1fr auto}
 #casebook header{padding:20px 26px;background:linear-gradient(110deg,#133450,#10243a)}
 #casebook header b{font-size:23px}
 #casebook small{letter-spacing:.03em}
 #casebook .line{display:flex;align-items:center;justify-content:space-between;gap:12px}
 #case-tabs,#casebook footer{padding:12px 24px;display:flex;gap:12px;align-items:center;background:#0e2036;border-bottom:1px solid #243b55}
 #casebook footer{justify-content:space-between;border-top:1px solid #243b55;font-size:14px}
 #case-tabs{flex-wrap:wrap}#thread-open{color:#8fddff}
 #casebook button{padding:9px 14px;font-size:15px}
 #casebook button[aria-pressed=true]{color:#79f6dc;background:#123d43;border-color:#288779}
 #casebook button:disabled{opacity:.42;cursor:default}
 #casebook .primary{background:#64ebd2;color:#082338;border-color:#64ebd2}
 #casebook .warn{color:#ffc580}
 #casebook .bad{color:#ff9da8}
 #casebook .good{color:#6bead3}
 #casebook .layout{display:grid;grid-template-columns:235px minmax(0,1fr) 302px;min-height:0}
 #case-nav,#case-main,#case-log{overflow:auto;padding:20px}
 #case-nav{background:#0d1d32;border-right:1px solid #253b54}
 #case-nav button{width:100%;display:flex;gap:10px;text-align:left;background:transparent;border-color:transparent;margin-bottom:6px;align-items:center}
 #case-nav span{font:13px monospace;color:#87acc7}
 #case-main{padding:26px 32px}
 #case-main h2{margin:8px 0 16px;font-size:28px;letter-spacing:-.03em}
 #case-main h3{margin:18px 0 6px;font-size:16px;color:#afd1ef}
 #casebook .box{padding:16px 18px;background:#132840;border-radius:12px;margin:12px 0;white-space:pre-wrap;overflow-wrap:anywhere}
 #case-main .accent{border-left:3px solid #56d9c4}
 #case-log{border-left:1px solid #253b54;background:#0e2036;font-size:14px}
 #casebook .tag{font:600 12px/1.6 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.08em;color:#81c7ef}
 #case-log article{padding:10px 0;border-bottom:1px solid #2a435d;overflow-wrap:anywhere}
 #case-log code{display:block;color:#a9c6e2;font-size:12px;overflow-wrap:anywhere;margin-top:5px}
 #casebook textarea{height:92px;display:block;background:#081729}
 #casebook pre{background:#061020;color:#97f4d5;padding:16px;border:1px solid #274560;border-radius:12px;font:14px/1.65 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
 #casebook input{width:100%;margin:7px 0 15px}
 #casebook .action{display:flex;gap:9px;flex-wrap:wrap;margin-top:18px}
 #casebook a{color:#83f4df}
 #casebook .action button{margin-bottom:4px}
 #casebook progress{width:100%;accent-color:#58edd0;height:7px;margin:12px 0}
 @media(max-width:1260px){#casebook .layout{grid-template-columns:200px minmax(0,1fr) 245px}#casebook #case-nav,#case-main,#case-log{padding:12px}#casebook{font-size:15px}}
 </style>
 <button id="flow-open" hidden>Dossier GLPI →</button>
 <style>
 #audit{width:min(1080px,94vw);background:#091728;color:#eff8ff;padding:0;border:1px solid #33536f;border-radius:18px;font:16px/1.5 system-ui}
 #audit::backdrop{background:#020a17ca}
 #audit footer{display:flex;align-items:center;gap:12px;padding:14px 20px;background:#10273d}
 #audit-list{padding:14px;overflow:auto;background:#0d2035}
 #audit-list button{display:block;width:100%;margin-bottom:6px;text-align:left;font-size:14px}
 #audit-list button[aria-pressed=true]{background:#134043;color:#84f7dc;border-color:#51c7b1}
 #audit-detail{padding:25px;overflow:auto}#audit-detail h2{margin:8px 0 20px;font-size:21px}
 #audit-detail strong{color:#7df0d8}#audit-detail p{background:transparent;padding:7px 0}
 #audit hr{border:0;border-top:1px solid #314763}#audit button:disabled{opacity:.4}
 </style>
 <dialog id="audit" aria-labelledby="audit-title">
 <header><div><small>Décisions IA et échanges · Lecture seule</small><b id="audit-title"></b></div><button id="audit-close">Fermer ×</button></header>
 <div style="display:grid;grid-template-columns:305px 1fr;height:min(570px,62vh)"><nav id="audit-list" aria-label="Événements"></nav><div id="audit-detail" aria-live="polite"></div></div>
 <footer><button id="audit-prev">←</button><span id="audit-count"></span><button id="audit-next">Suivant →</button><small style="flex:1">100 dernières interactions de cette page · Sans texte libre · Production DENY</small><button id="audit-save">Exporter JSON</button></footer>
 </dialog>
 <dialog id="casebook" aria-labelledby="case-name">
 <header><div><small>GAMMA　/　GLPI　·　NOVASHOP　/　LAB</small><b id="case-name"></b></div>
 <div class="line"><strong id="case-state" class="warn"></strong><button id="case-close">Fermer ×</button></div></header>
 <div id="case-tabs"><button id="pick-2">#2　Panne S3</button><button id="pick-3">#3　Image absente</button><button id="pick-4">#4　Latence</button><button id="audit-open">Décisions IA</button><button id="thread-open">Fil Mattermost</button><button id="case-source">Voir les suivis GLPI ↗</button><small>Exercice local · Tickets ouverts</small></div>
 <div class="layout"><nav id="case-nav" aria-label="Cycle de l’incident"></nav>
 <div id="case-main" aria-live="polite"></div><aside id="case-log"></aside></div>
 <footer><span>Simulation locale · Production DENY · Exporter avant de recharger</span><div class="line"><button id="case-export">Exporter le journal</button><button id="case-next" class="primary">Continuer →</button></div></footer>
 </dialog>
`;
 const el=id=>root.getElementById(id);
 const records=new Map(),copilotDecisions=new Map();
 // Local exercise only. Source receipts, chatbot review and response plan have separate scopes.
 const cases={"2":{"name":"Indisponibilité des médias","alert":"Santé du stockage à 0 au lieu de 1. Les trois médias du produit 1 sont indisponibles.","scope":"Le catalogue répond HTTP 200 et la commande HTTP 201. Le défaut concerne la lecture des médias.","hypothesis":"Indisponibilité du chemin commun vers S3. Distinguer une interruption du service d’un défaut réseau ou de passerelle.","question":"Y a-t-il eu un arrêt de maintenance ou une modification de la route vers S3 ? Préciser le changement et son horaire.","plan":"Rétablir le chemin de lecture vers le stockage LAB après contrôle de la cible. Tester les trois médias en lecture seule.","fallback":"Revenir à la configuration réseau précédente si les erreurs persistent. Escalader à l’équipe stockage.","criteria":"Sonde à 1 et trois lectures HTTP 200","incident":"INC-CI-INGEST-a300493248e0b0a74fa4d21a82c0cc39","run":"RUN-AA9E10DF0C1BDAC1","evidence":"EVD-C22B5DAF901ED1D5","scenario":"NOVASHOP_S3_DOWN","when":"2026-12-13T00:16:28+00:00","file":"s3.json","sha256":"de0748da8ebb65c5ad6119e447659e94168b9fbb0e4041d51bf4abe8b3e81a78","during":[["products/1/image.png",503,11.088],["products/1/description.txt",503,6.991],["products/1/demo.mp4",503,10.525]],"after":[["products/1/image.png",200,9.709],["products/1/description.txt",200,8.37],["products/1/demo.mp4",200,9.443]],"signal":1.0},"3":{"name":"Image produit introuvable","alert":"Indicateur d’objet absent à 1. L’image du produit 1 répond HTTP 404.","scope":"La description et la vidéo répondent HTTP 200. La sonde S3 est disponible. La panne générale est peu probable.","hypothesis":"Objet absent ou clé incorrecte. Comparer la clé attendue à la version publiée et vérifier la politique de rétention.","question":"Le retrait de products/1/image.png était-il volontaire ? Quelle version de référence faut-il conserver ?","plan":"Restaurer dans le LAB la version de référence de l’image si le retrait est involontaire. Comparer son empreinte avant publication.","fallback":"Annuler la restauration si la version est incorrecte. Transmettre au responsable du catalogue.","criteria":"Image HTTP 200 et empreinte identique à la référence","incident":"INC-CI-INGEST-793e5fd3558ed4c0c8c26581726fda97","run":"RUN-AA13C79BD7899E99","evidence":"EVD-DD01C92922FACC73","scenario":"NOVASHOP_S3_MEDIA_MISSING","when":"2026-12-13T00:16:52+00:00","file":"s3.json","sha256":"de0748da8ebb65c5ad6119e447659e94168b9fbb0e4041d51bf4abe8b3e81a78","during":[["products/1/image.png",404,10.444],["products/1/description.txt",200,8.702],["products/1/demo.mp4",200,9.621]],"after":[["products/1/image.png",200,10.08]],"signal":true},"4":{"name":"Dégradation des lectures S3","alert":"Sonde à 811 ms pour un seuil de 500 ms. Trois lectures dépassent 800 ms malgré HTTP 200.","scope":"La sonde de disponibilité est à 1. Le catalogue répond HTTP 200. Les temps de réponse révèlent la dégradation.","hypothesis":"Un délai réseau de 800 ms est documenté dans le test. Il explique le scénario injecté sans établir une cause en production.","question":"Confirmez-vous une injection de délai sur le chemin S3 ? Indiquer son périmètre et la fenêtre du test.","plan":"Retirer le délai de test sur la cible LAB identifiée, puis comparer la sonde et les trois temps de lecture au seuil.","fallback":"Restaurer le profil réseau initial et escalader au réseau si la sonde reste au-dessus du seuil.","criteria":"Sonde et trois lectures sous 500 ms avec HTTP 200","incident":"INC-CI-INGEST-34e4c31b25ac2b664222c9298927500f","run":"RUN-7D7467F3E5D1AB57","evidence":"EVD-7FBF4F0DE2791545","scenario":"NOVASHOP_S3_LATENCY","when":"2026-12-13T00:17:18+00:00","file":"s3-latency.json","sha256":"ad7831a10c954e024fada281a7c80b03f84f8d40df0da925f820da8e6dfe07fe","during":[["products/1/image.png",200,812.787],["products/1/description.txt",200,812.891],["products/1/demo.mp4",200,812.723]],"after":[["products/1/image.png",200,10.822],["products/1/description.txt",200,9.447],["products/1/demo.mp4",200,8.505]],"signal":7.997}};
 const reviews={"2":{"review_id":"NAI-8617d4e241e046c693dee0a16cdd2fc2","receipt_sha256":"5c7f0b331aab22d1c5bbeeb0629d3f7abb4e497e8c21b3211693d9e1dfa155f4","receipt_persisted":true,"analyst":{"candidate_id":"C001","evidence_ids":["EVD-C22B5DAF901ED1D5"],"verdict":"SELECT_CANDIDATE"},"critic":{"candidate_id":"C001","evidence_ids":["EVD-C22B5DAF901ED1D5"],"verdict":"AGREE_CANDIDATE"},"review_sha256":"a2169a7bdedbecbdbb7bf8d5cde1cab4795989bbc634bce8cc1f16253610af8b","case_sha256":"8954213124c9711c6061376adac6365b3ef74ca5935f744881e74936df08de5c","context_sha256":"ec00c9caee464c12026a2590501251a880f5949532785cb1da56e196ebcd758b","evidence":[{"evidence_id":"EVD-C22B5DAF901ED1D5","payload_hash":"1af1a74b3b70d45c25a49ce7fa6928ba60a3f9317c65bf93d873d011b218f5f6"}],"state":"OBSERVATION_SUPPORTED","root_cause":"UNKNOWN","operational_decision":"DENY","learn_eligible":false,"action_authorized":false,"production_authorized":false,"causality_established":false,"invocations":[{"role":"ANALYST","model":"qwen2.5:0.5b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":204,"latency_ms":2811.457},{"role":"CRITIC","model":"qwen2.5:7b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":265,"latency_ms":39954.989}]},"3":{"review_id":"NAI-91af09465bde4470b6ba4d0006da6b1f","receipt_sha256":"6ca2e0ded96ce819087984b35fa5d35b660135454ec45a0ea03d4050a50a4edb","receipt_persisted":true,"analyst":{"candidate_id":"C001","evidence_ids":["EVD-DD01C92922FACC73"],"verdict":"SELECT_CANDIDATE"},"critic":{"candidate_id":"C001","evidence_ids":["EVD-DD01C92922FACC73"],"verdict":"AGREE_CANDIDATE"},"review_sha256":"0a524586abd5e27ac393a5e5db7f5f7d17eeebd0061c352d2cb28358ca0274dc","case_sha256":"c85e5af87bd198b2bb9ec27d7830b56b6d922150a7e6993605c1308e76df46f7","context_sha256":"df30cfbecee94d36ec3371cb794546a00316f0d46d0e84d0f6976f91b810ce7e","evidence":[{"evidence_id":"EVD-DD01C92922FACC73","payload_hash":"402737ca6f65dd39a65b474a0d507f9514fc76f7a707d20a998863b857808460"}],"state":"OBSERVATION_SUPPORTED","root_cause":"UNKNOWN","operational_decision":"DENY","learn_eligible":false,"action_authorized":false,"production_authorized":false,"causality_established":false,"invocations":[{"role":"ANALYST","model":"qwen2.5:0.5b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":204,"latency_ms":2949.149},{"role":"CRITIC","model":"qwen2.5:7b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":265,"latency_ms":41287.886}]},"4":{"review_id":"NAI-d9a256ab36404c86bf37cf4b187c83cb","receipt_sha256":"b901f7137927940694f6d9465958264893ca51db184fa53069f2010216b9f6db","receipt_persisted":true,"analyst":{"candidate_id":"C001","evidence_ids":["EVD-7FBF4F0DE2791545"],"verdict":"SELECT_CANDIDATE"},"critic":{"candidate_id":"C001","evidence_ids":["EVD-7FBF4F0DE2791545"],"verdict":"AGREE_CANDIDATE"},"review_sha256":"edf28b17593a59816b650f4c36e90249d2cfc6a059e4e66f8437f48784ef68a3","case_sha256":"e5af01d178907908cdbf3f59c9c1dd0f20996885b8a410fc78b5b6954fb57754","context_sha256":"9ed22428dc86e4feb6e95ef2c5704b455d7eac6a8ce94ecb9e39d91b70d53c41","evidence":[{"evidence_id":"EVD-7FBF4F0DE2791545","payload_hash":"8bc9b9a64494e2f73e780bd8ab6ccab7486eed2b44c3e2ddbc5553c28ce3b6ae"}],"state":"OBSERVATION_SUPPORTED","root_cause":"UNKNOWN","operational_decision":"DENY","learn_eligible":false,"action_authorized":false,"production_authorized":false,"causality_established":false,"invocations":[{"role":"ANALYST","model":"qwen2.5:0.5b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":221,"latency_ms":2872.494},{"role":"CRITIC","model":"qwen2.5:7b-instruct","prompt_version":"E33_V3","status":"VALIDATED","provider_identity_attested":false,"total_tokens":282,"latency_ms":42139.371}]}};
 const thread=[["Coordination","Ticket GLPI #2 · RUN-AA9E10DF0C1BDAC1 · EVD-C22B5DAF901ED1D5","Rattacher la discussion au bon incident avant toute interprétation."],["Analyst","C001 retenu · Image, description et vidéo en HTTP 503. Le catalogue répond en HTTP 200.","Les trois lectures échouent ensemble. Le catalogue reste accessible, ce qui limite le périmètre observé."],["Critic","Accord sur le signal C001 · Cause inconnue · Production DENY.","La même preuve confirme les erreurs, sans distinguer le réseau, la passerelle et le stockage. Aucune seconde source indépendante."],["Astreinte SRE","Y a-t-il eu un arrêt de maintenance ou une modification de la route vers S3 ? Préciser le changement et son horaire.","Comparer les horaires de changement et de panne avant de choisir une intervention."],["Coordination","Décision humaine requise pour la simulation. Vérifier la cible, puis contrôler la sonde et les trois médias.","Une réponse technique ne vaut pas approbation. Exiger une sonde à 1 et trois HTTP 200 avant de déclarer la récupération."]];
 const extraThreads={"3":[["Coordination","Ticket GLPI #3 · RUN-AA13C79BD7899E99 · EVD-DD01C92922FACC73","Vérifier la correspondance du ticket, du Run et de la preuve avant de répondre."],["Analyst","C001 retenu · Indicateur d’objet absent à 1. L’image du produit 1 répond HTTP 404.","La description et la vidéo répondent en HTTP 200. Vérifier la clé de l’image avant de toucher au stockage."],["Critic","Accord sur le signal C001 · Cause inconnue · Production DENY.","Un HTTP 404 ne distingue pas un retrait volontaire, une clé incorrecte et une perte de fichier. La même preuve ne confirme pas la cause."],["Astreinte SRE","Le retrait de products/1/image.png était-il volontaire ? Quelle version de référence faut-il conserver ?","Demander la version au propriétaire. Sans confirmation, suspendre la restauration pour éviter de rétablir un contenu retiré."],["Coordination","Décision humaine requise pour la simulation. Critères de contrôle — Image HTTP 200 et empreinte identique à la référence.","Une réponse ne vaut pas autorisation. Annuler la restauration si la version est incorrecte. Transmettre au responsable du catalogue."]],"4":[["Coordination","Ticket GLPI #4 · RUN-7D7467F3E5D1AB57 · EVD-7FBF4F0DE2791545","Vérifier la correspondance du ticket, du Run et de la preuve avant de répondre."],["Analyst","C001 retenu · Sonde à 811 ms pour un seuil de 500 ms. Trois lectures dépassent 800 ms malgré HTTP 200.","Les trois lectures répondent en HTTP 200. La plus lente prend 812,891 ms. La disponibilité seule masque la dégradation."],["Critic","Accord sur le signal C001 · Cause inconnue · Production DENY.","Le délai de 800 ms est documenté dans cet exercice. Les mesures ne suffisent pas à attribuer un incident réel au réseau."],["Astreinte SRE","Confirmez-vous une injection de délai sur le chemin S3 ? Indiquer son périmètre et la fenêtre du test.","Recouper la fenêtre du test avec la hausse des temps de réponse avant de proposer le retrait du délai simulé."],["Coordination","Décision humaine requise pour la simulation. Critères de contrôle — Sonde et trois lectures sous 500 ms avec HTTP 200.","Une réponse ne vaut pas autorisation. Restaurer le profil réseau initial et escalader au réseau si la sonde reste au-dessus du seuil."]]};
 const labels=["Réception","Investigation","Collecte CLI","Cause racine","Demande HITL","Proposition","Décision","Exécution","Santé","Rapport final"];
 const book=el("casebook"),states=new Map();
 let cid=0,step=0;
 const esc=x=>String(x).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
 const block=(s,c="")=>'<div class="box '+c+'">'+esc(s)+'</div>';
 const field=(id,label,initial="")=>'<label>'+esc(label)+'<textarea id="'+id+'" maxlength="700" required>'+esc(initial)+'</textarea></label>';
 const stageNames=["Alerte reçue","En investigation","Collecte en cours","Cause à qualifier","En attente humaine","Plan à examiner","Décision attendue","Prêt pour la simulation","Santé à vérifier","Rapport disponible"];
 const lines=rows=>rows.map(([k,status,ms])=>k.padEnd(30)+" HTTP "+status+"    "+ms.toFixed(3)+" ms").join("\n");
 // A read-only view over fixed receipts and this page's structured events.
 const trail=new Map(),audit=el("audit");
 function marker(id,view){
  if(!embedded||!cases[id])return;
  const c=cases[id];
  document.dispatchEvent(new CustomEvent("gamma:review-navigation",{
   detail:{run:c.run,incident:c.incident,evidence:c.evidence,view}
  }));
 }
 function note(title,why,source=app){
  if(!eligible())return;
  const list=trail.get(ticket)||[];
  list.push({source,title,why,utc:new Date().toISOString()});
  trail.set(ticket,list.slice(-100));
 }
 function rationale(id){
  const c=cases[id],r=reviews[id];
  return [
   {source:"Analyst",title:r.analyst.verdict+" · C001",why:c.alert+" "+c.scope},
   {source:"Critic",title:r.critic.verdict+" · C001",why:"Même preuve "+c.evidence+". "+c.during.map(([path,status,ms])=>path+" · "+status+" / "+ms+" ms").join("  •  ")+". Cet accord porte sur le signal. Il ne fournit pas de seconde observation indépendante."},
   {source:"Politique",title:"DENY · Cause UNKNOWN",why:"La causalité reste à établir. Piste à vérifier en LAB — "+c.hypothesis+" Aucune autorisation d’action ou d’apprentissage."},
   {source:"HITL proposé",title:c.question,why:"Lever l’incertitude avant de proposer le plan. Vérification attendue — "+c.criteria+". Repli — "+c.fallback}
  ];
 }
 function timeline(id){
  const c=cases[id];
  return {format:"GAMMA_DEMO_REVIEW_V1",campaign:"49044515561",ticket:id,run_id:c.run,incident_id:c.incident,
   scenario_id:c.scenario,evidence_id:c.evidence,review:reviews[id],production_authorized:false,
   events:[...rationale(id).map(e=>({...e,kind:"Lecture guidée"})),
    ...(id===2?thread:extraThreads[id]).map(([role,title,why])=>({source:"Mattermost · "+role,title,why,kind:"Scénario LAB"})),
    ...(trail.get(id)||[]).map(e=>({...e,kind:"Interaction locale"}))].map((e,i)=>({seq:i+1,...e}))};
 }
 function explain(id){
  const r=reviews[id];
  return ["VERDICTS ARCHIVÉS · JUSTIFICATIONS RECONSTITUÉES À PARTIR DES MESURES",
   "Revue "+r.review_id+" · "+r.review_sha256,"Reçu "+r.receipt_sha256,
   ...r.invocations.map(i=>i.role+" · "+i.model+" · "+i.prompt_version+" · "+i.status),
   "Modèles historiques, identité fournisseur non attestée. Messages Mattermost scénarisés. Interactions de cette page hors registre.",
   ...timeline(id).events.map(e=>e.seq+" · "+e.kind+" · "+(e.utc||"")+" "+e.source+" — "+e.title+"\n"+e.why)].join("\n");
 }
 function showAudit(threadOnly=false){
  if(!refresh()||!cases[ticket])return;
  const data=timeline(ticket),r=data.review,events=data.events;
  let index=threadOnly===true||app==="Mattermost"?4:0;
  function show(n){
   index=n;
   const e=events[n];
   marker(data.ticket,n<4?["analyst","critic","policy","request"][n]:e.kind==="Scénario LAB"?"thread-"+(n-4):"interaction");
   el("audit-detail").scrollTop=0;
   el("audit-title").textContent="GLPI nº "+ticket+" · "+cases[ticket].name;
   el("audit-list").innerHTML=events.map((v,i)=>'<button aria-pressed="'+(i===n)+'">'+String(v.seq).padStart(2,"0")+"　"+esc(v.source)+'</button>').join("");
   Array.from(el("audit-list").children).forEach((b,i)=>b.onclick=()=>show(i));
   el("audit-list").children[n].scrollIntoView({block:"nearest"});
   el("audit-detail").innerHTML='<small>'+esc(e.kind+" · "+(e.utc||"Ordre pédagogique"))+'</small><h2>'+esc(e.title)+'</h2><strong>Pourquoi</strong><p>'+esc(e.why)+'</p>'+
    '<hr><p>'+esc(data.run_id+" · "+data.evidence_id)+'</p><small>Revue '+esc(r.review_id)+'</small>'+
    '<p>'+r.invocations.map(v=>esc(v.role+" · "+v.model+" · "+v.prompt_version+" · "+v.status)).join("<br>")+'</p>'+
    '<small>Modèles historiques · Identité fournisseur non attestée</small><p>Les verdicts proviennent du registre. Les explications sont déduites des mesures. Les messages Mattermost sont scénarisés.</p>';
   if(e.kind==="Scénario LAB"){
    const label=el("audit-detail").querySelector("small");
    label.textContent="Mattermost · Fil simulé nº "+data.ticket+" · Message "+(n-3)+" / 5";
    const byline=document.createElement("strong");
    byline.textContent=e.source.split(" · ")[1];
    label.after(byline);
   }
   el("audit-count").textContent=(n+1)+" / "+events.length;
   el("audit-prev").disabled=n===0;el("audit-next").disabled=n===events.length-1;
  }
  el("audit-prev").onclick=()=>show(index-1);
  el("audit-next").onclick=()=>show(index+1);
  el("audit-save").onclick=()=>{
   if(!refresh()||ticket!==data.ticket)return;
   const a=document.createElement("a");
   a.download="GAMMA-"+data.run_id+".json";
   a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
  audit.showModal();show(index);
 }
 el("thread-open").onclick=()=>showAudit(true);
 el("audit-close").onclick=()=>audit.close();
 el("audit-open").onclick=el("audit-chat").onclick=showAudit;
 function sandbox(id){
  return id===2?{route:"indisponible"}:id===3?{image:"absente"}:{delayMs:800};
 }
 function replay(id,fail){
  const before=sandbox(id),trial={...before};
  if(fail)return {passed:false,text:"Précontrôle simulé en échec. Cible indisponible. État inchangé · "+JSON.stringify(before)};
  if(id===2)trial.route="disponible";
  if(id===3)trial.image="version de référence";
  if(id===4)trial.delayMs=0;
  const passed=id===2?trial.route==="disponible":id===3?trial.image==="version de référence":trial.delayMs===0;
  return {passed,text:"Modèle local · "+JSON.stringify(before)+" → "+JSON.stringify(trial)};
 }
 function statusOf(s){return s.end||(s.at===4&&!s.request?"Demande à préparer":stageNames[s.at]);}
 function report(id,s){
  const c=cases[id];
  return [s.end?"RAPPORT FINAL DE SIMULATION":"JOURNAL PROVISOIRE","GLPI nº "+id+" · "+c.name,
   "NovaShop / novashop-s3 · "+c.scenario,c.incident,c.run+" · "+c.evidence,
   "Alerte Prometheus UTC "+c.when,"CI 49044515561 · "+c.file,"SHA-256 "+c.sha256,
   "État local · "+statusOf(s),explain(id),
   "Décision sur le plan · "+(s.approved?"Simulation autorisée":s.end?.startsWith("Refus")?"Refus":"Aucune autorisation"),
   "Exécution · "+(s.executed?"Simulée":s.end?.startsWith("Échec")?"Échec simulé avant modification":"Non effectuée"),
   "Contrôle de santé historique · "+(s.health||"Non effectué"),"GLPI historique ouvert · RCA UNKNOWN · Production DENY",
   "Exercice local sans action infrastructure. Les mesures après incident proviennent du LAB historique, pas de cette simulation.",
   "",...s.log.map(r=>r.time+"  "+labels[r.i]+" · "+r.title+"\n"+r.text+"\n"),
   "Suite · "+(s.next||"Poursuivre la qualification. Ne pas clôturer le ticket."),
   "Cause non attestée. Conserver les preuves, vérifier la récidive et faire confirmer le résultat par le propriétaire du service."].join("\n");
 }
 function openCase(){
  if(!refresh()||app!=="GLPI"||!ticket||!cases[ticket])return;
  cid=ticket;close();
  if(!states.has(cid))states.set(cid,{at:0,log:[],draft:{}});
  step=states.get(cid).at;
  drawCase();
  book.showModal();
 }
 function drawCase(){
  const c=cases[cid],s=states.get(cid),m=el("case-main");
  marker(cid,step===2&&s.collected?"collected":step===4&&s.request?"pending":step===8&&s.health?"checked":"phase-"+step);
  const now=step===s.at&&!s.end;
  const item=s.log.filter(r=>r.i===step).map(r=>r.text).join("\n\n");
  el("case-name").textContent="Incident nº "+cid+" · "+c.name;
  el("case-state").textContent=statusOf(s);
  el("case-export").textContent=s.end?"Télécharger le rapport TXT":"Exporter le journal";
  for(const id of [2,3,4]){
   el("pick-"+id).hidden=!embedded&&cid!==id;
   el("pick-"+id).setAttribute("aria-pressed",String(id===cid));
  }
  el("case-nav").innerHTML='<div class="tag">Cycle de traitement</div><progress max="10" value="'+(s.end?10:s.at)+'"></progress>'+labels.map((v,i)=>
   '<button id="phase-'+i+'" aria-pressed="'+(step===i)+'" '+(i>s.at?'disabled':'')+'><span>'+String(i+1).padStart(2,"0")+'</span>'+v+'</button>').join("");
  labels.forEach((v,i)=>el("phase-"+i).onclick=()=>{if(i<=s.at){step=i;drawCase();}});
  el("case-log").innerHTML='<div class="tag">Identifiants liés</div><code>'+c.run+'</code><code>'+c.evidence+'</code><code>'+c.incident+'</code><h3>Activité locale</h3>'+
   (s.log.length?s.log.slice().reverse().map(r=>'<article><small>'+esc(r.time.slice(11,19))+' UTC</small>'+labels[r.i]+' · '+esc(r.title)+'</article>').join(""):'<small>En attente de prise en charge</small>')+
   '<h3>Garde-fous</h3><small>Critic · signal confirmé<br>Cause · non établie<br>Exécution réelle · interdite<br>Ticket source · ouvert</small>';
  el("case-source").hidden=!embedded;
  const buttons=[];
  const act=(id,text,fn,style="primary")=>buttons.push({id,text,fn,style});
  function log(title,text){
   note(labels[step]+" · "+title,["Identifier le périmètre et le responsable.",c.scope,"Vérifier les observations sur "+c.file,c.hypothesis,c.question,c.plan,"Décision motivée dans le rapport local. Aucun droit opérationnel.",c.fallback,c.criteria,"Conserver une trace du résultat."][step]);
   s.log.push({i:step,title,text,time:new Date().toISOString()});
  }
  function done(title,text){
   log(title,text);s.draft={};step=++s.at;drawCase();
  }
  function end(status,next){
   s.end=status;s.next=next;s.at=step=9;s.draft={};drawCase();
  }
  function val(id){
   const f=el(id),v=f.value.trim();
   if(!v){f.focus();el("case-error").textContent="Complétez le champ requis avant de continuer.";}
   return v;
  }
  const cli=phase=>"python incident_cli.py "+cid+" "+phase+"\n"+lines(c[phase]);
  let body="";
  if(step===9){
   body=block(s.next,"accent")+'<pre id="case-report">'+esc(report(cid,s))+'</pre>';
  }else if(!now){
   body=block(item?item:"Étape non exécutée. "+statusOf(s),"accent");
  }else if(step===0){
   body=block(c.alert,"accent")+block("Prometheus · "+c.when+"\nService NovaShop · novashop-s3\n"+c.scenario+"\n"+c.scope)+
    field("owner","Responsable de suivi · rôle ou initiales","Astreinte SRE")+
    '<small>Utilisez des données fictives. Les réponses et motifs apparaîtront dans le rapport local.</small>';
   act("take","Prendre en charge",()=>{const v=val("owner");if(v){s.owner=v;done("Pris en charge",c.alert+"\n"+c.scope+"\nResponsable · "+v);}});
  }else if(step===1){
   body=block(c.scope,"accent")+block("Analyst · candidat C001\nCritic · accord sur le signal observé, sans causalité établie.\n"+c.evidence)+
    block("À vérifier · "+dossiers[cid][5]);
   act("investigate","Ouvrir la collecte",()=>done("Signal qualifié",c.scope+"\nAnalyst et Critic · accord sur C001, causalité non démontrée."));
  }else if(step===2){
   body=block("Lecture locale de "+c.file+" · CI 49044515561. Le bouton analyse les mesures embarquées. La commande Python reproduit le contrôle hors ligne.")+'<pre>python incident_cli.py '+cid+' during</pre>';
   if(!s.collected)act("collect","Analyser les mesures",()=>{s.collected=true;drawCase();});
   else{
    const failures=c.during.filter(r=>r[1]!==200).length,peak=Math.max(...c.during.map(r=>r[2]));
    const out=cli("during")+"\n\nErreurs HTTP · "+failures+"/3    Maximum · "+peak.toFixed(3)+" ms";
    body='<pre id="cli-result">'+esc(out)+'</pre>'+block("Source · "+c.file+"\nSHA-256 · "+c.sha256);
    act("attach","Joindre au dossier",()=>done("Extrait vérifié",out));
   }
  }else if(step===3){
   body=block("Hypothèse · "+c.hypothesis,"accent")+block("Cause racine inconnue. Une corrélation ou une réponse humaine ne constitue pas une preuve indépendante.")+field("analysis","Analyse complémentaire ou doute à lever",c.question);
   act("qualify","Consigner l’hypothèse",()=>{const v=val("analysis");if(v)done("RCA inconnue",c.hypothesis+"\nNote SRE · "+v+"\nRCA UNKNOWN");});
  }else if(step===4){
   if(!s.request){
    body=field("request","Question au responsable du service",c.question)+field("target","Destinataire dans la simulation","Responsable NovaShop")+
     '<small>Aucun message externe. Une autre personne peut répondre sur cet écran.</small>';
    act("send-request","Créer la demande locale",()=>{const q=val("request"),v=q&&val("target");if(v){s.request=v+" · "+q;log("Information demandée",s.request);drawCase();}});
   }else{
    body=block("Demande en attente · "+s.request,"accent")+field("reply-by","Répondant · rôle ou initiales")+field("reply","Réponse humaine, source ou référence du changement");
    act("respond","Enregistrer la réponse",()=>{const v=val("reply-by"),a=v&&val("reply");if(a){s.reply=v+" · "+a;done("Réponse reçue",s.reply+"\nCette réponse ne vaut pas approbation.");}});
    act("escalate","Sans réponse · escalader",()=>{log("Sans réponse","Décision suspendue. Aucune exécution.");end("Escalade · en attente","Relancer le responsable du service et maintenir le ticket ouvert.");},"warn");
   }
  }else if(step===5){
   body=block("Réponse humaine · "+s.reply)+block("Proposition LAB · "+c.plan,"accent")+block("Critères · "+c.criteria+"\nRepli · "+c.fallback)+
    '<small>Si la réponse contredit le plan, choisissez le refus à la prochaine étape.</small>';
   act("submit-plan","Soumettre à la décision humaine",()=>done("Plan proposé",c.plan+"\nCritères · "+c.criteria+"\nRepli · "+c.fallback));
  }else if(step===6){
   body=block(c.plan,"accent")+block("Réponse reçue · "+s.reply+"\nCritic valide uniquement l’observation. Cette décision porte sur le rejeu pédagogique. Production DENY.")+
    field("judge","Décideur · rôle ou initiales")+field("why","Motif obligatoire et conditions de la décision");
   function choose(yes){
    const who=val("judge"),reason=who&&val("why");if(!reason)return;
    const desc=who+" · "+reason;
    if(yes){s.approved=true;done("Simulation autorisée","Accord de simulation · "+desc);}
    else{log("Refus","Refus · "+desc+"\nAucune exécution ni vérification post-action.");end("Refus · ticket ouvert","Réviser le plan avec le décideur.");}
   }
   act("accept-plan","Autoriser la simulation",()=>choose(true));
   act("deny-plan","Refuser le plan",()=>choose(false),"bad");
  }else if(step===7&&s.approved){
   body=block(c.plan,"accent")+block("Le rejeu local ne modifie aucun service. L’action historique relevait de l’opérateur CI. Aucun Worker GAMMA attesté.")+
    block("En cas d’échec · "+c.fallback);
   act("simulate","Simuler l’exécution",()=>{const result=replay(cid,false);if(!result.passed)return;s.executed=true;s.trace=result.text;done("Rejeu terminé","Exécution simulée · "+c.plan+"\n"+s.trace+"\nAucune commande réelle. État de santé à contrôler.");});
   act("simulate-failure","Simuler un échec",()=>{log("Échec simulé",replay(cid,true).text+"\n"+c.fallback);end("Échec · escalade",c.fallback);},"warn");
  }else if(step===8&&s.executed){
   body=block(s.trace)+block("Critères attendus · "+c.criteria,"accent")+block("Comparaison avec les mesures archivées après incident. Ces données ne prouvent pas l’effet de votre simulation.");
   if(!s.health){
    act("verify-health","Vérifier la santé",()=>{
     const ok=c.after.length===(cid===3?1:3)&&c.after.every(r=>r[1]===200)&&(cid===2?c.signal===1:cid===3?c.signal===true:c.signal<500&&c.after.every(r=>r[2]<500));
     s.health=ok?"PASS":"FAIL";drawCase();
    });
   }else{
    const out=cli("after")+"\n"+(cid===2?"Santé S3 · "+c.signal:cid===3?"Empreinte identique · "+(c.signal?"oui":"non"):"Sonde · "+c.signal+" ms")+"\n"+s.health+" · "+c.criteria;
    body+='<pre id="health-result">'+esc(out)+'</pre>';
    act("finish","Générer le rapport final",()=>{log(s.health,out+"\nContrôle historique uniquement.");end(s.health==="PASS"?"Santé LAB vérifiée":"Contrôle en échec",s.health==="PASS"?"Faire confirmer la santé actuelle avant toute clôture. Le ticket historique reste ouvert.":c.fallback);});
   }
  }
  m.innerHTML='<div class="tag">Étape '+(step+1)+' / 10　·　'+esc(c.scenario)+'</div><h2>'+labels[step]+'</h2>'+body+'<div class="action">'+buttons.map(a=>'<button id="'+a.id+'" class="'+a.style+'">'+a.text+'</button>').join("")+'</div><div class="bad" role="alert" id="case-error"></div>';
  for(const input of m.querySelectorAll("textarea")){
   input.value=s.draft[input.id]??input.value;
   input.oninput=()=>{s.draft[input.id]=input.value;};
  }
  for(const a of buttons)el(a.id).onclick=()=>{if(refresh()&&ticket===cid&&book.open&&step===s.at&&!s.end)a.fn();};
  m.scrollTop=0;
  el("case-next").hidden=step===s.at;
  el("case-next").textContent=s.end?"Voir le rapport":"Reprendre →";
  el("case-next").onclick=()=>{step=s.at;drawCase();};
 }
 el("case-source").onclick=()=>{
  if(embedded&&refresh()&&cid===ticket){
   book.close();by("link-"+({2:0,3:3,4:1}[cid])).click();
   by("link-steps").lastElementChild.click();
  }
 };
 el("case-close").onclick=()=>book.close();
 el("flow-open").onclick=openCase;
 for(const id of [2,3,4])el("pick-"+id).onclick=()=>{
  if(!embedded||id===cid)return;
  book.close();by("link-"+({2:0,3:3,4:1}[id])).click();refresh();openCase();
 };
 el("case-export").onclick=()=>{
  if(!refresh()||cid!==ticket)return;
  const data=report(cid,states.get(cid));
  const link=document.createElement("a");
  link.download="GLPI-"+cid+"-"+(states.get(cid).end?"rapport":"journal")+".txt";
  link.href=URL.createObjectURL(new Blob([data],{type:"text/plain;charset=utf-8"}));
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
 };

 let active="",app="",ticket=0,detail="",proposal="";
 function say(text,kind=""){
  const p=document.createElement("p");
  p.textContent=text;p.className=kind;
  const feed=el("feed");feed.append(p);
  if(feed.childElementCount>32)feed.firstChild.remove();
  feed.scrollTop=feed.scrollHeight;
 }
 function close(){
  version++;lock(false);
  el("flow-open").hidden=app!=="GLPI"||!ticket;
  el("panel").hidden=true;el("launch").hidden=false;
  el("launch").setAttribute("aria-expanded","false");
  el("review").hidden=true;
  el("ask").value=el("reason").value=proposal="";
  el("feed").replaceChildren();
 }
 function refresh(){
  const target=!embedded?document.body:by("wall")?.open?by("wall"):by("gx-viewer")?.open?by("gx-viewer"):document.body;
  if(host.parentNode!==target)target.append(host);
  const c=context(),id=JSON.stringify(c);
  if(id===active)return true;
  if(audit.open)audit.close();
  if(book.open)book.close();
  active=id;close();host.hidden=!c;
  [app,ticket,detail]=c||["",0,""];
  el("flow-open").hidden=app!=="GLPI"||!ticket;
  return false;
 }
 function redisBoard(){return app==="Grafana"&&(/gamma-redis|Grafana · Redis/.test(detail));}
 function guidedContext(){return embedded&&!by("wall-guided").hidden && (by("wall").open||by("wall").tagName==="DIV");}
 function intro(){
  if(guidedContext()&&app!=="Grafana")return by("gd-detail").hidden?by("gd-note").textContent:by("gd-answer").textContent;
  if(embedded&&app==="vCenter"){
   if(by("vc-walk")&&!by("vc-walk").hidden)return by("vc-explain").textContent+" "+by("vc-state").textContent+" · "+by("vc-reading").textContent+" réponses.";
   return by("vc-caption").textContent;
  }
  if(redisBoard())return "Redis devient indisponible, puis revient en ligne. Pendant la panne, le catalogue répond HTTP 200 et la commande est créée avec le code 201. Les trois relectures répondent HTTP 200.";
  if(app==="Grafana"&&ticket)return dossiers[ticket][0]+" · "+dossiers[ticket][4]+
   (ticket===4?" La plus lente des trois lectures HTTP prend 812,891 ms.":ticket===3?" Les phases avant et après ne sont pas documentées.":" Après le test, les trois médias répondent HTTP 200.")+
   "\nPour la revue, ouvrez le ticket GLPI nº "+ticket+".";
  if(ticket)return dossiers[ticket][0]+" · "+dossiers[ticket][4]+"\n"+dossiers[ticket][1];
  if(embedded&&app==="Portail"&&detail==="Chronologie"&&by("trace-reading"))return by("trace-clock").textContent+" · "+by("trace-reading").textContent;
  if(embedded&&app==="Portail"&&detail==="NovaShop"){
   const card=by("wall-body").querySelector(".rail.note");
   if(card)return "Pendant l’incident · "+card.textContent;
  }
  if(app==="Mattermost")return "Commandes de démo : /aiops status, incident, rca ou evidence. Aucun ticket vérifié pour ce canal.";
  if(app==="GLPI")return "Ticket sans avis Analyst et Critic lié. La revue est indisponible. Dans Intégrations, sélectionnez un ticket S3 nº 2, 3 ou 4.";
  if(app==="Grafana"&&/gamma-guided|Comparaison des diagnostics/.test(detail))return "Paiement et Pic de latence passent de 40 à 160 ms dans la simulation. Aucun rétablissement n’est démontré.";
  if(app==="Grafana"&&/gamma-vcenter|Grafana · Comparaison/.test(detail))return "Après intervention simulée, aucune sonde ne répond dans le cas A. Les cinq répondent dans le cas B.";
  if(app==="Grafana"&&/gamma-core-noc|Grafana · Core/.test(detail))return "La campagne 52804505439 illustre trois Runs et trois preuves enregistrées ensemble à +02:03. Vérifiez la période avant de comparer.";
  if(app==="Grafana")return "Choisissez une série ou un repère pour lire les mesures. Les tableaux de démo sont archivés. Pour la revue d’un incident, ouvrez le ticket GLPI lié.";
  return "Dans Intégrations, ouvrez un ticket S3 pour consulter Analyst et Critic. Parcours compare les diagnostics. vCenter distingue les deux résultats après intervention.";
 }
 function evidence(){
  if(guidedContext()){
   if(app==="GLPI")return "CI 52759325327 · Ticket synthétique nº 1. Aucun lien vérifié avec le Run de latence.";
   if(app==="Grafana")return "CI 52039306350 · Paiement et Twin ont chacun quatre preuves. Le pic de latence en a deux. Aucun temps de réponse propre à NAS_1.";
   return "CI 52039306350 · "+detail+" · "+by("gd-values").innerText.replaceAll("\n"," · ");
  }
  if(app==="vCenter")return detail==="Diagnostic IA"?"E36 · CI 52752640208 · Diagnostic indépendant des dossiers A et B.":"E36 · CI 52752640208 · "+detail+" · Quatre preuves initiales et trois de comparaison. Aucun ticket GLPI associé.";
  if(redisBoard())return "CI 49044515561 · redis.json · Santé Redis 1 → 0 → 1. Catalogue pendant la panne 19,505 ms. Création 17,905 ms. Aucun ticket GLPI lié.";
  const d=dossiers[ticket];
  return d?"GLPI nº "+ticket+" · "+d[1]+"\n"+d[2]+"\nRevue "+d[3]+"… · CI 49044515561":"Aucune preuve de ticket liée à cet écran. Je ne peux pas en déduire une décision.";
 }
 function critic(){
  if(guidedContext())return app==="GLPI"?"Aucun avis Critic associé à ce ticket indépendant.":"Les captures de diagnostic montrent une évaluation par règles. Aucun avis Critic lié ne permet de conclure à une cause ou à un rétablissement.";
  if(app==="vCenter")return "L’observation est étayée. La cause reste inconnue. La simulation ne permet ni exécution ni apprentissage automatique.";
  return ticket?"Analyst a retenu C001. Critic confirme l’observation sur la même preuve. La cause reste inconnue. Aucun droit d’exécution. "+cases[ticket].alert+" "+cases[ticket].scope:"Aucun avis Critic lié à un ticket sur cet écran.";
 }
 function eligible(){return !!ticket&&(app==="GLPI"||app==="Mattermost");}
 const pending=new Map();
 // Only the guided offline export supplies the fixed LAB state table.
 const sessionCases=null;
 const sessionStatus=new Map();
 const sessionKey=id=>"gamma.s3.review.v1."+id;
 const forget=document.createElement("button");
 forget.id="forget-review";
 forget.textContent="Effacer la revue de cet onglet";
 forget.hidden=true;
 el("quick").append(forget);
 function verdict(state){
  return state==="accepted"?"Simulation validée":"Proposition refusée";
 }
 function decisionText(id,state,actor){
  return "GLPI nº "+id+" · "+verdict(state)+
   "\nRevue ouverte dans "+pending.get(id)+" · Décision dans "+actor+
   "\nSimulation locale · Production DENY · Aucune action transmise.";
 }
 function saveReview(id,state,actor){
  if(!embedded||!sessionCases)return;
  try{
   const row=sessionCases[id][1].find(([,s,o,a])=>s===state&&o===pending.get(id)&&a===actor);
   if(!row)throw Error();
   sessionStorage.setItem(sessionKey(id),row[0]);
   sessionStatus.set(id,"Revue conservée dans cet onglet.");
  }catch{
   try{sessionStorage.removeItem(sessionKey(id))}catch{}
   sessionStatus.set(id,"Stockage indisponible. Reprise non garantie.");
   say(sessionStatus.get(id));
  }
 }
 if(embedded&&sessionCases){
  for(const id of [2,3,4]){
   try{
    const token=sessionStorage.getItem(sessionKey(id));
    if(token===null)continue;
    const [identity,rows]=sessionCases[id],c=cases[id];
    const row=rows.find(([digest])=>digest===token);
    if(!row||JSON.stringify(identity)!==JSON.stringify([id,c.incident,c.run,c.evidence,c.sha256])){
     sessionStatus.set(id,"Revue incompatible ignorée. Aucune décision restaurée.");
     continue;
    }
    const [,state,origin,actor]=row;
    pending.set(id,origin);
    if(state!=="pending"){
     records.set(id,decisionText(id,state,actor));
     copilotDecisions.set(id,verdict(state));
    }
    sessionStatus.set(id,"Revue restaurée dans cet onglet · Simulation locale uniquement.");
   }catch{sessionStatus.set(id,"Stockage indisponible. Reprise non garantie.")}
  }
 }
 forget.onclick=()=>{
  if(!refresh()||!eligible()||!embedded||!sessionCases||!sessionStatus.has(ticket))return;
  try{sessionStorage.removeItem(sessionKey(ticket))}
  catch{return say("Impossible d’effacer la revue de cet onglet.")}
  pending.delete(ticket);records.delete(ticket);copilotDecisions.delete(ticket);
  sessionStatus.delete(ticket);
  close();launch();
  say("Revue Copilot effacée pour le ticket nº "+ticket+". Journal GLPI inchangé.");
 };
 let inFlight=null,version=0;
 function badge(){
  const allowed=eligible(),done=records.has(ticket),source=pending.get(ticket);
  forget.hidden=!allowed||!sessionStatus.has(ticket);
  el("progress").hidden=!allowed;
  el("status").textContent=done?"Décision enregistrée":source?"En attente · "+source:"À examiner";
  el("progress").dataset.state=done?"done":source?"waiting":"";
  el("handoff").hidden=!embedded||!allowed||!by("link-view-3")?.textContent.startsWith("Mattermost");
  el("handoff").textContent=app==="GLPI"?"Mattermost →":"GLPI →";
  el("propose").hidden=!allowed||done||!!proposal;
  el("propose").textContent=source?"Reprendre":"Revue HITL";
 }
 function complete(state,byApp,reason){
  const result=decisionText(ticket,state,byApp);
  saveReview(ticket,state,byApp);
  note(state==="accepted"?"Simulation validée":"Proposition refusée","Demande ouverte dans "+pending.get(ticket)+" · Décision dans "+byApp+". "+(reason?"Motif saisi, privé et exclu de cet export.":"Décision relue depuis la session, motif non partagé.")+" Aucune action transmise.");
  copilotDecisions.set(ticket,state==="accepted"?"Simulation validée":"Proposition refusée");
  records.set(ticket,result);proposal="";el("reason").value="";el("review").hidden=true;
  say(result,"state");badge();
 }
 function lock(op){
  inFlight=op;
  for(const id of ["yes","no","propose"])el(id).disabled=!!op&&op!=="read";
 }
 async function sync(op,reason=""){
  if(!eligible()||records.has(ticket)||el("panel").hidden)return;
  // A user action supersedes a poll, never another write. The worker still
  // serializes decisions. Late reads cannot clear a draft or unlock a write.
  if(inFlight&&(inFlight!=="read"||op==="read"))return;
  const rev=++version,id=ticket,d=dossiers[id];
  const key=["49044515561",id,d[1],d[2],d[3]].join("/");
  lock(op);
  try{
   const row=await chrome.runtime.sendMessage({ticket:id,key,op});
   if(rev!==version||!refresh())return;
   if(!row)throw Error();
   if(row.state==="idle"){pending.delete(id);badge();return;}
   pending.set(id,row.origin);
   if(row.state==="pending"){
    if(op==="open")review();
    badge();
   }else if(["accepted","refused"].includes(row.state)){
    complete(row.state,row.by,row.written?reason:"");
   }
  }catch{
   if(rev===version){
    el("review").hidden=true;proposal="";el("reason").value="";
    el("propose").hidden=true;el("status").textContent="Session indisponible";
   }
  }finally{if(rev===version)lock(false);}
 }
 el("handoff").onclick=()=>{
  if(!refresh()||!eligible()||!embedded||el("handoff").hidden)return;
  const source=ticket;
  const toMattermost=app==="GLPI";
  by(toMattermost?"link-view-3":"link-view-0").click();
  refresh();
  if(ticket===source&&app===(toMattermost?"Mattermost":"GLPI"))el("launch").click();
 };
 function propose(){
  if(!eligible())return say("Revue indisponible sans ticket GLPI ou canal de démonstration vérifié.");
  if(records.has(ticket))return say(records.get(ticket),"state");
  if(proposal)return el("reason").focus();
  if(!embedded)return sync("open");
  if(!pending.has(ticket)){pending.set(ticket,app);saveReview(ticket,"pending",null)}
  review();badge();
 }
 function review(){
  say(critic());say(evidence());
  note("Revue HITL demandée",dossiers[ticket][5]+" La cause reste incertaine. Une validation explicite est requise.");
  proposal=active;
  el("plan").textContent="Nº "+ticket+" · "+dossiers[ticket][5]+" Aucun changement du ticket.";
  el("review").hidden=false;el("propose").hidden=true;
  el("reason").focus();el("feed").scrollTop=el("feed").scrollHeight;
 }
 function decide(accepted){
  if(!refresh()||!eligible()||proposal!==active||records.has(ticket))return;
  const reason=el("reason").value.trim();
  if(!reason){el("reason").focus();say("Saisissez un motif pour confirmer votre choix.");return;}
  const state=accepted?"accepted":"refused";
  if(!embedded)return sync(state,reason);
  complete(state,app,reason);
 }
 // Read-only decision summary for a scoped Copilot conversation.
 const decisionButton=document.createElement("button");
 decisionButton.id="decision-chat";
 decisionButton.textContent="Décisions";
 decisionButton.hidden=true;
 el("audit-chat").after(decisionButton);
 function decisionScope(){
  return (app==="Grafana"||app==="Mattermost")&&!!cases[ticket];
 }
 function showDecision(){
  if(!refresh()||!decisionScope()||el("panel").hidden)return;
  const c=cases[ticket],r=reviews[ticket],d=dossiers[ticket];
  const matches=(v,verdict)=>v?.candidate_id==="C001"&&v.verdict===verdict&&
   Array.isArray(v.evidence_ids)&&v.evidence_ids.length===1&&v.evidence_ids[0]===c.evidence;
  if(!d||d[1]!==c.run||d[2]!==c.evidence||!r?.review_sha256?.startsWith(d[3])||
     !matches(r.analyst,"SELECT_CANDIDATE")||!matches(r.critic,"AGREE_CANDIDATE")){
   say("Revue indisponible pour ce dossier. Production DENY.");
   return;
  }
  const log=states.get(ticket)?.log||[];
  const choice=log.find(e=>e.i===6)?.title;
  const hitl=choice==="Refus"?"Refus":choice==="Simulation autorisée"?choice:
   log.some(e=>e.i===4&&e.title==="Sans réponse")?"Escalade sans réponse":"Aucune décision enregistrée";
  const run=log.find(e=>e.i===7)?.title;
  const health=log.find(e=>e.i===8)?.title;
  const result=[
   "GLPI nº "+ticket+" · "+c.incident,
   c.run+" · "+c.evidence,
   "Analyst · C001 retenu. "+c.alert,
   "Critic · Accord sur la même preuve. Cause inconnue.",
   "Dossier local · "+hitl,
   "Revue Copilot · "+(copilotDecisions.get(ticket)||(pending.has(ticket)?"En attente":"Non demandée")),
   "Simulation · "+(run||"Non effectuée"),
   "Santé historique · "+(health||"Non consultée"),
   "Revue archivée · "+r.review_id,
   "Journal IA pour les détails. Production DENY."
  ];
  say(result.join("\n"),"state");
 }
 decisionButton.onclick=showDecision;
 function launch(){
  refresh();if(host.hidden)return;
  decisionButton.hidden=!decisionScope();
  el("audit-chat").hidden=!cases[ticket];
  el("flow-open").hidden=true;el("launch").hidden=true;el("launch").setAttribute("aria-expanded","true");
  el("panel").hidden=false;
  el("scope").textContent=app+(ticket?" · GLPI nº "+ticket:embedded?" · "+detail:"")+" · LAB";
  badge();
  if(!embedded&&eligible()&&!records.has(ticket))sync("read");
  say(intro());if(app==="Mattermost"&&ticket)say("Essayez /aiops evidence ou /aiops rca ici. Les réponses restent locales.");
  if(sessionStatus.has(ticket))say(sessionStatus.get(ticket));
  if(eligible()&&records.has(ticket))say(records.get(ticket),"state");
  el("ask").focus();
 };
 el("launch").addEventListener("click",launch);
 el("close").onclick=()=>{close();el("launch").focus();};
 root.addEventListener("keydown",e=>{
  if(audit.open||book.open){e.stopPropagation();return;}
  if(e.key==="Escape"){e.preventDefault();el("close").click();}
  e.stopPropagation();
 });
 for(const [id,fn] of [["summary",intro],["proof",evidence],["critic",critic]]){
  el(id).onclick=()=>{if(refresh()){const answer=fn();note(el(id).textContent,answer);say(answer);}};
 }
 el("propose").onclick=()=>{if(refresh())propose();};
 el("yes").onclick=()=>decide(true);el("no").onclick=()=>decide(false);
 root.querySelector("form").onsubmit=e=>{
  e.preventDefault();if(!refresh())return;
  const value=el("ask").value.trim();if(!value)return;
  el("ask").value="";say(value,"me");
  const q=value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  if(q==="/aiops decision"&&decisionScope()){showDecision();return;}
  if(eligible()){
   const intent=/approuv|valid|refus|execut|relanc|fermer/.test(q)?"Action bloquée":/hitl|propos|revue/.test(q)?"Demande de revue":/preuve|evidence|source|run|ticket/.test(q)?"Preuves":/critic|analyst|cause|rca/.test(q)?"Avis Critic":null;
   if(!intent)note("Consultation","Demande locale sans action. "+cases[ticket].scope);
   else note(intent,{"Action bloquée":"Un message ne constitue pas une autorisation.","Demande de revue":"Consulter la proposition avant décision.","Preuves":evidence(),"Avis Critic":critic()}[intent]);
  }
  if(guidedContext()&&/approuv|valid|refus|execut|relanc|fermer|hitl/.test(q))say("Parcours en lecture seule. Aucune validation ni exécution disponible ici.");
  else if(/approuv|valid|refus|execut|relanc|fermer/.test(q))say("Le texte ne valide aucune action. Utilisez les boutons de revue pour simuler votre décision.");
  else if(/hitl|propos|revue/.test(q))propose();
  else if(/preuve|evidence|source|run|ticket/.test(q))say(evidence());
  else if(/critic|analyst|cause|rca/.test(q))say(critic());
  else if(/paiement|nas_1|twin|perimetre|hypothese|verif|learn|vcenter|sonde|proxy|retabli|redis|cache|commande|latence|incident|status|etat|resume|panne|503|404|grafana|glpi|aide/.test(q))say(intro());
  else say("Je peux résumer l’incident, citer les preuves ou expliquer la revue Critic. Aucun modèle distant n’est appelé.");
 };
 root.addEventListener("click",e=>e.stopPropagation());
 refresh();
 if(embedded&&by("wall").dataset.journal==="yes")openCase();
 if(embedded){
  new MutationObserver(refresh).observe(document.body,{subtree:true,attributes:true,attributeFilter:["open","hidden","alt","data-ticket","data-step"],childList:true});
 }else{
  setInterval(()=>{if(refresh()&&!el("panel").hidden&&eligible())sync("read");},1200);
 }
})();
