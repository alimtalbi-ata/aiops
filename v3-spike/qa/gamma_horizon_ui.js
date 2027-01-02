"use strict";
(()=>{
  const by=id=>document.getElementById(id);
  const text=(id,value)=>{by(id).textContent=value;};
  const add=(parent,tag,value="")=>{
    const e=document.createElement(tag);e.textContent=value;parent.append(e);return e;
  };
  const manifest=JSON.parse(by("context").textContent), study=manifest.study;
  const preset=row=>row&&manifest.rules.find(r=>r.metric===row.metric&&r.resource===row.resource);
  const items=manifest.samples.map(s=>({...s,rule:preset(s.window.signals[0])}));
  const modes=[...document.querySelectorAll("[data-variant]")];
  const short=s=>s.replace(/^NODE-CI-(ENT-)?/,"");
  const normalize=s=>s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
  const phases={baseline:"Référence",incident:"Incident",log:"Journal",event:"Événement"};
  const units={ms:" ms",percent:" %",watts:" W",seconds:" s",binary:"",days:" j",count:"",celsius:" °C",count_per_minute:" / min",messages:" messages",bytes:" octets"};
  const number=(v,u)=>v===undefined?"—":v.toLocaleString("fr-FR",{maximumSignificantDigits:15})+(units[u]??" "+u);
  const stamp=t=>t.toISOString().replace(".000Z","Z");
  const states={
    GUIDE:["Contrôle à confirmer",""],
    WITHIN:["Seuil non franchi","Les mesures restent dans la plage du LAB. Ce résultat ne confirme pas un rétablissement."],
    MISSING_BEFORE:["Référence manquante","Récupérer une mesure antérieure à l’alerte pour ce même actif."],
    MISSING_DURING:["Mesure d’incident manquante","Relever la valeur au moment de l’alerte. Un journal seul ne suffit pas."],
    MISSING_BOTH:["Mesures manquantes","Fournir la référence et la valeur d’incident."],
    CONFLICT:["Observations incompatibles","Vérifier la source et les identifiants. Demander un relevé indépendant avant de choisir un guide."],
    MIXED:["Signaux non comparables","Séparer les ressources, les indicateurs ou les unités avant de reprendre l’analyse."],
    STALE:["Relevé trop ancien","Rassembler des observations datant de moins de cinq minutes à la date du dossier."],
    ORDER:["Chronologie incohérente","Vérifier les horodatages. La référence doit précéder la mesure et le contexte doit la suivre."],
    UNIT:["Unité inattendue","Relever la valeur dans l’unité prévue par le catalogue."],
    BASELINE:["Référence déjà en alerte","Retrouver une référence dans la plage normale. Une nouvelle dégradation ne peut pas être établie ici."],
    OUTSIDE:["Avis spécialisé nécessaire","La ressource ou l’indicateur sort du périmètre connu. Vérifier son rattachement à l’inventaire."],
    INVALID:["Format à vérifier","Corriger le JSON, les champs ou les valeurs. Utiliser l’exemple comme modèle."]
  };
  const verdict={ALIGNED:"Guide et mesures conformes",EXPECTED_ABSTENTION:"Abstention correcte",
    SIGNAL_MISMATCH:"Mesures mal citées",UNSUPPORTED_CAUSE:"Cause affirmée sans preuve",WRONG_CHECK:"Autre guide choisi",
    NOT_RUN:"Réponse indisponible",INVALID:"Réponse non exploitable",UNSUPPORTED_SELECTION:"Proposition malgré une mesure absente",
    EXCESS_ABSTENTION:"Abstention sur dossier complet"};
  let selected,mode,active,decision;
  function showList(){
    const filter=normalize(by("search").value.trim()),group=by("group").value;
    const matches=items.filter(s=>(!group||group===s.group)&&normalize([s.rule.title,s.rule.indicator,s.rule.resource,s.rule.metric].join(" ")).includes(filter));
    by("list").replaceChildren();
    text("count",matches.length+" sur 59");
    for(const entry of matches){
      const b=add(by("list"),"button");
      add(b,"small",short(entry.rule.resource)+"  ·  "+entry.group);
      b.append(document.createTextNode(entry.rule.title));
      b.setAttribute("aria-pressed",String(entry===selected&&mode!=="local"));
      b.onclick=()=>load(entry,true);
    }
    if(!matches.length)add(by("list"),"p","Aucun dossier. Essayez un actif ou une autre mesure.");
  }
  function load(item,focus=false){
    selected=item;by("editor").open=false;by("study").open=false;by("twin").open=false;
    change("original");
    if(focus){by("title").focus({preventScroll:true});by("signal").scrollIntoView({block:"start"});}
  }
  function shortcut(metric){
    by("search").value="";by("group").value="";
    load(items.find(i=>i.rule.metric===metric),true);
  }
  function change(name){
    const sample=structuredClone(selected.window), rows=sample.signals;
    const a=rows.find(x=>x.phase==="baseline"),b=rows.find(x=>x.phase==="incident");
    if(name==="missing")sample.signals=rows.filter(x=>x!==b);
    if(name==="duplicate")rows.push({...b});
    if(name==="conflict")rows.push({...b,phase:"log",id:"contre-lecture",
       message:"Contre-mesure indépendante dans l’exercice",value:a.value});
    if(name==="normal"){b.value=a.value;sample.signals=[a,b];}
    if(name==="stale")sample.as_of=stamp(new Date(Date.parse(sample.as_of)+360000));
    by("raw").value=JSON.stringify(sample,null,2);mode=name;
    by("editor").open=false;
    by("quick").open=false;
    by("start").value=String(a.value).replace(".",",");
    by("observed").value=String(b.value).replace(".",",");
    text("quickError","");
    text("unit",selected.rule.indicator+" · "+(units[a.unit]?.trim()||a.unit)+". Les valeurs décimales acceptent la virgule ou le point.");
    render();
  }
  function line(parent,n,v,u,max,prefix){
    const div=add(parent,"div");div.className="metric";
    add(div,"small",n);add(div,"b",prefix+number(v,u));
    const meter=add(div,"div");meter.className="meter";meter.setAttribute("aria-hidden","true");
    add(meter,"div").style.width=(100*(v??0)/max)+"%";
  }
  function displayStudy(archived){
    const history=by("history");history.replaceChildren();
    by("study").hidden=!study||!archived||selected.group!=="E10";
    if(by("study").hidden){by("study").open=false;return;}
    const r=study.results[selected.key];
    add(history,"p","Avis enregistrés sur les données initiales. Le guide de référence "+
      (selected.rank?"figure au rang "+selected.rank+" sur cinq.":"ne figure pas dans les cinq propositions.")+
      " Les modèles n’ont vu ni ce rang ni l’identité du scénario.");
    const reasons={MATCH:"Concordance à vérifier par un opérateur",CAUSE:"Cause non établie",
      ORDER:"Choix sensible à l’ordre",CITATIONS:"Mesures mal citées",SCOPE:"Guide différent du contrôle local",
      INVALID:"Réponse inexploitable",ABSTAIN:"Abstention",MISSING:"Mesure manquante"};
    const missingGuide=!selected.ranked.includes(decision.guide);
    if(missingGuide)add(history,"p","Le contrôle local ne figurait pas parmi les cinq choix. Il reste visible au-dessus de la chronologie.");
    const group=add(history,"div");group.className="modelgrid";
    for(const [role,label] of [["ANALYST","Analyst · 0,5 B"],["CRITIC","Critic · 7 B"]]){
      const a=add(group,"article"),views=r.roles[role];
      add(a,"strong",label);
      const code=r.screening[role];
      const retained=code==="MATCH"&&decision.state==="GUIDE"&&views.full.guide===decision.guide;
      const note=add(a,"p",(retained?"Avis à relire · ":"Avis écarté · ")+(reasons[code]||reasons.INVALID));
      note.dataset.review=retained?"keep":"hold";
      note.style.fontWeight="700";
      for(const [m,title] of [["full","Dossier complet"],["rotation","Ordre modifié"],["partial","Sans la mesure "+(r.missing==="incident"?"d’incident":"de référence")]]){
        add(a,"p",title+" · "+verdict[views[m].verdict]);
        const details=add(a,"details");add(details,"summary","Choix et références");
        add(details,"p",views[m].guide||"Aucun guide exploitable.");
        add(details,"small",views[m].citations.map(k=>phases[k]||"Référence inconnue").join(" · ")||"Aucune référence citée.");
      }
    }
    const choices=add(history,"details");add(choices,"summary","Classement initial de la recherche");
    const list=add(choices,"ol");
    for(const guide of selected.ranked)add(list,"li",guide);
    add(history,"p","Référence du catalogue · "+selected.reference);
    if(selected.reference!==selected.rule.guide)add(history,"p","Le guide opérationnel de ce service partagé reste neutre sur l’application concernée.");
  }
  function render(){
    const raw=by("raw").value;
    active=null;
    decision=GammaSignalReview.review(raw,manifest.rules);
    const status=decision.state, archived=mode==="original";
    if(status!=="INVALID")active=GammaSignalReview.parse(raw);
    const rows=active?.signals||[], scope=!["INVALID","MIXED","UNIT","OUTSIDE"].includes(status)&&preset(rows[0]);
    const a=rows.find(s=>s.phase==="baseline"), b=rows.find(s=>s.phase==="incident");
    const t=by("timeline");t.replaceChildren();by("values").replaceChildren();
    text("origin",mode==="local"?"Apport local · Non authentifié":archived?"Exemple LAB · "+selected.group:"Variante locale · Sans IA");
    text("resource",scope?short(scope.resource):"Analyse locale");
    text("title",scope?(archived?scope.title:scope.indicator):"Signaux à contrôler");
    text("metric",scope?scope.indicator+"   ·   "+scope.metric+"   ·   "+active.as_of.slice(0,10)+" UTC":"Aucune correspondance fiable.");
    if(scope){
      const max=Math.max(a?.value||0,b?.value||0,scope.threshold,1e-12);
      line(by("values"),"Référence",a?.value,scope.unit,max,"");
      line(by("values"),"Incident",b?.value,scope.unit,max,"");
      line(by("values"),"Seuil LAB",scope.threshold,scope.unit,max,scope.low?"≤ ":"≥ ");
    }
    const [label,explain]=states[status];
    by("decision").dataset.tone=status==="GUIDE"?"ok":status==="WITHIN"?"info":"hold";
    text("state",label);
    text("why",status==="GUIDE"?"La mesure passe de "+number(a.value,a.unit)+" à "+number(b.value,b.unit)+
      ". Le seuil d’alerte est atteint sur cet actif.":explain);
    text("next",decision.guide||"Aucun contrôle proposé.");
    text("error",status==="INVALID"?explain:"");
    if(status==="INVALID")by("editor").open=true;
    text("dedup",decision.unique==null?rows.length+" signaux":decision.received+" reçus · "+decision.unique+" distincts");
    by("citations").replaceChildren();
    const seen=new Set();
    for(const r of rows.slice().sort((x,y)=>x.at.localeCompare(y.at))){
      const duplicate=seen.has(r.id);seen.add(r.id);
      if(duplicate&&status!=="CONFLICT")continue;
      const d=add(t,"details"),s=add(d,"summary");
      add(s,"time",r.at.slice(11,19));add(s,"b",phases[r.phase]);
      const summary=mode!=="local"&&selected.source_hashes[r.id]&&selected.summaries?.[r.phase];
      add(s,"span",[summary||r.message,r.value===undefined?null:number(r.value,r.unit)].filter(Boolean).join(" · "));
      if(summary)add(d,"p","Texte source · "+r.message);
      add(d,"p",r.resource+" · "+r.metric+" · "+r.at+" · "+r.id);
      if(archived)add(d,"p","Empreinte du signal d’origine · "+selected.source_hashes[r.id]);
      if(decision.citations.includes(r.id)){
        const button=add(by("citations"),"button",phases[r.phase]+" ↘");
        button.onclick=()=>{d.open=true;s.focus({preventScroll:true});d.scrollIntoView({block:"center"});};
      }
    }
    if(!rows.length)add(t,"p","Aucun relevé exploitable.");
    text("proof",archived?"Incident corrélé du LAB · SHA-256 "+selected.incident_sha256:
      "Données locales. Empreintes et avis du dossier d’origine retirés. Aucune nouvelle inférence.");
    by("paths").replaceChildren();by("twin").hidden=!scope;
    if(scope){
      if(!scope.paths.length)add(by("paths"),"p","Aucun chemin technique établi depuis une application. L’impact applicatif reste à vérifier.");
      for(const link of scope.nearby){
        if(link.kind==="access"){
          const line=add(by("paths"),"p","Accès individuel · ");
          add(line,"code",short(link.user));
          line.append(document.createTextNode(" utilise ce poste et accède à "));
          add(line,"code",short(link.application));
          line.append(document.createTextNode(" via le groupe "));
          add(line,"code",short(link.group));
          add(by("paths"),"p","Vérifier le poste et la connexion de cette personne avant de généraliser l’incident.");
        }else{
          const div=add(by("paths"),"div");
          add(div,"span",short(link.source));div.append(document.createTextNode(" → "));add(div,"span",short(link.target));
          const peer=link.source===scope.resource?link.target:link.source;
          const other=items.find(r=>r.rule.resource===peer);
          if(other&&mode!=="local"){
            const next=add(by("paths"),"button","Voir séparément l’exemple "+short(peer)+" ↗");
            next.onclick=()=>{by("group").value="";by("search").value="";load(other,true);by("twin").open=true;};
          }
        }
      }
      if(scope.nearby.some(link=>link.kind==="requires"))
        add(by("paths"),"p","Ces liens viennent de l’inventaire. Les autres exemples sont des dossiers indépendants.");
      for(const path of scope.paths){
        const div=add(by("paths"),"div");add(div,"span",path.application);
        for(const node of path.nodes.slice(1)){div.append(document.createTextNode(" → "));add(div,"span",short(node));}
      }
    }
    displayStudy(archived);
    by("controls").hidden=mode==="local";
    by("localBox").hidden=mode!=="local";
    by("sample").disabled=!active;
    by("export").disabled=!active;
    for(const button of modes)button.setAttribute("aria-pressed",String(mode===button.dataset.variant));
    showList();
  }
  function download(name,data){
    const a=document.createElement("a");
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    a.download=name;a.href=url;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  by("open").onclick=()=>{by("editor").open=true;by("raw").focus();};
  by("restore").onclick=by("localBack").onclick=()=>load(selected,true);
  by("editAgain").onclick=()=>by("open").click();
  by("calculate").onclick=()=>{
    const pair=["start","observed"].map(id=>by(id).value.trim().replace(",","."));
    if(pair.some(s=>!/^\d+(?:\.\d+)?$/.test(s)||!Number.isFinite(Number(s)))){
      text("quickError","Entrez deux nombres positifs ou nuls, sans unité.");return;
    }
    const input=structuredClone(selected.window);
    input.signals=input.signals.filter(r=>["baseline","incident"].includes(r.phase));
    input.signals.forEach((s,i)=>{s.value=Number(pair[i]);s.id="local-"+s.phase;});
    const raw=JSON.stringify(input,null,2);
    if(GammaSignalReview.review(raw,manifest.rules).state==="INVALID"){
      text("quickError","Vérifiez les unités et la plage de valeurs autorisée pour cette mesure.");return;
    }
    by("raw").value=raw;by("apply").click();
  };
  for(const id of ["start","observed"]){
    by(id).oninput=()=>text("quickError","Modifications en attente. Cliquez sur Recalculer.");
    by(id).onkeydown=e=>{if(e.key==="Enter")by("calculate").click();};
  }
  by("apply").onclick=()=>{mode="local";render();if(active){by("editor").open=false;by("signal").scrollIntoView();}};
  by("raw").oninput=()=>{
    by("export").disabled=true;by("sample").disabled=true;
    text("error","Modifications en attente. Cliquez sur Analyser pour remplacer la revue affichée.");
  };
  by("sample").onclick=()=>download("signaux.json",active);
  by("export").onclick=()=>download("revue-gamma.json",{
    revision:manifest.revision,source:mode==="original"?"catalogue_lab":"local",authenticated:false,
    incident_sha256:mode==="original"?selected.incident_sha256:null,window:active,review:decision
  });
  for(const button of modes)button.onclick=()=>change(button.dataset.variant);
  by("search").oninput=showList;by("group").onchange=showList;
  by("sql").onclick=()=>shortcut("lock_wait_ms");
  by("power").onclick=()=>shortcut("outlet_power_watts");
  by("san").onclick=()=>shortcut("io_latency_ms");
  const b=manifest.benchmark;
  add(by("rates"),"p","Sur les 16 cas E10, la recherche place le guide attendu en tête "+b.first+" fois et parmi les cinq propositions "+b.in_five+
    " fois. Le tri de P0.57 couvre "+b.previous+" cas. Les règles du présent catalogue associent un guide à chaque couple actif et mesure.");
  if(study){
    const pairs=Object.values(study.results);
    const kept=pairs.filter(r=>r.screening.CRITIC==="MATCH");
    const correct=kept.filter(r=>r.roles.CRITIC.full.verdict==="ALIGNED"&&r.roles.CRITIC.rotation.verdict==="ALIGNED");
    add(by("rates"),"p","Critic · "+kept.length+" avis sur 16 passent le filtre pour relecture, dont "+correct.length+
      " conformes dans les deux ordres. Le filtre exige les deux mesures exactes, une cause inconnue et le même guide que le tri local. Les autres avis restent consultables. Aucun avis ne déclenche une intervention.");
    add(by("rates"),"p","Filtre évalué après examen de ces cas connus. Il réduit la couverture et reste à tester sur de nouveaux incidents.");
    const paused=items.filter(s=>s.group==="E10").filter(s=>{
      const phase=study.results[s.key].missing;
      const sample={...s.window,signals:s.window.signals.filter(r=>r.phase!==phase)};
      const outcome=GammaSignalReview.review(JSON.stringify(sample),manifest.rules);
      return outcome.state===(phase==="baseline"?"MISSING_BEFORE":"MISSING_DURING")&&outcome.guide===null;
    }).length;
    add(by("rates"),"p","Tri local · Le retrait de la même mesure que dans l’essai IA suspend le conseil sur "+paused+
      " dossiers sur 16. Le moteur utilise aussi l’actif et les seuils du catalogue, dont les modèles ne disposent pas.");
    for(const [role,label] of [["ANALYST","Analyst"],["CRITIC","Critic"]]){
      const s=study.scores[role];
      add(by("rates"),"p",label+" · "+(s.full.ALIGNED||0)+"/16 avis conformes, "+s.stable+
        "/16 dans les deux ordres, "+(s.partial.EXPECTED_ABSTENTION||0)+"/16 abstentions si une mesure manque. "+
        "Les trois épreuves sont réussies ensemble dans "+s.all_three+" cas sur 16.");
    }
    add(by("rates"),"p","Les deux modèles Qwen 2.5 utilisent le format à champ unique de P0.57. Un avis conforme retient le guide attendu, cite les deux mesures et garde la cause inconnue. Les rejets restent comptés.");
  }else add(by("rates"),"p","Version autonome sans réponses de modèles.");
  text("rev","Révision du poste · "+manifest.revision+(study?" · Collecte IA · "+study.revision:""));
  load(items.find(s=>s.rule.metric==="lock_wait_ms"));
})();
