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
 assert.equal(result.generation,env.dynamicGeneration);assert.equal(env.selectedCatalogueIncident,run.incident_id);assert.equal(result.rows.length,4);assert.equal(posts,1);
 p=env.createDynamic(false,null,$("gx-latency"),true);env.selectDynamicRun(null);queue.shift()(response(2));assert.equal(await p,undefined);assert.equal(env.selectedDynamicRun,null);assert.equal(posts,2);
 p=env.createDynamic(true,{campaign:"ENTERPRISE_DATACENTER_V3",scenario_id:"ESXI_HOST_DOWN",tick:1},$("gx-start"),true);queue.shift()({ok:false});assert.equal(await p,undefined);assert.match($("dynamic-result").textContent,/UNKNOWN \/ DENY/);assert.equal(posts,3);
 console.log("GUIDED_GENERATION_PASS: receipt binding, stale response, refusal; three POST attempts");
})().catch(e=>{console.error(e);process.exit(1)});
