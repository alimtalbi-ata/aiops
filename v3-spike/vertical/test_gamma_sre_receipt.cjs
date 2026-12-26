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
