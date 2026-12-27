const assert=require("node:assert/strict"), vm=require("node:vm"), fs=require("node:fs");
const h=fs.readFileSync(__dirname+"/operator.html","utf8");
const start=h.indexOf("async function createDynamic("), end=h.indexOf('\n$("create-dynamic").addEventListener',start);
assert(start>=0&&end>start);
const nodes=new Map();
const $=id=>{if(!nodes.has(id))nodes.set(id,{disabled:false,textContent:""});return nodes.get(id)};
const run={run_id:"RUN-ABCDEF0123456789",incident_id:"INC-CI-INGEST-"+"a".repeat(32),mode:"DEMO"};
let posts=0, queue=[];
const env={$,location:{protocol:"http:",hostname:"127.0.0.1"},contextGeneration:0,dynamicGeneration:0,selectedDynamicRun:null,selectedCatalogueIncident:null,
  validString:x=>typeof x==="string"&&x.length>0,resetDynamicApproval(){},rememberOverviewRun(){},
  fetch:()=>{posts++;return new Promise(resolve=>queue.push(resolve))}};
env.selectDynamicRun=(id,incident=null)=>{env.dynamicGeneration++;env.selectedDynamicRun=id;env.selectedCatalogueIncident=incident;};
vm.createContext(env);vm.runInContext(h.slice(start,end),env);
const response=(n)=>({ok:true,json:async()=>({production_authorized:false,core:{production_authorized:false,classification:"SYNTHETIC_CANONICAL_RUN",policy:"DENY",rca:"UNKNOWN",run},stored_evidence:Array.from({length:n},(_,i)=>({evidence_id:"EVD-"+String(i+1).repeat(16),payload_hash:"a".repeat(64)}))})});
(async()=>{
 let p=env.createDynamic(true,null,$("overview-create"),true);queue.shift()(response(4));let result=await p;
 assert.equal(result.generation,env.dynamicGeneration);assert.equal(env.selectedCatalogueIncident,run.incident_id);assert.equal(result.rows.length,4);assert.equal(result.evidence.length,4);assert.equal(posts,1);
 p=env.createDynamic(false,null,$("gx-latency"),true);env.selectDynamicRun(null);queue.shift()(response(2));assert.equal(await p,undefined);assert.equal(env.selectedDynamicRun,null);assert.equal(posts,2);
 p=env.createDynamic(true,{campaign:"ENTERPRISE_DATACENTER_V3",scenario_id:"ESXI_HOST_DOWN",tick:1},$("gx-start"),true);queue.shift()({ok:false});assert.equal(await p,undefined);assert.match($("dynamic-result").textContent,/UNKNOWN \/ DENY/);assert.equal(posts,3);
 p=env.createDynamic(true,null,$("overview-create"),true);const duplicate=await response(4).json();duplicate.stored_evidence[1]=duplicate.stored_evidence[0];queue.shift()({ok:true,json:async()=>duplicate});assert.equal(await p,undefined);assert.equal(env.selectedDynamicRun,null);assert.equal(posts,4);
 console.log("GUIDED_GENERATION_PASS: receipt binding, stale response, refusal, duplicate rejection; four POST attempts");
})().catch(e=>{console.error(e);process.exit(1)});

// Witnesses for the guided receipt binding, independent of the ingestion VM.
(()=>{
const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
const h=fs.readFileSync(__dirname+"/operator.html","utf8");
const run="RUN-ABCDEF0123456789",incident="INC-CI-INGEST-"+"a".repeat(32);
const receipt=[{evidence_id:"EVD-"+"1".repeat(16),payload_hash:"a".repeat(64)}];
const other=[{evidence_id:receipt[0].evidence_id,payload_hash:"b".repeat(64)}];
const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,{textContent:"",hidden:false,disabled:false});return nodes.get(id)};
let renders=0,invalidates=0,payload;
const env={$,location:{protocol:"http:",hostname:"127.0.0.1"},selectedDynamicRun:run,selectedCatalogueIncident:incident,contextGeneration:0,overviewIncident:incident,historicalOverview:false,validString:x=>typeof x==="string"&&x.length>0,resetE17Operator(){},resetDynamicApproval(){},renderOverview(){renders++},invalidateCatalogueContext(){invalidates++},fetch:async()=>({ok:true,json:async()=>payload})};
vm.createContext(env);vm.runInContext(h.slice(h.indexOf("async function loadContext("),h.indexOf('\n$("load-context").addEventListener')),env);
function response(evidence){return {production_authorized:false,binding:"VERIFIED_DYNAMIC_LAB_NODE",core:{classification:"SYNTHETIC_CANONICAL_RUN",production_authorized:false,run:{run_id:run,incident_id:incident}},context:{classification:"SYNTHETIC_LAB_CONTEXT",run_id:run,production_authorized:false,tenant_acl_qualified:false,policy:"DENY",rca:"UNKNOWN",affected:[],evidence},copilot:{classification:"SYNTHETIC_COPILOT_CONTEXT",run_id:run,incident_id:incident,confidence:null,operational_decision:"DENY",production_authorized:false,sources:evidence,analysis:{classification:"SYNTHETIC_RULE_BASED_ANALYST",root_cause:"UNKNOWN",confidence:null,evidence_ids:evidence.map(e=>e.evidence_id)},criticism:{classification:"SYNTHETIC_RULE_BASED_CRITIC",causality_established:false,operational_decision:"DENY",production_authorized:false,evidence_supported:true}}}}
(async()=>{
 payload=response(receipt);await env.loadContext(false,run,receipt);assert.equal(renders,1,"valid matching receipt");
 payload=response(other);const result=await env.loadContext(false,run,receipt);
 assert.equal(result,false,"same Run and incident but replaced evidence hash must be rejected");
 assert.equal(renders,1,"no new render");assert.equal(invalidates,1);
 payload=response([...receipt,{evidence_id:"EVD-"+"2".repeat(16),payload_hash:"c".repeat(64)}]);await env.loadContext(false,run,receipt);assert.equal(renders,2,"later additional evidence allowed");
 payload=response([]);assert.equal(await env.loadContext(false,run,receipt),false,"missing evidence refused");
 console.log("GUIDED_RECEIPT_CONTEXT_PASS");
})().catch(e=>{console.error(e);process.exit(1)});

})();
