// Exercise the exact product HTML's E32 view validator, not a copied implementation.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {test} from 'node:test';
const html=readFileSync(new URL('../vertical/operator.html',import.meta.url),'utf8');
const start=html.indexOf('function preactionReviewView(d,scope){');
const end=html.indexOf('$("overview-preaction-read").addEventListener',start);
assert.ok(start>=0&&end>start);
const view=runInNewContext(html.slice(start,end)+'\npreactionReviewView');
const sha='a'.repeat(64),run='RUN-'+'A'.repeat(16),incident='INC-CI-INGEST-'+'b'.repeat(32),target='c'.repeat(32);
const aliases=['O001','O002','O003'];
const evidence=aliases.map((_,i)=>({evidence_id:'EVD-'+String(i+1).padStart(16,'0'),payload_hash:sha}));
const scope={run,incident,evidence};
const denied=Object.fromEntries(['action_authorized','production_authorized','worker_action_verified','learn_eligible'].map(k=>[k,false]));
function fixture(){
 const common={target_id:target,observation_sha256:sha,review_sha256:sha,state:'OBSERVATION_SUPPORTED',root_cause:'UNKNOWN',operational_decision:'DENY',...denied};
 const call=(role,model)=>({role,model,prompt_version:'E32_V1',status:'VALIDATED',latency_ms:12,request_count:1,retry_count:0,provider_identity_attested:false,cost:null,ttft_ms:null,prompt_tokens:7,completion_tokens:3,total_tokens:10});
 return {classification:'SYNTHETIC_GAMMA_E32_READBACK',historical_only:true,inference_performed:false,receipt_persisted:true,review_id:'PAI-'+'d'.repeat(32),receipt_sha256:sha,operational_decision:'DENY',live_freshness_attested:false,action_authorized:false,production_authorized:false,
 binding:{...common,classification:'SYNTHETIC_E32_REVIEW_EVIDENCE_BINDING',run_id:run,incident_id:incident,binding_sha256:sha,bindings:Object.fromEntries(aliases.map((k,i)=>[k,{...evidence[i]}])),review_persisted:false,live_freshness_attested:false},
 assessment:{...common,classification:'SYNTHETIC_DEPENDENCY_PREACTION_MODEL_REVIEW',incident_type:'CACHE_CONNECTION_FAILURE',resource:'NODE-CI-ENT-CACHE-PAY',observation_aliases:Object.fromEntries(aliases.map(k=>[k,sha])),confidence:null,persisted_evidence:false,causality_established:false,model_independence_attested:false,
 analyst:{candidate_id:'C001',observation_aliases:[...aliases],verdict:'SELECT_CANDIDATE'},critic:{candidate_id:'C001',observation_aliases:[...aliases],verdict:'AGREE_CANDIDATE'},invocations:[call('ANALYST','a'),call('CRITIC','c')]}};
}
test('exact selected historical receipt',()=>{const r=view(fixture(),scope);assert.equal(r.a.state,'OBSERVATION_SUPPORTED');assert.equal(r.refs.length,3);});
test('second family and unknown token counts',()=>{const d=fixture();d.assessment.incident_type='BROKER_CONSUMER_FAILURE';d.assessment.resource='NODE-CI-ENT-QUEUE-CRM';Object.assign(d.assessment.invocations[0],{prompt_tokens:null,completion_tokens:null,total_tokens:null});assert.equal(view(d,scope).a.incident_type,'BROKER_CONSUMER_FAILURE');});
test('abstention, dispute and failed call are historical, not permission',()=>{
 for(const mode of ['abstain','dispute','failed']){
  const d=fixture(),a=d.assessment;
  if(mode==='dispute'){a.critic.verdict='CHALLENGE_CANDIDATE';a.state='DISPUTED';}
  else if(mode==='abstain'){a.analyst={candidate_id:null,observation_aliases:[],verdict:'ABSTAIN'};a.critic=null;a.invocations.pop();a.state='UNKNOWN';}
  else {a.critic=null;a.invocations[1].status='REJECTED';a.state='UNKNOWN';}
  d.binding.state=a.state;assert.equal(view(d,scope).a.state,a.state);
 }
});
test('reject scope/authority/metrics/Evidence mutations',()=>{
 const mutations=[
 d=>d.binding.run_id='RUN-'+'F'.repeat(16),d=>d.binding.incident_id='foreign',d=>d.action_authorized=true,
 d=>d.inference_performed=true,d=>d.live_freshness_attested=true,d=>d.binding.learn_eligible=true,
 d=>d.assessment.worker_action_verified=true,d=>d.assessment.causality_established=true,
 d=>d.binding.bindings.O003={...d.binding.bindings.O001},d=>d.binding.bindings.O003.payload_hash='f'.repeat(64),
 d=>d.assessment.state='UNKNOWN',d=>d.assessment.critic.observation_aliases=['O001','O001','O003'],
 d=>d.assessment.invocations[0].latency_ms=-1,d=>d.assessment.invocations[0].total_tokens=11,
 d=>d.assessment.invocations[0].provider_identity_attested=true,d=>d.assessment.invocations[0].retry_count=1,
 d=>d.assessment.invocations[1].model='a',d=>d.assessment.resource='foreign',
 d=>d.assessment.invocations[0].status='REJECTED',d=>d.binding.review_sha256='e'.repeat(64)
 ];
 for(const mutate of mutations){const d=fixture();mutate(d);assert.throws(()=>view(d,scope));}
 assert.throws(()=>view(fixture(),{...scope,evidence:evidence.slice(1)}));
});
test('product panel has only historical lookup and resets on selection',()=>{
 assert.ok(html.includes('id="overview-preaction-read" type="button" disabled'));
 const reset=html.slice(html.indexOf("function clearComponentOverview(){"),html.indexOf("function resetOverview("));
 assert.ok(reset.startsWith("function clearComponentOverview(){"));
 assert.ok(reset.includes("clearDependencyReview();"));
 assert.ok(reset.includes("clearPreactionOverview();"));
 const clear=html.slice(html.indexOf("function clearPreactionOverview(){"),html.indexOf("function clearComponentOverview(){"));
 const nodes=new Map();
 const ctx={preactionGeneration:7,$:id=>{if(!nodes.has(id))nodes.set(id,{children:["stale"],replaceChildren(){this.children=[];}});return nodes.get(id);}};
 runInNewContext(clear+"\nclearPreactionOverview()",ctx);
 assert.equal(ctx.preactionGeneration,8);
 assert.equal(ctx.$("overview-preaction-read").disabled,true);
 assert.equal(ctx.$("overview-preaction-result").hidden,true);
 assert.equal(ctx.$("overview-preaction-result").children.length,0);
 assert.ok(html.includes('generation===preactionGeneration&&scope===componentScope'));
 const handler=html.slice(end,html.indexOf('$("overview-memory-read").addEventListener',end));
 assert.equal((handler.match(/fetch\(/g)||[]).length,1);
 assert.ok(handler.includes('/api/v1/dependency/preaction-readback'));
 assert.ok(handler.includes('body:JSON.stringify({run_id:scope.run})'));
 assert.ok(handler.includes('HISTORICAL / DENY'));
});

 
// Exercise the actual E31 handler together with its actual response validator.
// The DOM and transport are synthetic test doubles, not a browser qualification.
function e31Harness(){
 const start=html.indexOf("function dependencyReviewView(d,proof,expectedId){");
 const end=html.indexOf('$("overview-dependency-ai").addEventListener',start);
 assert.ok(start>=0&&end>start);
 const evidence31=[1,2,3].map(i=>({evidence_id:"EVD-"+String(i).padStart(16,"0"),payload_hash:sha}));
 const proof={run_id:run,incident_id:incident,incident_type:"CACHE_CONNECTION_FAILURE",receipt_sha256:sha,component_verdict:"RECOVERED",evidence:evidence31};
 const answer=(verdict)=>({verdict,candidate_id:"C001",evidence_ids:evidence31.map(x=>x.evidence_id)});
 const call=(role,model)=>({role,model,prompt_version:"E31_V1",status:"VALIDATED",latency_ms:10,request_count:1,retry_count:0});
 const saved={review_id:"DAI-"+"d".repeat(32),receipt_sha256:sha,receipt_persisted:true,operational_decision:"DENY",production_authorized:false,
  assessment:{classification:"SYNTHETIC_DEPENDENCY_ARCHIVE_MODEL_REVIEW",...proof,archive_sha256:sha,review_sha256:sha,root_cause:"UNKNOWN",confidence:null,operational_decision:"DENY",...denied,causality_established:false,model_independence_attested:false,
  analyst:answer("SELECT_CANDIDATE"),critic:answer("AGREE_CANDIDATE"),invocations:[call("ANALYST","a"),call("CRITIC","c")],state:"OBSERVATION_SUPPORTED"}};
 function el(){return {disabled:false,hidden:false,textContent:"",children:[],append(...args){this.children.push(...args);},replaceChildren(...args){this.children=args;}};}
 const nodes=new Map();
 const requests=[];
 const context={componentScope:{run,incident},dependencyProof:proof,dependencyReview:null,dependencyGeneration:0,selectedDynamicRun:run,overviewIncident:incident,
  $:id=>{if(!nodes.has(id))nodes.set(id,el());return nodes.get(id);},document:{createElement:el},
  fetch:async(url,options)=>{requests.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>saved};}};
 const execute=runInNewContext(html.slice(start,end)+"\nrequestDependencyReview",context);
 return {context,execute,requests,saved};
}
test("E31 first historical lookup by verified Run needs no cached receipt",async()=>{
 const h=e31Harness();await h.execute(true);
 assert.equal(h.requests.length,1);
 assert.equal(h.requests[0].url,"/api/v1/dependency/ai-readback");
 assert.equal(h.requests[0].body.run_id,run);
 assert.equal(Object.keys(h.requests[0].body).length,1);
 assert.equal(h.context.dependencyReview.review_id,h.saved.review_id);
 await h.execute(true);
 assert.equal(h.requests.length,2);
 assert.equal(h.requests[1].url,"/api/v1/dependency/ai-readback");
 assert.equal(h.requests[1].body.review_id,h.saved.review_id);
 assert.equal(h.context.$("overview-dependency-state").textContent,"Persisted advisory review / DENY");
});
test("E31 invalid scope is rejected before mutation or transport",async()=>{
 for(const bad of ["no-scope","no-proof","wrong-run","wrong-incident","hidden","foreign-proof"]){
  const h=e31Harness(),c=h.context;
  c.dependencyReview=h.saved;c.dependencyGeneration=7;
  if(bad==="no-scope")c.componentScope=null;
  if(bad==="no-proof")c.dependencyProof=null;
  if(bad==="wrong-run")c.selectedDynamicRun="foreign";
  if(bad==="wrong-incident")c.overviewIncident="foreign";
  if(bad==="hidden")c.$("overview-content").hidden=true;
  if(bad==="foreign-proof")c.dependencyProof={...c.dependencyProof,run_id:"foreign"};
  c.$("overview-dependency-result").append("retained");
  await h.execute(true);
  assert.equal(h.requests.length,0,bad);
  assert.equal(c.dependencyGeneration,7,bad);
  assert.equal(c.dependencyReview,h.saved,bad);
  assert.deepEqual(c.$("overview-dependency-result").children,["retained"]);
 }
});
test("E31 unavailable readback is DENY and never falls back to inference",async()=>{
 const h=e31Harness();
 h.context.fetch=async(url,options)=>{h.requests.push({url,body:JSON.parse(options.body)});return {ok:false};};
 await h.execute(true);
 assert.equal(h.requests.length,1);
 assert.equal(h.requests[0].url,"/api/v1/dependency/ai-readback");
 assert.equal(h.context.dependencyReview,null);
 assert.equal(h.context.$("overview-dependency-result").hidden,true);
 assert.match(h.context.$("overview-dependency-state").textContent,/UNKNOWN \/ DENY/);
 assert.equal(h.context.$("overview-dependency-replay").disabled,false);
});
test("E31 delayed response cannot repopulate another incident",async()=>{
 const h=e31Harness();
 let resolve;
 h.context.fetch=()=>new Promise(r=>{resolve=r;});
 const task=h.execute(true);
 h.context.componentScope={run:"foreign",incident};h.context.dependencyGeneration++;
 resolve({ok:true,json:async()=>h.saved});
 await task;
 assert.equal(h.context.dependencyReview,null);
 assert.equal(h.context.$("overview-dependency-result").hidden,true);
});

 
// Exercise actual E32 rendering with the existing synthetic DOM approach.
function e32Harness(saved=fixture()){
 const nodes=new Map(),requests=[];
 let click;
 function el(){return {disabled:false,hidden:false,textContent:"",children:[],append(...args){this.children.push(...args);},replaceChildren(...args){this.children=args;},addEventListener(event,fn){assert.equal(event,"click");click=fn;}};}
 const context={componentScope:scope,preactionGeneration:0,selectedDynamicRun:run,overviewIncident:incident,
  $:id=>{if(!nodes.has(id))nodes.set(id,el());return nodes.get(id);},document:{createElement:el},
  fetch:async(url,options)=>{requests.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>saved};}};
 const endHandler=html.indexOf('$("overview-memory-read").addEventListener',end);
 assert.ok(endHandler>end);
 runInNewContext(html.slice(start,endHandler),context);
 return {context,requests,execute:()=>click(),result:()=>context.$("overview-preaction-result")};
}
function flatten(node){return [node.textContent,...node.children.flatMap(flatten)].join("\n");}
test("E32 Operations renders measured telemetry and bound fingerprints",async()=>{
 const h=e32Harness();await h.execute();
 assert.equal(h.requests.length,1);
 assert.equal(h.requests[0].url,"/api/v1/dependency/preaction-readback");
 assert.equal(h.result().hidden,false);
 const text=flatten(h.result());
 for(const value of ["AI Operations · E32 historical review","Data Persistence · E32 review and Evidence","Prompt tokens: 7","Completion tokens: 3","Total tokens: 10","Requests: 1","Retries: 0","Latency: 0.012 s","Original Run: "+run,"Bound Evidence: 3","Review receipt: "+sha,...evidence.map(e=>e.evidence_id+" · "+e.payload_hash),"service restart not attested"])assert.ok(text.includes(value),value);
});
test("E32 unknown metrics stay unavailable and foreign evidence stays hidden",async()=>{
 const d=fixture();d.assessment.incident_type="BROKER_CONSUMER_FAILURE";d.assessment.resource="NODE-CI-ENT-QUEUE-CRM";
 Object.assign(d.assessment.invocations[0],{prompt_tokens:null,completion_tokens:null,total_tokens:null});
 const h=e32Harness(d);await h.execute();
 assert.ok(flatten(h.result()).includes("Total tokens: unavailable"));
 d.binding.bindings.O003.payload_hash="f".repeat(64);
 await h.execute();assert.equal(h.result().hidden,true);assert.equal(h.result().children.length,0);
 assert.match(h.context.$("overview-preaction-state").textContent,/UNKNOWN \/ DENY/);
});
test("E32 late readback cannot populate a changed selection",async()=>{
 const h=e32Harness();let resolve;
 h.context.fetch=()=>new Promise(r=>{resolve=r;});
 const task=h.execute();h.context.selectedDynamicRun="foreign";h.context.preactionGeneration++;
 resolve({ok:true,json:async()=>fixture()});await task;
 assert.equal(h.result().hidden,true);assert.equal(h.result().children.length,0);
});
