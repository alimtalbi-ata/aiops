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

// Compare an uninterrupted stream with the same window replayed after startup.
const warmStates={},added=[],historySizes=[];
for(const [n,c] of d.campaigns.entries()){
  const warm=g.monitor(d.rules,c.history),cold=g.monitor(d.rules),continuous=g.monitor(d.rules);
  historySizes.push(c.history.flatMap(f=>f.values).length);
  for(const f of c.history){
    for(const v of f.values)a.deepEqual(Object.keys(v).sort(),"classification metric occurred_at production_authorized resource tick unit value".split(" "));
    continuous(f);
  }
  for(const [j,f] of c.frames.entries()){
    const current=warm(f),fresh=cold(f);
    const uninterrupted=continuous({...f,values:f.values.map(v=>({...v,tick:v.tick+c.history.length}))});
    const observable=({rule,values,state,guide,before,referenceAt})=>[rule,values,state,guide,before,referenceAt];
    a.deepEqual(current.map(observable),uninterrupted.map(observable));
    for(const [k,r] of current.entries()){
      warmStates[r.state]=(warmStates[r.state]||0)+1;
      if(r.state===fresh[k].state)continue;
      a.equal(fresh[k].state,"MISSING_BEFORE");a.equal(r.state,"GUIDE");
      const age=(Date.parse(f.at)-Date.parse(r.referenceAt))/1000;
      a.ok(age>0&&age<=300);a.deepEqual(r.citations,[r.referenceId,"t"+(j+1)]);
      a.match(r.referenceId,/^h\d+$/);
      const ref=c.history[Number(r.referenceId.slice(1))-1];
      a.equal(ref.at,r.referenceAt);
      a.ok(ref.values.some(v=>v.resource===r.rule.resource&&v.metric===r.rule.metric&&v.value===r.before));
      added.push({sequence:n+1,tick:j+1,resource:r.rule.resource,metric:r.rule.metric,age,
        referenceAt:r.referenceAt,at:f.at,before:r.before,value:r.values[0],citations:r.citations});
    }
  }
}
a.deepEqual(historySizes,[265,276,243]);a.equal(added.length,147);
a.deepEqual(warmStates,{MISSING_BEFORE:551,RETURN:292,GUIDE:663,CONFLICT:13,NORMAL:4});
const fixture=(tick,seconds,...values)=>{
  const at=new Date(1700000000000+seconds*1000).toISOString().replace(".000Z","Z");
  return {at,values:values.map(value=>({resource:d.rules[0].resource,metric:d.rules[0].metric,unit:d.rules[0].unit,
    value,occurred_at:at,tick,production_authorized:false}))};
};
const start=history=>g.monitor(d.rules,history);
a.equal(start([fixture(1,0,2)])(fixture(1,300,10))[0].state,"GUIDE");
a.equal(start([fixture(1,0,2)])(fixture(1,301,10))[0].state,"MISSING_BEFORE");
a.equal(start([fixture(1,0,2),fixture(2,5,1,2)])(fixture(1,10,10))[0].state,"MISSING_BEFORE");
a.throws(()=>start([fixture(1,10,2)])(fixture(1,10,10)),/clock/);
a.throws(()=>start([fixture(1,20,2)])(fixture(1,10,10)),/clock/);
a.throws(()=>start(Array(61).fill(fixture(1,0,2))),/history/);
fs.writeFileSync(dir+"/history.json",JSON.stringify({revision:d.revision,states,warmStates,historySizes,added},null,2));
console.log("HISTORY_PASS",added.length,warmStates);
