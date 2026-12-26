// Offline regression tests for the actual GAMMA SRE receipt reader.
// Run: node --test v3-spike/vertical/test_gamma_sre_receipt.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/operator.html','utf8');
const start=html.indexOf('  if(r.sre_references===undefined){');
const end=html.indexOf('  $("ai-decision-result").textContent=lines.join',start);
assert.ok(start>=0&&end>start,'SRE reader must exist');
const script=new vm.Script(html.slice(start,end));
const cid='REF-'+'a'.repeat(64),run='RUN-'+'A'.repeat(16);
function fixture(){
 return {run_ids:[run],analyst:{candidate_id:'candidate',reference_ids:[cid]},critic:{candidate_id:'candidate',reference_ids:[]},sre_references:[{citation_id:cid,reference_id:'SRE-K8S-TRIAGE-001',run_id:run,resource:'NODE-CI-ENT-K8S-PAR',sha256:'b'.repeat(64),version:1,observed_evidence:false,model_reviews:{ANALYST:'APPLICABLE_CHECK',CRITIC:'UNCERTAIN'}}]};
}
function render(r){const lines=[];script.runInNewContext({r,lines,assessmentHash:x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)},{timeout:1000});return lines.join('\n');}
test('distinct verdicts and no authority',()=>{const s=render(fixture());assert.match(s,/ANALYST SRE: APPLICABLE_CHECK/);assert.match(s,/CRITIC SRE: UNCERTAIN/);assert.match(s,/not Evidence/);assert.match(s,/no action authority/);});
test('legacy receipt',()=>{const r=fixture();delete r.sre_references;assert.match(render(r),/legacy receipt/);});
test('empty inventory',()=>{const r=fixture();r.sre_references=[];assert.match(render(r),/No SRE references/);});
for(const [name,mutate] of [
 ['duplicate',r=>r.sre_references.push(r.sre_references[0])],
 ['foreign resource',r=>r.sre_references[0].resource='NODE-FOREIGN'],
 ['foreign run',r=>r.sre_references[0].run_id='RUN-'+'B'.repeat(16)],
 ['observed Evidence',r=>r.sre_references[0].observed_evidence=true],
 ['inconsistent verdict',r=>r.sre_references[0].model_reviews.CRITIC='APPLICABLE_CHECK'],
 ['missing review',r=>delete r.sre_references[0].model_reviews.ANALYST],
 ['invalid hash',r=>r.sre_references[0].sha256='invalid'],
 ['extra authority',r=>r.sre_references[0].action_authorized=true],
 ['unsupported version',r=>r.sre_references[0].version=2]
])test('reject '+name,()=>{const r=fixture();mutate(r);assert.throws(()=>render(r));});

// Run the complete async entry point, including digest checks and invalidation.
const crypto=require('node:crypto');
const reader=html.slice(html.indexOf('let telemetryGeneration=0'),html.indexOf('function renderTelemetry('));
function harness(fetch,subtle=crypto.webcrypto.subtle){
 const nodes={},events={};
 const $=id=>nodes[id]??={textContent:'',addEventListener:(name,fn)=>events[id+name]=fn,replaceChildren(){this.textContent='';}};
 const sandbox={fetch,$,crypto:{subtle},TextEncoder,window:{addEventListener:(k,fn)=>events[k]=fn},
  assessmentHash:x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x),validString:x=>typeof x==='string'&&!!x};
 vm.runInNewContext(reader,sandbox);
 return {read:sandbox.readPersistedDecision,events,$,result:()=>$('ai-decision-result').textContent};
}
const hash=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function sample(resource='NODE-CI-ENT-K8S-PAR',sha256='dc2c23998bda7ce4d7d3ab9d257b818638328a47d65eb0a17c4fc5497c3187cc'){
 const review={review_id:'AI-'+'c'.repeat(32),run_ids:[run,'RUN-'+'B'.repeat(16)],receipt_sha256:'d'.repeat(64),state:'UNKNOWN',context_sha256:'e'.repeat(64)};
 const deny={operational_decision:'DENY',production_authorized:false,action_authorized:false};
 const decision={...fixture(),...review,...deny,classification:'SYNTHETIC_AI_DECISION_HANDOFF',observed_evidence:[]};
 const ref=decision.sre_references[0];
 Object.assign(ref,{resource,sha256,citation_id:'REF-'+hash({reference_id:ref.reference_id,run_id:run,sha256})});
 Object.assign(decision.analyst,{reference_ids:[ref.citation_id],evidence_ids:[],verdict:'SELECT_CANDIDATE'});
 Object.assign(decision.critic,{evidence_ids:[],verdict:'CHALLENGE_CANDIDATE'});
 return {review,ref,decision,response:{ok:true,json:async()=>({...review,...deny,classification:'SYNTHETIC_GAMMA_AI_DECISION_READBACK',decision_sha256:hash(decision),decision,inference_performed:false,tenant_acl_qualified:false})}};
}
test('both pinned scopes, no stale SRE on legacy',async()=>{
 for(const data of [sample(),sample('NODE-CI-ENT-POD-PAY','a4ae3b508e665f5b9814836dfdd801ed993014ac7ee361eeddd17fc597d5e075')]){
  const h=harness(async()=>data.response);
  await h.read(data.review);assert.match(h.result(),/CRITIC SRE: UNCERTAIN/);
  delete data.decision.sre_references;
  await h.read(data.review);assert.match(h.result(),/SRE review details not recorded/);assert.doesNotMatch(h.result(),/SRE-K8S/);
 }
});
test('reject other selected Run, scope swap, forged digest and citation',async()=>{
 const moved=sample(),swapped=sample();
 moved.ref.run_id=moved.review.run_ids[1];
 swapped.ref.resource='NODE-CI-ENT-POD-PAY';
 for(const data of [moved,swapped,sample(undefined,'f'.repeat(64))]){
  const h=harness(async()=>data.response);
  await h.read(data.review);assert.equal(h.result(),'');assert.match(h.$('ai-decision-state').textContent,/unverified/);
 }
});
function deferred(){let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};}
for(const event of ['clearclick','ai-telemetry-runsinput','pagehide']){
 test('discard pending digest on '+event,async()=>{
  const data=sample(),gate=deferred(),started=deferred();
  const h=harness(async()=>data.response,{digest(...args){started.resolve();return gate.promise.then(()=>crypto.webcrypto.subtle.digest(...args));}});
  const read=h.read(data.review);await started.promise;h.events[event]();gate.resolve();await read;
  assert.equal(h.result(),'');assert.match(h.$('ai-decision-state').textContent,/No review selected/);
 });
}
for(const status of [401,403])test('clear selection on HTTP '+status,async()=>{
 const data=sample();let response=data.response;
 const h=harness(async()=>response);await h.read(data.review);assert.match(h.result(),/SRE-K8S/);
 h.$('ai-decision-list').textContent='selected';response={status,ok:false};await h.read(data.review);
 assert.equal(h.result(),'');assert.equal(h.$('ai-decision-list').textContent,'');assert.match(h.$('ai-telemetry-state').textContent,/Access refused/);
});
