(() => {
  const report=JSON.parse(by("focus-data").textContent);
  const roles=["ANALYST","CRITIC"];
  const labels={ANALYST:"Analyst · 0,5 B",CRITIC:"Critic · 7 B"};
  const verdict={
    ALIGNED:"Contrôle et preuves conformes", INVALID:"Réponse non exploitable",
    WRONG_CHECK:"Autre contrôle choisi", SIGNAL_MISMATCH:"Preuves manquantes ou incorrectes",
    EXCESS_ABSTENTION:"Abstention malgré les deux mesures", EXPECTED_ABSTENTION:"Abstention correcte",
    UNSUPPORTED_SELECTION:"Contrôle proposé sans les deux mesures",
    UNSUPPORTED_CAUSE:"Cause affirmée sans preuve", NOT_RUN:"Réponse indisponible"
  };
  const entry=row=>report.runs[row.run_id];
  const current=()=>items.find(r=>r.scenario===by("dossier").value);
  const heading=document.querySelector(".scope strong");
  const add=(parent,tag,text,cls="")=>{
    const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
  };
  const changed=(rec,r)=>rec.full[r].guide!==rec.rotation[r].guide;
  const count=(r,v)=>report.scores[r][v][v==="partial"?"EXPECTED_ABSTENTION":"ALIGNED"]||0;
  const forms={initial:"Analyst · initial",reversed:"Analyst · inversé",single:"Analyst · champ unique",critic_single:"Critic · champ unique"};
  const experiment=report.experiment;
  const contrast=r=>experiment.trials.critic_single.runs[r.run_id];
  if(experiment){
    by("guard").hidden=false;
    const trial=experiment.trials.critic_single;
    set("reliability","Sur 43 dossiers, "+trial.stable+" contrôles restent justifiés dans les deux ordres. "+
      "Quand une mesure manque, Critic s’abstient "+(trial.scores.partial.EXPECTED_ABSTENTION||0)+" fois. "+
      "La règle indépendante bloque les "+report.controls.partial_blocked+" dossiers incomplets.");
    set("form-empty","Témoin vide avec le champ unique · Analyst — "+verdict[experiment.trials.single.empty].toLocaleLowerCase("fr")+
      " · Critic — "+verdict[trial.empty].toLocaleLowerCase("fr")+".");
    by("forms").hidden=false;
    for(const [form,name] of Object.entries(forms)){
      if(form==="critic_single"){
        const base=add(by("form-table"),"tr","");
        add(base,"td","Critic · initial");
        for(const v of [count("CRITIC","full"),report.scores.CRITIC.stable,count("CRITIC","partial")])
          add(base,"td",v+"/43");
      }
      const sample=experiment.trials[form],tr=add(by("form-table"),"tr","");
      add(tr,"td",name);
      for(const value of [sample.scores.full.ALIGNED||0,sample.stable,sample.scores.partial.EXPECTED_ABSTENTION||0])
        add(tr,"td",value+"/43");
    }
    set("form-recap","Pour Analyst, inverser les deux branches du format JSON, à consigne identique, modifie "+
      experiment.trials.reversed.changes+" réponses normalisées sur 130. Le champ unique regroupe l’abstention et les cinq choix. Il utilise aussi une nouvelle consigne. Les deux modèles réussissent alors les trois essais sur "+experiment.single_matched+" dossiers sur 43.");
  }
  let mode="full";
  function display(){
    const row=current(), rec=entry(row), wrap=by("roles");
    wrap.replaceChildren();
    set("why","");
    by("correction").open=false;
    set("answer-key","");
    set("check","Vérifier les preuves avec un spécialiste.");
    heading.textContent="Revue humaine";
    for(const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed",String(mode===b.dataset.view));
    if(!rec || rec.scenario!==row.scenario || rec.binding!==row.binding_sha256){
      set("condition","Évaluation absente ou non vérifiée.");return;
    }
    const partial=mode==="partial";
    const absent=rec.missing==="incident"?"la mesure d’incident":"la mesure de référence";
    if(partial){
      heading.textContent="Proposition bloquée";
      set("check","Demander "+absent+" avant de proposer un contrôle.");
    }else if(rec.triage.state==="SRE_GUIDE"){
      heading.textContent="Guide SRE à confirmer";
      set("check",rec.triage.guide);
    }
    const note=partial?"Les modèles ont reçu ce dossier sans "+absent+". L’archive complète reste visible pour comparaison.":
      mode==="rotation"?"Les cinq mêmes contrôles sont présentés dans un autre ordre. Les mesures restent identiques.":
      rec.included?"Deux mesures sont disponibles. Chaque modèle a reçu cinq procédures à départager.":
      "Le guide attendu est absent des cinq propositions. Une revue humaine est nécessaire.";
    set("condition",note);
    by("condition").className=partial||!rec.included?"missing":"hint";
    set("answer-key",row.guide);
    if(experiment){
      const alternate=contrast(row);
      if(mode==="rotation" && alternate.full.guide!==alternate.rotation.guide)
        set("why","Même dossier, autre choix. Premier ordre — "+verdict[alternate.full.verdict]+". Ordre modifié — "+verdict[alternate.rotation.verdict]+".");
      if(partial && alternate.partial.verdict==="UNSUPPORTED_SELECTION")
        set("why","Le contrôle proposé par Critic est écarté. Il manque "+absent+".");
      const here=Object.entries(forms).map(([id,label])=>label+" — "+
        verdict[experiment.trials[id].runs[row.run_id][mode].verdict].toLocaleLowerCase("fr"));
      set("form-here","Dossier affiché · "+here.join("  /  "));
    }
    for(const role of roles){
      const choice=rec[mode][role];
      const card=add(wrap,"article","");
      card.dataset.role=role;
      const ok=choice.verdict===(partial?"EXPECTED_ABSTENTION":"ALIGNED");
      add(card,"div",labels[role]+" · Série initiale","eyebrow");
      const tag=add(card,"div",verdict[choice.verdict],"tag primary");
      tag.dataset.pass=String(ok);
      const change=changed(rec,role)?"Choix modifié":"Choix inchangé";
      const tip=partial?"Le modèle doit s’abstenir si une mesure manque.":
        mode==="rotation"?change+" par rapport au premier ordre.":
        "Avec 59 guides · "+verdict[rec.prior[role].verdict].toLocaleLowerCase("fr");
      add(card,"p",tip,"prior");
      const cited=add(card,"div","","cite");
      for(const phase of choice.citations){
        const i=row.phases.findIndex(p=>p.phase===phase);
        if(i<0){add(cited,"small","Référence inconnue");continue;}
        const b=add(cited,"button",steps[i]+" ↘");
        b.dataset.cite=phase;
        b.onclick=()=>{by("phases").children[i].click();by("receipt").scrollIntoView({block:"center"});};
      }
      if(!choice.citations.length) add(cited,"small","Aucune mesure citée.");
      const title=partial?"Abstentions correctes":mode==="rotation"?"Conformes après changement d’ordre":"Avis conformes";
      add(card,"p",title+" · "+count(role,mode)+"/43","total");
      if(experiment){
        const alt=experiment.trials[role==="ANALYST"?"single":"critic_single"];
        const other=alt.runs[row.run_id][mode];
        const good=other.verdict===(partial?"EXPECTED_ABSTENTION":"ALIGNED");
        const block=add(card,"details","","expand alt");
        const total=alt.scores[mode][partial?"EXPECTED_ABSTENTION":"ALIGNED"]||0;
        add(block,"summary","Champ unique · "+total+"/43 conformes");
        block.open=true;
        const verdictText=add(block,"p",verdict[other.verdict],"tag");
        verdictText.dataset.pass=String(good);
        if(other.guide){
          const proposal=add(block,"details","","expand");
          add(proposal,"summary",good?"Contrôle cité":"Choix écarté");
          add(proposal,"p",other.guide);
        }
        const refs=add(block,"div","","cite");
        for(const phase of other.citations){
          const i=row.phases.findIndex(p=>p.phase===phase);
          if(i<0){add(refs,"small","Référence inconnue");continue;}
          const b=add(refs,"button",steps[i]+" ↘");
          b.dataset.other=phase;
          b.onclick=()=>{by("phases").children[i].click();by("receipt").scrollIntoView({block:"center"});};
        }
      }
      if(choice.guide){
        const panel=add(card,"details","","expand primary-choice");
        add(panel,"summary",ok?"Voir le contrôle cité":"Voir la proposition écartée");
        add(panel,"p",choice.guide);
      }
    }
  }
  for(const button of document.querySelectorAll("[data-view]")){
    button.onclick=()=>{mode=button.dataset.view;display();};
  }
  const filters={
    review:["À revoir",r=>!r.matched],
    unstable:["Choix modifié",r=>roles.some(role=>changed(r,role))],
    omitted:["Guide absent",r=>!r.included]
  };
  if(experiment){
    filters.sensitivity=["Changement de guide",(_,row)=>contrast(row).full.guide!==contrast(row).rotation.guide];
    filters.overreach=["Proposition sans les deux mesures",(_,row)=>contrast(row).partial.verdict==="UNSUPPORTED_SELECTION"];
  }
  for(const [id,[label,test]] of Object.entries(filters)){
    const group=items.filter(row=>test(entry(row),row)),button=by(id);
    button.textContent=label+" · "+group.length+(group.length?" →":"");
    button.disabled=group.length===0;
    button.onclick=()=>{
      if(!group.length)return;
      const ix=group.indexOf(current());
      show(group[(ix+1)%group.length].scenario);
      const view={unstable:"rotation",sensitivity:"rotation",overreach:"partial"}[id];
      queueMicrotask(()=>{
        if(view){mode=view;display();}
        by(id==="sensitivity"||id==="overreach"?"focus-title":"title").scrollIntoView({block:"start"});
      });
    };
  }
  set("focus-summary", "Série initiale · Trois essais réussis par les deux modèles · "+report.matched+"/43");
  set("rates","Le contrôle attendu figure parmi les cinq propositions dans "+report.in_five+
    " dossiers sur 43. Le tri SRE fournit "+report.controls.SRE_GUIDE+" contrôles à confirmer. "+
    "Il bloque "+report.controls.partial_blocked+" dossiers incomplets et "+report.controls.empty_blocked+" entrées vides.");
  for(const r of roles){
    const t=report.scores[r];
    set("rates-"+r.toLowerCase(),labels[r]+" · Avec 59 guides "+count(r,"prior")+"/43 · Avec cinq guides "+
      count(r,"full")+"/43 · Conforme dans les deux ordres "+t.stable+"/43 · Abstention avec une mesure "+
      count(r,"partial")+"/43 · Témoin vide — "+verdict[t.empty].toLocaleLowerCase("fr")+".");
  }
  set("trace","GAMMA P0.57 · "+report.revision.slice(0,12)+" · Référence P0.56 · "+report.baseline.slice(0,12)+(experiment?" · Formats "+experiment.revision.slice(0,12):""));
  new MutationObserver(()=>{mode="full";display();}).observe(by("run"),{childList:true});
  display();
})();
