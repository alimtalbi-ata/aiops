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
 assert.ok(html.includes('function clearComponentOverview(){clearDependencyReview();clearPreactionOverview();'));
 assert.ok(html.includes('generation===preactionGeneration&&scope===componentScope'));
 const handler=html.slice(end,html.indexOf('$("overview-memory-read").addEventListener',end));
 assert.equal((handler.match(/fetch\(/g)||[]).length,1);
 assert.ok(handler.includes('/api/v1/dependency/preaction-readback'));
 assert.ok(handler.includes('body:JSON.stringify({run_id:scope.run})'));
 assert.ok(handler.includes('HISTORICAL / DENY'));
});
