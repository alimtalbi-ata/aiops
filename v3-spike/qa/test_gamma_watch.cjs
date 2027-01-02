"use strict";
const fs=require("node:fs"),a=require("node:assert/strict"),g=require("./gamma_watch.js");
const dir=process.argv[2],read=k=>JSON.parse(fs.readFileSync(dir+"/"+k+".json"));
const d=read("watch"),search=g.index(d.rules),trials=read("evaluation").map(q=>{
  const rule=d.rules.find(r=>r.metric===q.expected);
  const old=1+q.previous.indexOf(rule.guide),rank=1+search(q.query).findIndex(x=>x.rule.metric===q.expected);
  return {query:q.query,expected:q.expected,title:rule.title,old,rank};
});
a.equal(d.rules.length,59);a.deepEqual([trials.length,trials.filter(t=>t.old===1).length,trials.filter(t=>t.old).length,trials.filter(t=>t.rank===1).length],[16,10,15,16]);
a.deepEqual(search("zzzxxxx"),[]);
let observations=0,episodes=0,slices=0,series=0;
const states={};
for(const campaign of d.campaigns){
  episodes+=campaign.episodes;
  const step=g.monitor(d.rules),repeat=g.monitor(d.rules);
  for(const f of campaign.frames){
    ++slices;observations+=f.values.length;
    for(const v of f.values)a.deepEqual(Object.keys(v).sort(),"classification metric occurred_at production_authorized resource tick unit value".split(" "));
    const rows=step(f),order=(x,y)=>x.rule.metric.localeCompare(y.rule.metric)||x.rule.resource.localeCompare(y.rule.resource);
    a.deepEqual(rows.sort(order),repeat({...f,values:f.values.concat(f.values).reverse()}).sort(order));
    for(const r of rows){
      ++series;states[r.state]=(states[r.state]||0)+1;
      const hit=x=>r.rule.low?x<=r.rule.threshold:x>=r.rule.threshold;
      a.equal(r.state==="CONFLICT",r.values.length>1);
      if(r.values.length===1)a.equal(hit(r.values[0]),["GUIDE","MISSING_BEFORE"].includes(r.state));
      if(r.state==="GUIDE"){
        a.equal(r.guide,r.rule.guide);a.equal(hit(r.before),false);
        const [i,j]=r.citations.map(t=>Number(t.slice(1)));
        a.ok(i<j&&campaign.frames[j-1]===f&&j-i<=60);
        a.ok(campaign.frames[i-1].values.some(v=>v.resource===r.rule.resource&&v.metric===r.rule.metric&&v.value===r.before));
      }else a.ok(!r.guide);
    }
  }
}
a.deepEqual([episodes,slices,observations,series],[310,360,1569,1523]);
for(const metric of ["http_error_rate","healthy_power_supplies"]){
  const r=d.rules.find(x=>x.metric===metric),ok=r.threshold+(r.low?1:-1),bad=r.threshold;
  const frame=(tick,s,...values)=>{
    const at=new Date(1700000000000+s*1000).toISOString().replace(".000Z","Z");
    return {at,values:values.map(value=>({resource:r.resource,metric,unit:r.unit,production_authorized:false,tick,occurred_at:at,value}))};
  };
  const step=g.monitor(d.rules);
  for(const patch of [{metric:"unknown"},{production_authorized:true},{unit:"?"},{value:NaN},{value:-1},{tick:2}]){
    const f=frame(1,0,ok);Object.assign(f.values[0],patch);a.throws(()=>step(f),/invalid/);
  }
  const verify=(state,...args)=>a.equal(step(frame(...args))[0].state,state);
  verify("NORMAL",1,0,ok);a.throws(()=>step(frame(2,0,bad)),/clock/);
  verify("GUIDE",2,5,bad);verify("CONFLICT",3,10,bad,ok);
  verify("MISSING_BEFORE",4,15,bad);verify("RETURN",5,20,ok);
  verify("MISSING_BEFORE",6,321,bad);verify("NORMAL",7,622,ok);
}
const result={revision:d.revision,episodes,slices,observations,series,states,trials};
fs.writeFileSync(dir+"/summary.json",JSON.stringify(result,null,2));
console.log("WATCH_PASS",states);
