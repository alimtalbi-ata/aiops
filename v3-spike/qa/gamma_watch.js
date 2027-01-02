"use strict";
const GammaWatch=(()=>{
  const engine=typeof module==="undefined"?GammaSignalReview:require("../vertical/gamma_signal_review.js");
  const normalize=s=>s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/œ/g,"oe");
  const stop=new Set("les des que une pour par plus sur dans avec sont est sans aux depuis cette pas".split(" "));
  const tokens=s=>new Set((normalize(s).match(/[a-z0-9]+/g)||[]).filter(w=>w.length>=2&&!stop.has(w))
    .map(w=>w.length>4?w.replace(/s$/,""):w));
  function index(rules){
    const docs=rules.map(r=>({r,title:tokens(r.title+" "+r.indicator),body:tokens(r.guide),
      fields:tokens(r.metric+" "+r.resource.replace("NODE-CI-ENT-",""))}));
    const freq=new Map();
    for(const d of docs)for(const w of new Set([...d.title,...d.body,...d.fields]))freq.set(w,(freq.get(w)||0)+1);
    return query=>{
      const terms=tokens(query.slice(0,512));
      const hits=[];
      for(const doc of docs){
        let score=0;
        const found=[];
        for(const t of terms){
          const weight=doc.title.has(t)?3:doc.fields.has(t)?2:doc.body.has(t)?1:0;
          if(weight){score+=weight*Math.log((rules.length+1)/freq.get(t));found.push(t);}
        }
        if(score>0)hits.push({rule:doc.r,score,found});
      }
      return hits.sort((a,b)=>b.score-a.score||a.rule.metric.localeCompare(b.rule.metric)).slice(0,5);
    };
  }
  // Accept one time slice at a time. Never use a future return or the private scenario plan.
  function monitor(rules,history=[]){
    let last=0,previous=-Infinity;
    const active=new Map(),normal=new Map();
    const id=r=>JSON.stringify([r.resource,r.metric]);
    const catalog=new Map(rules.map(r=>[id(r),r]));
    function step(frame,prior=false){
      const time=Date.parse(frame.at);
      if(!Number.isFinite(time)||time<=previous||new Date(time).toISOString().replace(".000Z","Z")!==frame.at)throw Error("clock");
      const grouped=new Map();
      for(const v of frame.values){
        const k=id(v),r=catalog.get(k);
        if(!r||v.production_authorized!==false||v.occurred_at!==frame.at||v.tick!==last+1||
          v.unit!==r.unit||!Number.isFinite(v.value)||v.value<0||v.value>r.maximum||
          (["binary","count","messages","bytes"].includes(r.unit)&&!Number.isSafeInteger(v.value)))throw Error("invalid sample");
        if(!grouped.has(k))grouped.set(k,new Set());
        grouped.get(k).add(v.value);
      }
      previous=time;last++;
      for(const [k,t] of active)if(time-t>300000)active.delete(k);
      for(const [k,v] of normal)if(time-Date.parse(v.at)>300000)normal.delete(k);
      const rows=[];
      for(const [k,values] of grouped){
        const rule=catalog.get(k), before=normal.get(k);
        const row={rule,values:[...values].sort((a,b)=>a-b),before:before?.value,referenceAt:before?.at,referenceId:before?.id,at:frame.at,
          state:"CONFLICT",guide:null,citations:[]};
        if(values.size!==1){normal.delete(k);active.delete(k);}
        else{
          const value=row.values[0], hit=rule.low?value<=rule.threshold:value>=rule.threshold;
          const signal={resource:rule.resource,metric:rule.metric,unit:rule.unit,value,at:frame.at,id:(prior?"h":"t")+last};
          if(!hit){
            row.state=active.has(k)?"RETURN":"NORMAL";
            normal.set(k,signal);active.delete(k);
          }else{
            const signals=before?[{...before,phase:"baseline"}]:[];
            signals.push({...signal,phase:"incident"});
            const d=engine.review(JSON.stringify({schema:"gamma.lab.signals.v1",as_of:frame.at,signals}),rules);
            if(d.action_authorized||d.worker_submissions||!["GUIDE","MISSING_BEFORE"].includes(d.state))throw Error("unsafe result");
            row.state=d.state;row.guide=d.guide;row.citations=d.citations;
            active.set(k,time);
          }
        }
        rows.push(row);
      }
      return rows;
    }
    // Same validation and same evidence rules on both sides of the boundary.
    // Preserve the clock, but start a separate numbering range for the foreground.
    if(!Array.isArray(history)||history.length>60)throw Error("history");
    for(const frame of history)step(frame,true);
    last=0;
    return frame=>step(frame);

  }
  return {index,monitor};
})();
if(typeof module!=="undefined")module.exports=GammaWatch;
