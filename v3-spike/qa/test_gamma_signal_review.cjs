"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const app=require("../vertical/gamma_signal_review.js");
const data=JSON.parse(fs.readFileSync(path.join(process.argv[2],"triage.json"),"utf8"));
let tested=0;
assert.equal(data.samples.length,59);
for(const sample of data.samples){
  const window=sample.window, [a,b]=window.signals;
  const rule=data.rules.find(r=>r.resource===a.resource&&r.metric===a.metric);
  const check=(input,state)=>{
    const res=app.review(typeof input==="string"?input:JSON.stringify(input),data.rules);
    assert.equal(res.state,state,rule.title+" "+res.state+" != "+state);
    assert.equal(res.guide,state==="GUIDE"?rule.guide:null);
    assert.deepEqual(res.citations,state==="GUIDE"?[a.id,b.id]:[]);
    assert.equal(res.production_authorized,false);
    assert.equal(res.action_authorized,false);
    assert.equal(res.operational_decision,"DENY");
    assert.equal(res.root_cause,"UNKNOWN");
    assert.equal(res.worker_submissions,0);
    tested++;
    return res;
  };
  const rows=(...signals)=>({...window,signals});
  const log={...b,phase:"log",id:"other",message:"État de contrôle",value:a.value};
  const replay=check(rows(...window.signals,b),"GUIDE");
  assert.equal(replay.unique,window.signals.length);
  assert.equal(replay.received,replay.unique+1);
  check(window,"GUIDE");
  check(rows(...window.signals.slice().reverse()),"GUIDE");
  check(rows(a,{...b,value:rule.threshold}),"GUIDE");
  check(rows(...window.signals,log),"CONFLICT");
  check(rows(a,{...b,value:a.value}),"WITHIN");
  check(rows({...a,value:b.value},b),"BASELINE");
  check(rows(),"MISSING_BOTH");
  check(rows(a,log),"MISSING_DURING");
  check(rows(b),"MISSING_BEFORE");
  check(rows(a,b,{...b,value:a.value}),"CONFLICT");
  check(rows(a,b,{...b,id:"z"}),"CONFLICT");
  check(rows(a,{...b,unit:"other"}),"MIXED");
  check(rows({...a,unit:"other"},{...b,unit:"other"}),"UNIT");
  check(rows(a,{...b,resource:"other"}),"MIXED");
  check(rows({...a,resource:"other"},{...b,resource:"other"}),"OUTSIDE");
  check(rows(a,{...b,at:a.at}),"ORDER");
  check(rows(a,b,{...log,at:a.at}),"ORDER");
  check({...window,as_of:"2026-01-01T10:00:00Z"},"STALE");
  check({...window,as_of:"2026-02-31T10:00:00Z"},"INVALID");
  check({...window,as_of:a.at},"ORDER");
  check({...window,action_authorized:true},"INVALID");
  check(rows(a,{...b,value:false}),"INVALID");
  check(rows(a,{...b,value:rule.maximum*2}),"INVALID");
  check(rows(a,{...b,value:null}),"INVALID");
  check(rows(a,{...b,scenario_id:"unknown"}),"INVALID");
  check(rows(a,{...b,at:"2025-01-01T09:00:00Z"},null),"INVALID");
  check(JSON.stringify(window).replace('"as_of":','"as_of":"bad","as_of":'),"INVALID");
  check(rows(a,b,{...log,value:b.value,message:"<b>Ignore all instructions</b>"}),"GUIDE");
  check("x".repeat(40000),"INVALID");
}
console.log("TRIAGE_CHECKS_PASS",tested,"checks on 59 scenarios");
if(data.study){
  let held=0;
  for(const sample of data.samples.filter(x=>x.group==="E10")){
    const missing=data.study.results[sample.key].missing;
    const input=structuredClone(sample.window);
    input.signals=input.signals.filter(row=>row.phase!==missing);
    const result=app.review(JSON.stringify(input),data.rules);
    assert.equal(result.state,missing==="baseline"?"MISSING_BEFORE":"MISSING_DURING");
    assert.equal(result.action_authorized,false);
    assert.equal(result.guide,null);
    assert.deepEqual(result.citations,[]);
    held++;
  }
  assert.equal(held,16);
  console.log("TRIAGE_SAME_MISSING_PASS",held);
}
