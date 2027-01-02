"use strict";
// A single read-only engine for the offline UI and the Node CLI. Rules come only
// from the built-in LAB catalogue, never from an imported signal window.
const GammaSignalReview = (() => {
  const ageMs=300000, size=32768, fields=["id","resource","metric","unit","phase","at"];
  const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const keys=(o,names)=>object(o)&&Object.keys(o).length===names.length&&names.every(k=>Object.hasOwn(o,k));
  const code=x=>typeof x==="string"&&/^[a-zA-Z0-9._-]{1,100}$/.test(x);
  const time=s=>{
    if(typeof s!=="string"||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s))return NaN;
    const t=Date.parse(s);
    return Number.isFinite(t)&&new Date(t).toISOString().replace(".000Z","Z")===s?t:NaN;
  };
  const safe={environment:"LAB",root_cause:"UNKNOWN",production_authorized:false,
    operational_decision:"DENY",action_authorized:false,l4:"HOLD",worker_submissions:0};
  function result(state, extras={}){
    return {schema:"gamma.signal.review.v1",state,guide:null,citations:[],...extras,...safe};
  }
  function parse(text){
    if(typeof text!=="string"||text.length>size)throw new Error("size");
    const data=JSON.parse(text);
    // JSON.parse alone silently keeps only the last occurrence of a repeated key.
    const stack=[];
    for(const m of text.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}\[\]]/g)){
      const token=m[0];
      if(token==="{"||token==="[")stack.push(new Set());
      else if(token==="}"||token==="]")stack.pop();
      else if(token.endsWith(":")){
        const name=JSON.parse(token.slice(0,-1));
        const top=stack[stack.length-1];
        if(top.has(name))throw new Error("duplicate key");
        top.add(name);
      }
    }
    return data;
  }
  function decide(input,rules){
    if(!keys(input,["schema","as_of","signals"])||input.schema!=="gamma.lab.signals.v1"||
       !Array.isArray(input.signals)||input.signals.length>32||!Number.isFinite(time(input.as_of)))
      return result("INVALID");
    if(!input.signals.length)return result("MISSING_BOTH");
    const {signals}=input, seen=new Map(), first=signals[0];
    const end=time(input.as_of);
    for(const row of signals){
      if(!object(row)||!["baseline","incident","log","event"].includes(row.phase))return result("INVALID");
      const context=["log","event"].includes(row.phase);
      const extras=context?("value" in row?["message","value"]:["message"]):["value"];
      if(!keys(row,fields.concat(extras))||![row.id,row.resource,row.metric,row.unit].every(code)||
         !Number.isFinite(time(row.at)))return result("INVALID");
      if(context&&(typeof row.message!=="string"||!row.message.trim()||row.message.length>256||
         /[\u0000-\u001f\u007f]/.test(row.message)))return result("INVALID");
      if("value" in row&&(!Number.isFinite(row.value)||row.value<0))return result("INVALID");
    }
    for(const row of signals){
      if(row.resource!==first.resource||row.metric!==first.metric||row.unit!==first.unit)return result("MIXED");
      if(time(row.at)>end)return result("ORDER");
      if(end-time(row.at)>ageMs)return result("STALE");
      if(seen.has(row.id)){
        const old=seen.get(row.id);
        if(!Object.keys(row).every(k=>row[k]===old[k])||Object.keys(old).length!==Object.keys(row).length)
          return result("CONFLICT");
      }else seen.set(row.id,row);
    }
    const matches=rules.filter(r=>r.resource===first.resource&&r.metric===first.metric);
    if(matches.length!==1)return result("OUTSIDE");
    const rule=matches[0];
    if(rule.unit!==first.unit)return result("UNIT");
    const values=[...seen.values()];
    for(const row of values){
      if("value" in row&&(!Number.isFinite(row.value)||row.value<0||row.value>rule.maximum||
         (["binary","count","messages","bytes"].includes(rule.unit)&&!Number.isSafeInteger(row.value))))
        return result("INVALID");
    }
    const before=values.filter(x=>x.phase==="baseline"), during=values.filter(x=>x.phase==="incident");
    const info={resource:rule.resource,metric:rule.metric,unit:rule.unit,received:signals.length,
      unique:values.length,threshold:rule.threshold,low:rule.low};
    if(before.length>1||during.length>1)return result("CONFLICT",info);
    if(!before.length||!during.length)
      return result(!before.length&&!during.length?"MISSING_BOTH":!before.length?"MISSING_BEFORE":"MISSING_DURING",info);
    const a=before[0], b=during[0];
    if(time(a.at)>=time(b.at))return result("ORDER",info);
    for(const row of values){
      if(row.phase!=="log"&&row.phase!=="event")continue;
      if(time(row.at)<time(b.at))return result("ORDER",info);
      // A structured conflicting observation vetoes advice. Free text never replaces a measurement.
      if("value" in row&&row.value!==b.value)return result("CONFLICT",info);
    }
    const alert=v=>rule.low?v<=rule.threshold:v>=rule.threshold;
    if(alert(a.value))return result("BASELINE",info);
    if(!alert(b.value))return result("WITHIN",info);
    return result("GUIDE",{...info,guide:rule.guide,citations:[a.id,b.id]});
  }
  function review(text,rules){
    try{return decide(parse(text),rules);}catch{return result("INVALID");}
  }
  return Object.freeze({review,parse,size});
})();
if(typeof module!=="undefined"&&module.exports){
  module.exports=GammaSignalReview;
  if(require.main===module){
    const fs=require("node:fs");
    const [manifest,filename]=process.argv.slice(2);
    if(!manifest||!filename)throw new Error("usage: node gamma_signal_review.js triage.json signals.json");
    const preset=JSON.parse(fs.readFileSync(manifest,"utf8"));
    if(preset.schema!=="gamma.horizon.lab.v1"||preset.environment!=="LAB"||
       preset.operational_decision!=="DENY"||preset.action_authorized!==false||
       preset.production_authorized!==false||preset.l4!=="HOLD"||preset.rules.length!==59)
      throw new Error("invalid LAB catalogue");
    const input=fs.statSync(filename).size>4*GammaSignalReview.size?"":fs.readFileSync(filename,"utf8");
    console.log(JSON.stringify(GammaSignalReview.review(input,preset.rules),null,2));
  }
}
