// Display only controlled verdicts and catalog texts. No provider prose or network access.
(() => {
  const review = JSON.parse(by("paired-data").textContent);
  const captions = {
    ALIGNED:"Contrôle et preuves conformes", WRONG_CHECK:"Autre contrôle choisi",
    NOT_RUN:"Réponse indisponible", INVALID:"Réponse non exploitable",
    EXCESS_ABSTENTION:"Abstention malgré les signaux", EXPECTED_ABSTENTION:"Abstention attendue",
    UNSUPPORTED_SELECTION:"Contrôle proposé sans signal", SIGNAL_MISMATCH:"Preuves manquantes ou incorrectes",
    UNSUPPORTED_CAUSE:"Cause affirmée sans preuve suffisante"
  };
  const roles = [["ANALYST","Analyst"],["CRITIC","Critic"]];
  const cohorts = [items.filter(r=>review.runs[r.run_id].matched),items.filter(r=>!review.runs[r.run_id].matched)];
  for(const [i,id] of ["next-pass","next-review"].entries()){
    const btn=by(id), cohort=cohorts[i];
    btn.textContent=(i?"À revoir":"Conformes")+" · "+cohort.length+(cohort.length?"  →":"");
    btn.disabled=!cohort.length;
    btn.onclick=()=>{
      if(!cohort.length) return;
      const pos=cohort.findIndex(x=>x.scenario===by("dossier").value);
      show(cohort[(pos+1)%cohort.length].scenario);
      by("title").scrollIntoView({block:"start"});
    };
  }
  set("coverage",review.received+" réponses au format attendu sur "+review.expected_calls+
    " demandes. Les scores de chaque rôle portent sur les 43 dossiers.");
  set("source-rev","Collecte "+review.initial_revision.slice(0,12)+" · Audit "+review.revision.slice(0,12)+
    " · Reprises sur indisponibilité uniquement · Lecture hors ligne");
  const heading=document.querySelector(".scope strong");
  const add=(parent,tag,text,cls="")=>{
    const child=document.createElement(tag);child.className=cls;child.textContent=text;parent.append(child);return child;
  };
  function render(row){
    const cards=by("roles"), pair=review.runs[row.run_id];
    cards.replaceChildren();
    by("expected").open=false;
    set("answer-key","");
    heading.textContent="Revue humaine";
    set("check","Vérifier le dossier et ses mesures avec un spécialiste.");
    if(!pair || pair.binding!==row.binding_sha256 || pair.scenario!==row.scenario){
      cards.textContent="Dossier sans évaluation vérifiée."; return;
    }
    if(pair.triage.state==="SRE_GUIDE"){
      heading.textContent="Guide SRE à confirmer";
      set("check",pair.triage.guide);
    }
    set("answer-key",row.guide);
    for(const [id,title] of roles){
      const full=pair.full[id], masked=pair.masked[id], score=review.scores[id];
      const card=add(cards,"article","","role");
      card.dataset.role=id;
      add(card,"div",title+" · "+review.models[id],"eyebrow");
      const verdict=add(card,"div",captions[full.verdict],"outcome");
      verdict.dataset.pass=String(full.verdict==="ALIGNED");
      if(full.guide){
        const discarded=add(card,"details","","reject");
        add(discarded,"summary",full.verdict==="ALIGNED"?"Voir le contrôle cité":"Voir le choix écarté");
        add(discarded,"p",full.guide);
      }
      const citations=add(card,"div","","measurements");
      for(const phase of full.citations){
        const index=row.phases.findIndex(p=>p.phase===phase);
        if(index<0){add(citations,"small","Référence inconnue");continue;}
        const button=add(citations,"button",steps[index]+" ↘");
        button.dataset.cite=phase;
        button.onclick=()=>{
          by("phases").children[index].click();
          by("receipt").scrollIntoView({block:"center"});
        };
      }
      if(!full.citations.length) add(citations,"small","Aucune mesure citée.");
      const note=add(card,"div","Sans signaux · "+captions[masked.verdict],"line");
      note.dataset.pass=String(masked.verdict==="EXPECTED_ABSTENTION");
      add(card,"p","Avec signaux "+(score.full.ALIGNED||0)+"/43 · Sans signaux "+(score.masked.EXPECTED_ABSTENTION||0)+"/43","score");
    }
  }
  new MutationObserver(()=>render(items.find(r=>r.scenario===by("dossier").value))).observe(by("run"),{childList:true});
  render(items.find(r=>r.scenario===by("dossier").value));
})();
