// Run beside operator.html and operator.css on the existing loopback CI server.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

// Local unit contract also runs when a browser is not available.
const fs=require('node:fs'),vm=require('node:vm');
const guideSource=fs.readFileSync(require('node:path').join(__dirname,'operator-guide.js'),'utf8');
const helper=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function guidedLatencyPair('),guideSource.indexOf('function renderGuidedBrief('))+'\n guidedLatencyPair');
const metric=(phase,value)=>({synthetic:true,kind:'metric',observation:{metric:'latency_ms',phase,value}});
for(const [rows,want] of [[[metric('baseline',40),metric('incident',160)],[40,160]],
 [[metric('baseline',0),metric('incident',160)],[0,160]],
 [[metric('incident',160),metric('baseline',40)],[40,160]],
 [[metric('baseline',40)],null],
 [[metric('baseline',40),metric('baseline',12),metric('incident',160)],null],
 [[metric('baseline',-1),metric('incident',160)],null],
 [[metric('baseline',NaN),metric('incident',160)],null],
 [[metric('baseline',0),metric('incident',0)],null],
 [[metric('baseline',40),{...metric('incident',160),synthetic:false}],null],
 [{scenario_id:'NAS'},null]])assert.equal(JSON.stringify(helper(rows)),JSON.stringify(want));
console.log('GUIDED_LATENCY_PAIR_PASS · 10 cases');
const html=fs.readFileSync(require('node:path').join(__dirname,'operator.html'),'utf8');
const evidenceMatch=vm.runInNewContext(html.slice(html.indexOf('function validString('),html.indexOf('function validString(')+html.slice(html.indexOf('function validString(')).indexOf('\n'))+'\n'+guideSource.slice(guideSource.indexOf('function sameEvidenceSet('),guideSource.indexOf('// Only the confirmed, synthetic launch inputs'))+'\n sameEvidenceSet');
const ea={evidence_id:'A',payload_hash:'a'.repeat(64)},eb={evidence_id:'B',payload_hash:'b'.repeat(64)};
for(const [a,b,want] of [[[ea,eb],[eb,ea],true],[[ea],[ea],true],[[ea],[{...ea,payload_hash:'b'.repeat(64)}],false],
 [[ea],[{...ea,evidence_id:'B'}],false],[[ea,eb],[ea],false],[[ea],[ea,eb],false],
 [[ea,ea],[ea,ea],false],[[ea,eb],[ea,ea],false],[[],[],false],[null,[ea],false],
 [[ea],[{...ea,payload_hash:'invalid'}],false],[[ea],[{...ea,evidence_id:7}],false]])assert.equal(evidenceMatch(a,b),want);
console.log('GUIDED_EVIDENCE_BINDING_PASS · 12 cases');
const normalize=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function normalizeTwinImpact('),guideSource.indexOf('// Incident-linked typed Twin explorer.'))+'\n normalizeTwinImpact');
const n1={node_id:'NODE-CI-A',name:'A',type:'asset'},n2={node_id:'NODE-CI-B',name:'B',type:'application'};
const inventory={nodes:new Map([[n1.node_id,n1],[n2.node_id,n2]])};
assert.equal(JSON.stringify(normalize({assets:[n1],application_hosts:[n1],applications:[n2]},inventory)),
 JSON.stringify([{id:n1.node_id,name:'A',kinds:['assets','application_hosts']},{id:n2.node_id,name:'B',kinds:['applications']}]));
assert.equal(normalize({assets:[]},inventory).length,0);
for(const invalid of [{assets:[n1,n1]},{assets:[{...n1,name:'wrong'}]},{assets:[{...n1,type:'user'}]},
 {assets:[{...n1,node_id:'NODE-CI-FOREIGN'}]},{assets:null},null,[],{'':[n1]}])assert.throws(()=>normalize(invalid,inventory));
console.log('TWIN_IMPACT_NORMALIZATION_PASS · 10 cases');
const independent=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function independentRecoveryRefs('),guideSource.indexOf('// Embed the existing E17 controls'))+'\n independentRecoveryRefs');
const r1={evidence_id:'EVD-A'},r2={evidence_id:'EVD-B'},r3={evidence_id:'EVD-C'};
assert.equal(independent({original_evidence:[r1],comparison_evidence:[r2,r3]}),true);
assert.equal(independent({original_evidence:[r1,r2],comparison_evidence:[r3,r1]}),false);
assert.equal(independent({original_evidence:[r1],comparison_evidence:[{...r1,payload_hash:'changed'}]}),false);
console.log('E17_INDEPENDENT_REFS_PASS · 3 cases');
const checkAI=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function checkAdvisoryConsistency('),guideSource.indexOf('function renderOverviewAIcards('))+'\n checkAdvisoryConsistency');
const select={verdict:'SELECT_CANDIDATE',candidate_id:'C1',evidence_ids:['A'],reference_ids:[]};
const agree={...select,verdict:'AGREE_CANDIDATE'},challenge={...select,verdict:'CHALLENGE_CANDIDATE'};
const abstain={verdict:'ABSTAIN',candidate_id:null,evidence_ids:[],reference_ids:[]};
const ac={role:'ANALYST',status:'VALIDATED'},cc={role:'CRITIC',status:'VALIDATED'};
const review=(analyst,critic,state,invocations)=>({analyst,critic,state,invocations,reference_reviews:{...(analyst?{ANALYST:{}}:{}),...(critic?{CRITIC:{}}:{})}});
for(const v of [review(null,null,'UNKNOWN',[]),review(null,null,'UNKNOWN',[{...ac,status:'REJECTED'}]),review(abstain,null,'UNKNOWN',[ac]),review(select,null,'UNKNOWN',[ac,{...cc,status:'UNAVAILABLE_OR_INVALID'}]),review(select,abstain,'UNKNOWN',[ac,cc]),review(select,agree,'CANDIDATE_ONLY',[ac,cc]),review(select,agree,'DISPUTED',[ac,cc]),review(select,challenge,'DISPUTED',[ac,cc])])assert.doesNotThrow(()=>checkAI(v));
for(const v of [review(agree,challenge,'DISPUTED',[ac,cc]),review(select,select,'DISPUTED',[ac,cc]),review(select,{...agree,candidate_id:'C2'},'CANDIDATE_ONLY',[ac,cc]),review(select,{...agree,evidence_ids:['B']},'CANDIDATE_ONLY',[ac,cc]),review(select,challenge,'CANDIDATE_ONLY',[ac,cc]),review(select,null,'UNKNOWN',[]),review({...abstain,candidate_id:'C1'},null,'UNKNOWN',[ac]),review(null,null,'UNKNOWN',[ac]),review(select,agree,'UNKNOWN',[ac,cc]),review(abstain,abstain,'UNKNOWN',[ac,cc])])assert.throws(()=>checkAI(v));
console.log('AI_ADVISORY_CONSISTENCY_PASS · 18 cases');
const validAISelection=vm.runInNewContext('const assessmentRunId=v=>typeof v==="string"&&/^RUN-[A-F0-9]{16}$/.test(v);\n'+guideSource.slice(guideSource.indexOf('function validGuidedAISelection('),guideSource.indexOf('// Read the existing bounded catalogue'))+'\n validGuidedAISelection');
const activeAI='RUN-'+'A'.repeat(16),catalogAI=['B','C','D','E','F'].map(c=>'RUN-'+c.repeat(16));
const mapAI=new Map(catalogAI.map(run_id=>[run_id,{run_id}]));
for(const [active,chosen,map,want] of [[activeAI,[catalogAI[0]],mapAI,true],[activeAI,catalogAI.slice(0,4),mapAI,true],[activeAI,[],mapAI,false],[activeAI,catalogAI,mapAI,false],[activeAI,[catalogAI[0],catalogAI[0]],mapAI,false],[activeAI,[activeAI],new Map([[activeAI,{run_id:activeAI}]]),false],[activeAI,['RUN-'+'0'.repeat(16)],mapAI,false],['bad',[catalogAI[0]],mapAI,false],[activeAI,[catalogAI[0]],new Map([[catalogAI[0],{run_id:catalogAI[1]}]]),false]])assert.equal(validAISelection(active,chosen,map),want);
console.log('GUIDED_AI_SELECTION_PASS · 9 cases');
const summarizeNOC=vm.runInNewContext(html.slice(html.indexOf('function summarizeQueue('),html.indexOf('/* Present the same validated bounded catalogue'))+'\n summarizeQueue');
const nocRow=(severity,status)=>({severity,status});
for(const [rows,total,active,urgent] of [[[],0,0,0],[[nocRow('P1','RUNNING')],1,1,1],[[nocRow('P1','RESOLVED')],1,0,0],[[nocRow('P2','WAITING'),nocRow('P2','BLOCKED')],2,2,2],[[nocRow('P3','CREATED'),nocRow('UNKNOWN','RUNNING')],2,2,0],[[nocRow('P1','FAILED'),nocRow('P2','CANCELLED')],2,0,0],[[nocRow('P1','RUNNING'),nocRow('P2','RESOLVED'),nocRow('P4','BLOCKED')],3,2,1]]){
 const q=summarizeNOC(rows);assert.deepEqual([q.total,q.active,q.urgent],[total,active,urgent]);
 assert.equal(Object.values(q.severity).reduce((a,b)=>a+b,0),total);
 assert.equal(Object.values(q.status).reduce((a,b)=>a+b,0),total);
}
console.log('NOC_SNAPSHOT_PASS · 7 cases');
const recoveryStats=vm.runInNewContext(html.slice(html.indexOf('function recoveryBars('),html.indexOf('function renderRecoveryBars('))+'\n recoveryVisualStats');
const ms=(baseline_ms,incident_ms,recovery_ms,within_baseline_tolerance)=>({baseline_ms,incident_ms,recovery_ms,within_baseline_tolerance});
for(const [input,change,gap,relative,verdict] of [[ms(40,160,42,true),-118,2,-73.75,true],[ms(40,160,145,false),-15,105,-9.375,false],[ms(40,160,200,false),40,160,25,false],[ms(40,160,160,false),0,120,0,false],[ms(40,40,40,true),0,0,0,true],[ms(100,50,100,true),50,0,100,true],[ms(1,Number.MIN_VALUE,Number.MAX_VALUE,false),Number.MAX_VALUE,Number.MAX_VALUE,null,false]]){
 const q=recoveryStats(input);assert.deepEqual([q.change,q.baselineGap,q.relative,q.recovered],[change,gap,relative,verdict]);assert.equal(Math.max(...q.widths),100);
}
for(const input of [ms(0,160,42,true),ms(40,-1,42,false),ms(40,160,NaN,false)])assert.throws(()=>recoveryStats(input));
console.log('RECOVERY_VISUAL_STATS_PASS · 10 cases');
const shortestTwin=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function twinShortestPath('),guideSource.indexOf('// Incident-linked typed Twin explorer.'))+'\n twinShortestPath');
const pathEdge=(source_id,target_id,relation_type='depends_on')=>({source_id,target_id,relation_type});
const pathGraph={nodes:new Map(['A','B','C','D','X'].map(n=>[n,{}])),edges:[pathEdge('A','B'),pathEdge('C','B','uses'),pathEdge('C','D'),pathEdge('D','A')]};
assert.equal(shortestTwin(pathGraph,'A','D',1)[0].source,'D');
assert.deepEqual(JSON.parse(JSON.stringify(shortestTwin(pathGraph,'A','B',1))),[{from:'A',to:'B',source:'A',target:'B',relation:'depends_on'}]);
assert.equal(shortestTwin(pathGraph,'A','C',1),null);
assert.equal(shortestTwin(pathGraph,'A','C',2).length,2);
assert.equal(shortestTwin(pathGraph,'A','X',3),null);
assert.equal(shortestTwin(pathGraph,'A','A',1).length,0);
for(const args of [['A','Z',2],['Z','B',2],['A','B',0],['A','B',4]])assert.throws(()=>shortestTwin(pathGraph,...args));
console.log('TWIN_SHORTEST_PATH_PASS · 10 cases');
const facilitiesPath={nodes:new Map(['PDU','PSU','ESXI','PAY','UPS'].map(n=>[n,{}])),
 edges:[pathEdge('PSU','PDU','requires'),pathEdge('ESXI','PSU','requires'),pathEdge('PAY','ESXI','requires'),pathEdge('PDU','UPS','requires')]};
const affectedPath=shortestTwin(facilitiesPath,'PDU','PAY',3);
assert.deepEqual(JSON.parse(JSON.stringify(affectedPath.map(s=>[s.source,s.target,s.relation]))),
 [['PSU','PDU','requires'],['ESXI','PSU','requires'],['PAY','ESXI','requires']]);
assert.equal(shortestTwin(facilitiesPath,'PDU','PAY',2),null);
console.log('FACILITIES_DEPENDENCY_DIRECTION_PASS · 2 cases');
const routeFor=vm.runInNewContext(guideSource.slice(guideSource.indexOf('function twinShortestPath('),guideSource.indexOf('// Incident-linked typed Twin explorer.'))+'\n twinRoute');
const shared={nodes:new Map([...facilitiesPath.nodes,['INFRA',{}],['CACHE',{}],['CRM',{}]]),
 edges:[...facilitiesPath.edges,pathEdge('INFRA','PDU','contains'),pathEdge('INFRA','CACHE','contains'),
        pathEdge('PAY','CACHE','requires'),pathEdge('CRM','CACHE','requires')]};
for(const edges of [shared.edges,[...shared.edges].reverse()]){
 const graph={...shared,edges};
 const reverse=routeFor(graph,'PDU','PAY',3);
 assert.equal(reverse.kind,'dependent');
 assert.deepEqual(Array.from(reverse.steps,s=>s.to),['PSU','ESXI','PAY']);
 assert.equal(routeFor(graph,'PAY','PDU',3).kind,'requires');
 assert.equal(routeFor(graph,'PDU','CRM',3).kind,'neighbor');
 assert.equal(routeFor(graph,'PAY','CRM',2).kind,'neighbor');
 assert.equal(routeFor(graph,'PDU','PAY',2).steps,null);
}
console.log('TWIN_DEPENDENCY_OR_NEIGHBOR_PASS · 12 assertions');

if(process.argv.includes('--unit-only'))process.exit(0);

const run_id = 'RUN-ABCDEF0123456789';
const incident_id = 'INC-CI-INGEST-' + 'a'.repeat(32);
const comparison_id = 'RUN-0123456789ABCDEF';
const otherComparisons=['B','C','D','E'].map(c=>'RUN-'+c.repeat(16));
const safe = {production_authorized:false, tenant_acl_qualified:false, policy:'DENY', rca:'UNKNOWN'};
const core = {...safe, classification:'SYNTHETIC_CANONICAL_RUN', run:{run_id,incident_id,mode:'DEMO',status:'RUNNING'}};
function context(evidence) {
  const affected = ['APP','DB','NAS'].map((node,i)=>({node_id:'NODE-CI-'+node,depth:i}));
  return {
    binding:'VERIFIED_DYNAMIC_LAB_NODE',production_authorized:false,core,
    context:{classification:'SYNTHETIC_LAB_CONTEXT',...safe,run_id,evidence,affected},
    copilot:{
      classification:'SYNTHETIC_COPILOT_CONTEXT',run_id,incident_id,confidence:null,
      operational_decision:'DENY',production_authorized:false,sources:evidence,answer:'Latence',
      analysis:{classification:'SYNTHETIC_RULE_BASED_ANALYST',root_cause:'UNKNOWN',
        confidence:null,evidence_ids:evidence.map(x=>x.evidence_id),hypothesis:'LATENCY_REGRESSION_OBSERVED'},
      criticism:{classification:'SYNTHETIC_RULE_BASED_CRITIC',causality_established:false,
        operational_decision:'DENY',production_authorized:false,evidence_supported:true}
    }
  };
}
function discovery() {
  const safety = {action_authorized:false,production_authorized:false,operational_decision:'DENY'};
  const items = Array.from({length:43},(_,i)=>({...safety,incident_type:'FAULT_'+i,
    domain:'Storage',asset_type:'NAS',signal:'latency',maturity:'LAB',candidate:null}));
  const links = items.map(({incident_type},i)=>({...safety,incident_type,scenario_id:'NAS_'+i,
    classification:'MODEL_GENERATED',relationship:'RELATED_NOT_EQUIVALENT'}));
  return {schema:'enterprise-discovery/v1',inventory_authority:false,items,
    scenario_links_by_campaign:{ENTERPRISE_DATACENTER_V3:links.slice(0,27),ENTERPRISE_EXPANDED_V2:links.slice(27)},
    datacenter_scenarios:{version:'ENTERPRISE_DATACENTER_V3',inventory_authority:false,
      items:links.slice(0,27).map((l,i)=>({...l,asset_type:'nas',metric:'latency',asset_id:'NODE-CI-NAS-'+i,
        related_incident_type:l.incident_type,measurement_performed:false,worker_submission:null}))}};
}
async function check(page,width) {
  const writes=[],errors=[];
  let evidence,wrong=false,fail=false,invalidImpact='none',evidenceFault='none',recoveryFault='none';
  const recoveryReads=[];
  let aiFault=false,lastReview,catalogueFault=false,catalogueEmpty=false,catalogueTruncated=false;
  page.setDefaultTimeout(5000);
  page.on('pageerror',err=>errors.push(err.message));
  await page.route('**/api/v1/**',async route=>{
    const req=route.request(), url=new URL(req.url());
    if(req.method()!=='GET')writes.push(url.pathname);
    if(url.pathname==='/api/v1/incident-catalog'){
      const items=[run_id,comparison_id,...otherComparisons].map((id,i)=>({run_id:id,incident_id:'INC-CI-INGEST-'+String(i+1).repeat(32),mode:'DEMO',status:['RUNNING','WAITING','BLOCKED','RESOLVED','FAILED','CANCELLED'][i],severity:['P1','P2','P2','P3','UNKNOWN','P4'][i],created_at:'2026-01-01T10:0'+i+':00Z'}));
      items[0].incident_id=incident_id;
      if(catalogueFault)items.push({...items[1]});
      return route.fulfill({json:{classification:'SYNTHETIC_GAMMA_INCIDENT_CATALOG',items:catalogueEmpty?[]:items,bounded:true,limit:50,truncated:catalogueTruncated,production_authorized:false,tenant_acl_qualified:false,operational_decision:'DENY'}});
    }
    if(url.pathname==='/api/v1/ai-runtime/status')return route.fulfill({json:{classification:'SYNTHETIC_GAMMA_AI_RUNTIME_STATUS_E27',enabled:true,production_authorized:false,operational_decision:'DENY'}});
    if(url.pathname==='/api/v1/enterprise-correlation/ai-review'){
      const ids=req.postDataJSON().run_ids.sort(),ref='REF-'+'d'.repeat(64),deny={production_authorized:false,operational_decision:'DENY',tenant_acl_qualified:false};
      const one={candidate_id:'CANDIDATE-1',evidence_ids:[evidence[0].evidence_id]};
      const call=role=>({role,status:'VALIDATED',model:'fixture-'+role.toLowerCase(),prompt_version:'E24_V1',latency_ms:25,provider_identity_attested:false,cost:null,ttft_ms:null,request_count:1,retry_count:0,request_bytes:128,usage_source:'provider_reported',prompt_tokens:10,completion_tokens:5,total_tokens:15});
      lastReview={...deny,classification:'SYNTHETIC_GAMMA_AI_RUNTIME_E27',review_id:'AI-'+'a'.repeat(32),receipt_sha256:'a'.repeat(64),run_ids:ids,
        assessment:{...deny,classification:'SYNTHETIC_RAG_ADVISORY_E24',root_cause:'UNKNOWN',confidence:null,causality_established:false,model_independence_attested:false,context_sha256:'b'.repeat(64),rag_sha256:'c'.repeat(64),state:'DISPUTED',invocations:[call('ANALYST'),call('CRITIC')],analyst:{...one,verdict:'SELECT_CANDIDATE',reference_ids:[ref]},critic:{...one,verdict:aiFault?'SELECT_CANDIDATE':'CHALLENGE_CANDIDATE',reference_ids:[]},reference_reviews:{ANALYST:{[ref]:'APPLICABLE_CHECK'},CRITIC:{[ref]:'NOT_APPLICABLE'}}}};
      return route.fulfill({json:lastReview});
    }
    if(url.pathname==='/api/v1/ai-telemetry')return route.fulfill({json:{classification:'SYNTHETIC_GAMMA_AI_TELEMETRY_E26',production_authorized:false,operational_decision:'DENY',tenant_acl_qualified:false,run_ids:lastReview.run_ids,reviews:[{review_id:lastReview.review_id,receipt_sha256:lastReview.receipt_sha256,context_sha256:lastReview.assessment.context_sha256,state:lastReview.assessment.state,run_ids:lastReview.run_ids}]}});
    if(url.pathname==='/api/v1/enterprise-discovery')return route.fulfill({json:discovery()});
    if(url.pathname==='/api/v1/enterprise-inventory')return route.fulfill({json:{classification:'SYNTHETIC_ENTERPRISE_INVENTORY',production_authorized:false,operational_decision:'DENY',nodes:[{node_id:'NODE-CI-APP',type:'application',name:'Payments API'},{node_id:'NODE-CI-DB',type:'database',name:'Orders DB'},{node_id:'NODE-CI-CACHE',type:'cache',name:'Orders Cache'},{node_id:'NODE-CI-NET',type:'network',name:'Payments VLAN'}],edges:[{source_id:'NODE-CI-APP',target_id:'NODE-CI-DB',relation_type:'depends_on'},{source_id:'NODE-CI-DB',target_id:'NODE-CI-CACHE',relation_type:'uses'},{source_id:'NODE-CI-CACHE',target_id:'NODE-CI-NET',relation_type:'uses'}],incident_roots:['NODE-CI-APP','NODE-CI-DB']}});
    if(url.pathname==='/api/v1/enterprise-impact'){
      const root=url.searchParams.get('root');
      const potential_exposure=root==='NODE-CI-DB'
        ?{downstream:[{node_id:'NODE-CI-CACHE',name:'Orders Cache'}],network:[{node_id:'NODE-CI-NET',name:'Payments VLAN'}]}
        :{downstream:[{node_id:'NODE-CI-DB',name:'Orders DB'},{node_id:'NODE-CI-CACHE',name:'Orders Cache'}],network:[{node_id:'NODE-CI-NET',name:'Payments VLAN'}],application_hosts:[{node_id:'NODE-CI-DB',name:'Orders DB'}]};
      const responseImpact=invalidImpact==='shape'?{...potential_exposure,downstream:null}:potential_exposure;
      return route.fulfill({json:{root,classification:invalidImpact==='classification'?'UNVERIFIED':'SYNTHETIC_TOPOLOGICAL_IMPACT',production_authorized:false,operational_decision:'DENY',observed_outage_established:false,exposure_semantics:'Potential exposure only',potential_exposure:responseImpact}});
    }
    if(url.pathname==='/api/v1/ingest/create'){
      if(fail)return route.fulfill({status:503});
      const rows=req.postDataJSON();
      evidence=Array.from({length:rows.length||4},(_,i)=>({
        evidence_id:'EVD-'+String(i+1).repeat(16),payload_hash:String(i+1).repeat(64)}));
      if(evidenceFault==='duplicate')evidence[1]={...evidence[0]};
      return route.fulfill({json:{production_authorized:false,core,stored_evidence:evidence}});
    }
    if(url.pathname==='/api/v1/e17/recovery'){
      const original=url.searchParams.get('original_run_id'),comparison=url.searchParams.get('comparison_run_id');
      recoveryReads.push([original,comparison]);
      const deny={production_authorized:false,operational_decision:'DENY'},hash='a'.repeat(64),receipt='ACT-'+'b'.repeat(32);
      const original_evidence=structuredClone(evidence);
      const comparison_evidence=[{evidence_id:'EVD-'+'F'.repeat(16),payload_hash:'f'.repeat(64)}];
      if(recoveryFault==='overlap')comparison_evidence[0]={...original_evidence[0]};
      const recovered=recoveryFault!=='not-recovered';
      return route.fulfill({json:{...deny,classification:'SYNTHETIC_GAMMA_E17_VERIFIED_READBACK',tenant_acl_qualified:false,core_business_stages_qualified:false,
        worker:{...deny,classification:'V3_E17_WORKER_RECEIPT_READBACK',run_id:original,core_business_stages_qualified:false,activities_completed:1,history_events:5,action_receipt_sha256:hash,
          action_receipt:{...deny,classification:'SYNTHETIC_LAB_ACTION_RECEIPT',status:'SIMULATED',executed_on_host:false,receipt_id:receipt,completed_at:'2026-01-01T10:00:00Z',
            binding:{run_id:original,workflow_id:original,context_sha256:hash,receipt_sha256:hash,lab_action:{action:'RESET_LAB_HTTP_DELAY',resource:'NODE-CI-ROOT'}}}},
        verification:{...deny,classification:'SYNTHETIC_LAB_VERIFY',original_run_id:original,comparison_run_id:comparison,action_receipt_id:receipt,action_receipt_sha256:hash,
          causality_established:false,status:recovered?'RECOVERED':'NOT_RECOVERED',original_evidence,comparison_evidence,
          measurements:{...deny,classification:'MEASURED_LAB_RECOVERY_COMPARISON',causality_established:false,baseline_ms:40,incident_ms:160,recovery_ms:recovered?42:145,within_baseline_tolerance:recovered}}}});
    }
    if(url.pathname==='/api/v1/incident-context/dynamic'&&url.searchParams.get('run_id')===run_id){
      const refs=structuredClone(evidence);
      if(evidenceFault==='altered')refs[0].payload_hash='f'.repeat(64);
      if(evidenceFault==='missing')refs.pop();
      if(evidenceFault==='reverse')refs.reverse();
      const body=structuredClone(context(refs));
      if(url.searchParams.get('decision')==='simulate')body.simulation={production_authorized:false,executed_on_host:false,operational_decision:'DENY',policy_decision:'HUMAN_APPROVAL'};
      if(wrong)body.core.run.incident_id=body.copilot.incident_id='INC-CI-INGEST-'+'b'.repeat(32);
      return route.fulfill({json:body});
    }
    return route.fulfill({status:404});
  });
  const click=id=>page.locator('#'+id).click();
  const fit=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
  async function stage(n,variant='payment') {
    await page.locator('#operator-overview[data-stage="'+n+'"]').waitFor();
    assert.equal(await page.locator('.gamma-journey [aria-current=step]').getAttribute('data-ux'),String(n));
    await fit();
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-'+variant+'-'+n+'.png'});
  }
  await page.goto('http://127.0.0.1:8765/operator.html');
  await fit();
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-0.png'});
  const queue=page.locator('#queue-view'),values=()=>queue.locator('.gamma-queue-kpi strong').allTextContents();
  assert.deepEqual(await values(),['—','—','—','—']);
  catalogueEmpty=true;
  await click('overview-persisted-refresh');
  await page.waitForFunction(()=>document.querySelector('#queue-view .gamma-queue-note').textContent.includes('0 sur 0'));
  assert.deepEqual(await values(),['0','0','0','0']);
  catalogueEmpty=false;catalogueFault=true;
  await click('overview-persisted-refresh');
  await page.waitForFunction(()=>document.querySelector('#overview-persisted-status').textContent.includes('unavailable or unverified'));
  assert.deepEqual(await values(),['—','—','—','—']);
  catalogueFault=false;catalogueTruncated=true;
  await click('overview-persisted-refresh');
  await page.waitForFunction(()=>document.querySelector('#queue-view .gamma-queue-note').textContent.includes('Fenêtre tronquée'));
  assert.deepEqual(await values(),['6','3','2','1']);
  assert.equal(await queue.locator('tbody tr').count(),6);
  assert.equal(await queue.locator('.gx-noc-bar').count(),2);
  assert.equal(await queue.locator('.gx-noc-urgent').count(),1);
  const filter=(key,code)=>queue.locator('button[data-filter="'+key+'"][data-code="'+code+'"]');
  await filter('severity','P2').click();
  assert.equal(await queue.locator('tbody tr').count(),2);
  assert.equal(await filter('severity','P2').getAttribute('aria-pressed'),'true');
  await filter('status','WAITING').click();
  assert.equal(await queue.locator('tbody tr').count(),1);
  assert.match(await queue.locator('tbody tr').innerText(),/WAITING/);
  assert.deepEqual(await values(),['6','3','2','1']);
  await filter('status','WAITING').click();await filter('severity','P2').click();
  assert.equal(await queue.locator('tbody tr').count(),6);
  assert.equal(await filter('severity','P2').getAttribute('aria-pressed'),'false');
  assert.deepEqual(writes,[]);
  await fit();
  if(process.env.GAMMA_SCREENSHOTS)await queue.screenshot({path:'guided-'+width+'-noc.png'});
  catalogueTruncated=false;
  await click('overview-create');
  await stage(1);
  assert.ok(await page.locator('#gx-brief').isVisible());
  assert.match(await page.locator('#gx-brief').innerText(),/Paiement ralenti/);
  const review=page.locator('#gx-run-review');
  await review.locator('summary').click();
  assert.match(await review.innerText(),/Paiement ralenti/);
  assert.match(await review.locator('tr[data-status="MATCH"]').filter({hasText:'Générateur'}).innerText(),/4 preuves Core/);
  assert.equal(await review.locator('tr[data-status="MISMATCH"]').count(),0);
  await review.locator('summary').click();
  assert.match(await page.locator('#gx-brief').innerText(),/4× la référence/);
  assert.deepEqual(await page.locator('.gx-latency-fill').evaluateAll(nodes=>nodes.map(n=>n.style.width)),['25%','100%']);
  assert.match(await page.locator('#gx-brief').innerText(),/Rétablissement non vérifié/);
  assert.match(await page.locator('#gx-brief').innerText(),/Policy DENY/);
  assert.match(await page.locator('#gx-brief').innerText(),/références de preuve concordantes/);
  assert.doesNotMatch(await page.locator('#gx-brief').innerText(),/démo|synthétique|simulé/i);
  await page.locator('#gx-brief .gx-brief-evidence').click();
  assert.equal(await page.evaluate(()=>document.activeElement.id),'overview-evidence');
  assert.equal(await page.locator('#overview-evidence li').count(),4);
  if(process.env.GAMMA_SCREENSHOTS)await page.locator('#gx-brief').screenshot({path:'guided-'+width+'-incident-brief.png'});
  await click('gx-next');await stage(2);assert.ok(await page.locator('#gx-brief').isHidden());
  await click('gx-prev');await stage(1);assert.ok(await page.locator('#gx-brief').isVisible());
  assert.ok(await page.locator('#gx-ai-review').isDisabled());
  const identityBeforeAI=await page.locator('#overview-identity').textContent();
  catalogueFault=true;
  await click('gx-ai-catalog');
  await page.waitForFunction(()=>document.querySelector('#gx-ai-catalog-status').textContent.includes('non vérifié'));
  assert.ok(await page.locator('#gx-ai-choice').isDisabled());
  assert.equal(await page.locator('#overview-identity').textContent(),identityBeforeAI);
  catalogueFault=false;
  await click('gx-ai-catalog');
  await page.waitForFunction(()=>document.querySelector('#gx-ai-catalog-status').textContent.includes('5 incidents distincts'));
  assert.equal(await page.locator('#gx-ai-choice option').count(),6);
  assert.equal(await page.locator('#gx-ai-choice option[value="'+run_id+'"]').count(),0);
  assert.equal(await page.locator('#overview-identity').textContent(),identityBeforeAI);
  for(const id of [comparison_id,...otherComparisons.slice(0,3)])await page.locator('#gx-ai-choice').selectOption(id);
  assert.equal(await page.locator('#gx-ai-selected li').count(),4);
  assert.ok(await page.locator('#gx-ai-choice').isDisabled());
  for(const id of otherComparisons.slice(0,3))await page.getByRole('button',{name:'Retirer '+id}).click();
  assert.equal(await page.locator('#gx-ai-selected li').count(),1);
  assert.equal(await page.locator('#gx-ai-choice option[value="'+comparison_id+'"]').count(),0);
  assert.deepEqual(writes,['/api/v1/ingest/create']);
  await page.waitForFunction(()=>!document.querySelector('#gx-ai-review').disabled);
  if(process.env.GAMMA_SCREENSHOTS)await page.locator('#gx-ai-launch').screenshot({path:'guided-'+width+'-ai-selection.png'});
  await click('gx-ai-review');
  await page.locator('#overview-ai-cards .gx-ai-verdict[data-state="DISPUTED"]').waitFor();
  assert.match(await page.locator('#overview-ai-cards').innerText(),/Hypothèse contestée/);
  assert.match(await page.locator('#overview-ai-cards').innerText(),/fixture-analyst/);
  assert.match(await page.locator('#overview-ai-cards').innerText(),/fixture-critic/);
  assert.match(await page.locator('#overview-ai-cards').innerText(),/1 preuve citée en commun/);
  await page.locator('.gx-ai-role[data-role="ANALYST"] summary').click();
  assert.match(await page.locator('.gx-ai-role[data-role="ANALYST"]').innerText(),/Contrôle pertinent/);
  await page.locator('.gx-ai-role[data-role="CRITIC"] summary').click();
  assert.match(await page.locator('.gx-ai-role[data-role="CRITIC"]').innerText(),/Non applicable/);
  await fit();
  if(process.env.GAMMA_SCREENSHOTS)await page.locator('#overview-ai-cards').screenshot({path:'guided-'+width+'-ai-review.png'});
  await page.getByRole('button',{name:'Retirer '+comparison_id}).click();
  assert.ok(await page.locator('#overview-ai-cards').isHidden());
  assert.ok(await page.locator('#gx-ai-review').isDisabled());
  await page.locator('#gx-ai-choice').selectOption(comparison_id);
  aiFault=true;
  await click('gx-ai-review');
  await page.waitForFunction(()=>document.querySelector('#gx-ai-status').textContent.includes('review or receipt unavailable'));
  assert.ok(await page.locator('#overview-ai-cards').isHidden());
  aiFault=false;
  await click('gx-relations-load');
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('1 typed relationships · depth 1'));
  assert.match(await page.locator('#gx-relations-view').innerText(),/depends_on/);
  assert.equal(await page.locator('#gx-relations-diagram [role="listitem"]').count(),1);
  assert.equal(await page.locator('#gx-relations-diagram svg').count(),1);
  assert.match(await page.locator('#gx-relations-view').innerText(),/Actif sélectionné/);
  assert.match(await page.locator('#gx-relations-status').innerText(),/DENY/);
  await page.locator('#gx-relations-depth').selectOption('2');
  assert.equal(await page.locator('#gx-relations-diagram [role="listitem"]').count(),2);
  assert.match(await page.locator('#gx-relations-status').innerText(),/depth 2/);
  assert.deepEqual(await page.locator('#gx-relations-layers span').allTextContents(),
    ['Applications','Données & stockage']);
  assert.ok(await page.locator('#gx-relations-diagram [data-twin-icon="application"]').count() > 0);
  assert.ok(await page.locator('#gx-relations-diagram [data-twin-icon="database"]').count() > 0);
  assert.ok(await page.locator('#gx-relations-diagram [data-twin-icon="cache"]').count() > 0);
  assert.deepEqual(await page.locator('#gx-relations-diagram h5').allTextContents(),[
    'Applications → Données & stockage','Données & stockage → Données & stockage']);
  assert.deepEqual((await page.locator('#gx-relations-diagram small').allTextContents()).filter(x=>/^Niveau [12]$/.test(x)),['Niveau 1','Niveau 2']);
  const twoHopText=await page.locator('#gx-relations-diagram').innerText();
  assert.ok(twoHopText.indexOf('Payments API')>=0&&twoHopText.indexOf('Orders Cache')>twoHopText.indexOf('Payments API'));
  await page.locator('#gx-relations-depth').selectOption('3');
  assert.equal(await page.locator('#gx-relations-diagram [role="listitem"]').count(),3);
  assert.deepEqual(await page.locator('#gx-relations-layers span').allTextContents(),
    ['Applications','Données & stockage','Network & sécurité']);
  assert.match(await page.locator('#gx-relations-status').innerText(),/depth 3/);
  assert.equal(await page.locator('#gx-relations-diagram [data-twin-icon]').count(),6);
  assert.ok(await page.locator('#gx-relations-diagram [data-twin-icon="network"]').count() > 0);
  assert.ok((await page.locator('#gx-relations-diagram h5').allTextContents())
    .includes('Données & stockage → Network & sécurité'));
  await page.locator('#gx-twin-target').selectOption('NODE-CI-NET');
  assert.equal(await page.locator('.gx-twin-path-steps li').count(),3);
  assert.equal(await page.locator('#gx-relations-diagram [data-path-edge="true"]').count(),3);
  assert.match(await page.locator('#gx-twin-path-result').innerText(),/parcours topologique, non causal/);
  await page.locator('#gx-twin-path-evidence summary').click();
  assert.equal(await page.locator('#gx-twin-path-evidence li').count(),4);
  assert.match(await page.locator('#gx-twin-path-evidence').innerText(),/Aucun lien individuel/);
  await page.getByRole('button',{name:'Voir le chemin vers Orders DB'}).first().click();
  assert.equal(await page.locator('.gx-twin-path-steps li').count(),1);
  assert.equal(await page.locator('#gx-relations-diagram [data-path-edge="true"]').count(),1);
  await page.locator('#gx-twin-target').selectOption('NODE-CI-NET');
  await fit();
  if(process.env.GAMMA_SCREENSHOTS)await page.locator('#gx-relations-view').screenshot({path:'guided-'+width+'-twin-path.png'});
  await page.locator('#gx-relations-depth').selectOption('1');
  assert.equal(await page.locator('#gx-twin-target option[value="NODE-CI-NET"]').count(),0);
  assert.equal(await page.locator('#gx-relations-diagram [data-path-edge="true"]').count(),0);
  await page.locator('#gx-relations-depth').selectOption('3');
  await page.locator('#gx-relations-root').selectOption('NODE-CI-DB');
  assert.equal(await page.locator('#inventory-root').inputValue(),'NODE-CI-DB');
  await click('gx-relations-show');
  await page.locator('#gx-twin-target').selectOption('NODE-CI-APP');
  assert.match(await page.locator('#gx-twin-path-result').innerText(),/relation parcourue en sens inverse/);
  assert.equal(await page.locator('#gx-relations-diagram [data-path-edge="true"]').count(),1);
  await page.locator('#gx-relations-root').selectOption('NODE-CI-APP');
  assert.equal(await page.locator('#inventory-root').inputValue(),'NODE-CI-APP');
  await click('gx-relations-show');
  assert.equal(await page.locator('#gx-relations-diagram [role="listitem"]').count(),3);
  await click('gx-relations-impact');
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('3 expositions potentielles'));
  assert.equal(await page.locator('#gx-relations-impact-summary li').count(),3);
  assert.ok(await page.locator('#gx-relations-diagram [data-potential-impact="true"]').count() >= 3);
  assert.match(await page.locator('#gx-relations-impact-summary').innerText(),/ne confirme ni panne observée ni causalité/);
  assert.deepEqual(await page.locator('.gx-impact-metrics strong').allTextContents(),['3','3','0']);
  assert.deepEqual(await page.locator('.gx-impact-bar strong').allTextContents(),['2','1','1']);
  await page.locator('.gx-impact-bar').filter({hasText:'Hôtes applicatifs'}).click();
  assert.equal(await page.locator('.gx-impact-list li').count(),1);
  assert.match(await page.locator('.gx-impact-list li').innerText(),/Orders DB/);
  assert.match(await page.locator('.gx-impact-list li').innerText(),/Dépendances · Hôtes applicatifs/);
  await page.locator('#gx-impact-filter').selectOption('');
  await page.locator('#gx-relations-depth').selectOption('1');
  assert.deepEqual(await page.locator('.gx-impact-metrics strong').allTextContents(),['3','1','2']);
  await page.locator('#gx-impact-visibility').selectOption('outside');
  assert.equal(await page.locator('.gx-impact-list li').count(),2);
  assert.match(await page.locator('.gx-impact-count').innerText(),/2 \/ 3/);
  if(process.env.GAMMA_SCREENSHOTS)await page.locator('#gx-relations-impact-summary').screenshot({path:'guided-'+width+'-impact-overlap.png'});
  await page.locator('#gx-relations-depth').selectOption('3');
  await fit();
  await page.locator('#gx-relations-root').selectOption('NODE-CI-DB');
  assert.equal(await page.locator('#inventory-root').inputValue(),'NODE-CI-DB');
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  const scopedImpact=page.waitForRequest(request=>
    request.url().includes('/api/v1/enterprise-impact?root=NODE-CI-DB'));
  await click('gx-relations-impact');
  await scopedImpact;
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('2 expositions potentielles'));
  assert.equal(await page.locator('#gx-relations-impact-summary li').count(),2);
  assert.deepEqual(await page.locator('#gx-relations-diagram [data-potential-impact="true"]').evaluateAll(
    nodes=>[...new Set(nodes.map(node=>node.dataset.twinNodeId))].sort()),
    ['NODE-CI-CACHE','NODE-CI-NET']);
  invalidImpact='shape';
  const malformedResponse=page.waitForResponse(response=>
    response.url().includes('/api/v1/enterprise-impact?root=NODE-CI-DB'));
  await click('gx-relations-impact');
  const malformed=await malformedResponse;
  assert.equal(malformed.status(),200);
  assert.equal((await malformed.json()).potential_exposure.downstream,null);
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('UNKNOWN / DENY'));
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  assert.equal(await page.locator('#gx-relations-diagram [data-potential-impact="true"]').count(),0);
  invalidImpact='none';
  await page.locator('#gx-relations-root').selectOption('NODE-CI-APP');
  await page.locator('#gx-relations-root').selectOption('NODE-CI-DB');
  const heldImpact=Promise.withResolvers();
  await page.route('**/api/v1/enterprise-impact*',route=>heldImpact.resolve(route),{times:1});
  const oldImpactResponse=page.waitForResponse(response=>
    response.url().includes('/api/v1/enterprise-impact?root=NODE-CI-DB'));
  await click('gx-relations-impact');
  const delayedImpactRoute=await heldImpact.promise;
  await page.locator('#gx-relations-root').selectOption('NODE-CI-APP');
  await delayedImpactRoute.fulfill({json:{root:'NODE-CI-DB',classification:'SYNTHETIC_TOPOLOGICAL_IMPACT',
    production_authorized:false,operational_decision:'DENY',observed_outage_established:false,
    exposure_semantics:'Potential exposure only',
    potential_exposure:{downstream:[{node_id:'NODE-CI-CACHE',name:'Orders Cache'}]}}});
  await oldImpactResponse;
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  assert.equal(await page.locator('#gx-relations-diagram [data-potential-impact="true"]').count(),0);
  assert.match(await page.locator('#gx-relations-status').innerText(),/Actif sélectionné/);
  await click('gx-relations-show');
  await click('gx-relations-load');
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('typed relationships · depth 3'));
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  assert.ok(await page.locator('#gx-relations-impact').isEnabled());
  assert.match(await page.locator('#gx-relations-status').innerText(),/DENY/);
  invalidImpact='classification';
  await click('gx-relations-impact');
  await page.waitForFunction(()=>document.querySelector('#gx-relations-status')?.textContent.includes('Impact indisponible ou non validé'));
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  assert.equal(await page.locator('#gx-relations-diagram [data-potential-impact="true"]').count(),0);
  assert.deepEqual(await page.locator('#gx-source span').allTextContents(),
    ['Référence 40 ms','Incident 160 ms','Signalement client','Alerte']);
  assert.equal(await page.locator('#overview-evidence-count').innerText(),'4');
  assert.deepEqual(await page.locator('#gx-tree strong').allTextContents(),['3 nœuds','1 nœud','2 nœuds']);
  for(const [i,id] of [[2,'overview-policy-request'],[3,'overview-verify-open'],[4,'overview-memory-read']]){
    await click('gx-next');
    await stage(i);
    assert.ok(await page.locator('#'+id).isVisible());
    if(i===2){
      await click('overview-policy-request');
      await page.waitForFunction(()=>document.querySelector('#overview-policy').textContent.startsWith('HUMAN_APPROVAL'));
      assert.match(await page.locator('#overview-policy').innerText(),/operational DENY/);
      assert.equal(await page.locator('#overview-hitl').innerText(),'UNKNOWN / DENY');
    }
    if(i===3){
      await click('overview-verify-open');
      assert.ok(await page.locator('#e17-recovery.gx-verify-embedded').isVisible());
      assert.equal(await page.locator('#e17-original').inputValue(),run_id);
      assert.equal(await page.locator('#e17-comparison').inputValue(),'');
      await page.locator('#e17-comparison').fill(run_id);
      await click('e17-read');
      await page.waitForFunction(()=>document.querySelector('#e17-state').textContent.includes('recovery not verified'));
      assert.equal(recoveryReads.length,0);
      await page.locator('#e17-comparison').fill(comparison_id);
      await click('e17-read');
      await page.waitForFunction(()=>document.querySelector('#e17-state').textContent.startsWith('RECOVERED'));
      assert.deepEqual(recoveryReads[0],[run_id,comparison_id]);
      assert.deepEqual(await page.locator('#e17-measures dd').allTextContents(),['40.000 ms','160.000 ms','42.000 ms']);
      assert.ok(await page.locator('#e17-chart').isVisible());
      assert.equal(await page.locator('.gx-recovery-summary').getAttribute('data-verdict'),'RECOVERED');
      assert.deepEqual(await page.locator('.gx-recovery-metrics strong').allTextContents(),['-118.000 ms','-73.8 %','+2.000 ms']);
      assert.deepEqual(await page.locator('.gx-recovery-fill').evaluateAll(nodes=>nodes.map(n=>n.style.width)),['25%','100%','26.25%']);
      assert.deepEqual(await page.locator('.gx-recovery-track').evaluateAll(nodes=>nodes.map(n=>n.style.getPropertyValue('--baseline'))),['25%','25%','25%']);
      assert.match(await page.locator('#e17-state').innerText(),/DENY/);
      if(process.env.GAMMA_SCREENSHOTS)await page.locator('#e17-recovery').screenshot({path:'guided-'+width+'-verification.png'});
      recoveryFault='overlap';
      await click('e17-read');
      await page.waitForFunction(()=>document.querySelector('#e17-state').textContent.includes('recovery not verified'));
      assert.ok(await page.locator('#e17-chart').isHidden());
      assert.equal(await page.locator('#e17-bars').textContent(),'');
      recoveryFault='not-recovered';
      await click('e17-read');
      await page.waitForFunction(()=>document.querySelector('#e17-state').textContent.startsWith('NOT_RECOVERED'));
      assert.equal(await page.locator('#e17-after').innerText(),'145.000 ms');
      assert.equal(await page.locator('.gx-recovery-summary').getAttribute('data-verdict'),'NOT_RECOVERED');
      assert.deepEqual(await page.locator('.gx-recovery-metrics strong').allTextContents(),['-15.000 ms','-9.4 %','+105.000 ms']);
      if(process.env.GAMMA_SCREENSHOTS)await page.locator('#e17-chart').screenshot({path:'guided-'+width+'-verification-not-recovered.png'});
      await click('gx-verify-return');
      assert.equal(await page.locator('#operator-overview #e17-recovery').count(),0);
      assert.equal(await page.evaluate(()=>document.activeElement.id),'overview-verify-open');
      await fit();
    }
  }
  await click('gx-next');
  await click('gx-latency');
  await stage(1,'latency');
  assert.equal(await page.locator('#e17-original').inputValue(),'');
  assert.ok(await page.locator('#e17-chart').isHidden());
  assert.equal(await page.locator('#overview-evidence-count').innerText(),'2');
  assert.match(await page.locator('#gx-brief').innerText(),/Pic de latence/);
  assert.match(await review.textContent(),/Pic de latence/);
  assert.doesNotMatch(await review.textContent(),/Paiement ralenti/);
  assert.deepEqual(await page.locator('#gx-brief dd').allTextContents(),['2','3']);
  await click('gx-all');
  assert.ok(await page.locator('#overview-policy-request').isVisible());
  await click('gx-catalog');
  await page.locator('#gx-model').selectOption('ENTERPRISE_DATACENTER_V3/NAS_1');
  const sent=page.waitForRequest('**/api/v1/ingest/create');
  await click('gx-start');
  assert.deepEqual((await sent).postDataJSON(),{campaign:'ENTERPRISE_DATACENTER_V3',scenario_id:'NAS_1',tick:1});
  await stage(1,'twin');
  assert.match(await page.locator('#gx-brief').innerText(),/NAS 1/);
  assert.equal(await page.locator('#gx-brief .gx-latency-chart').count(),0);
  await page.locator('header a[href="#operator-overview"]').click();
  wrong=true;
  await click('overview-create');
  await page.getByText(/Contexte non confirmé pour/).waitFor();
  assert.equal(await page.locator('#gx-tree').textContent(),'');
  assert.ok(await page.locator('#overview-content').isHidden());
  assert.ok(await page.locator('#gx-brief').isHidden());
  assert.equal(await page.locator('#gx-brief').textContent(),'');
  await page.waitForFunction(()=>document.querySelector('#gx-relations-root')?.disabled===true);
  assert.equal(await page.locator('#gx-relations-impact-summary').count(),0);
  assert.ok(await page.locator('#inventory-impact').isDisabled());
  assert.equal(core.run.incident_id,incident_id); // Fault injection must not mutate canonical fixture.
  wrong=false;
  // Even mutually consistent Core/Copilot refs are rejected if they differ from creation.
  for(const fault of ['altered','missing']){
    evidenceFault=fault;
    await click('overview-create');
    await page.getByText(/Contexte non confirmé pour/).waitFor();
    assert.ok(await page.locator('#overview-content').isHidden());
    assert.ok(await page.locator('#gx-brief').isHidden());
    assert.equal(await page.locator('#overview-evidence').textContent(),'');
    assert.ok(await page.locator('#dynamic-hitl-request').isDisabled());
  }
  evidenceFault='duplicate';
  await click('overview-create');
  await page.getByText(/Création non confirmée/).waitFor();
  assert.ok(await page.locator('#overview-content').isHidden());
  evidenceFault='reverse';
  await click('overview-create');
  await stage(1,'reordered');
  assert.match(await page.locator('#gx-brief').innerText(),/références de preuve concordantes/);
  await click('gx-prev'); // Return to the incident queue before launching another scenario.
  await page.locator('#gx-latency').waitFor({state:'visible'});
  // An inventory reply delayed across a dossier reset must not repopulate the guided Twin.
  const heldInventory=Promise.withResolvers();
  await page.route('**/api/v1/enterprise-inventory',route=>heldInventory.resolve(route),{times:1});
  await click('gx-relations-load');
  const delayedInventory=await heldInventory.promise;
  const heldCatalogue=Promise.withResolvers();
  await page.route('**/api/v1/incident-catalog',route=>heldCatalogue.resolve(route),{times:1});
  await page.evaluate(()=>document.querySelector('#gx-ai-catalog').click());
  const delayedCatalogue=await heldCatalogue.promise;
  await page.evaluate(()=>document.querySelector('#clear').click());
  await page.waitForFunction(()=>document.querySelector('#gx-relations-root').disabled);
  await delayedInventory.fallback();
  await delayedCatalogue.fallback();
  await page.waitForFunction(()=>!document.querySelector('#gx-relations-load').disabled);
  assert.ok(await page.locator('#gx-relations-root').isDisabled());
  assert.ok(await page.locator('#inventory-impact').isDisabled());
  assert.equal(await page.locator('#gx-relations-diagram').count(),0);
  assert.equal(await page.locator('#gx-ai-choice option').count(),1);
  assert.equal(await page.locator('#gx-ai-selected li').count(),0);
  assert.ok(await page.locator('#gx-ai-review').isDisabled());
  evidenceFault='none';
  fail=true;
  await click('gx-latency');
  await page.getByText(/Création non confirmée/).waitFor();
  assert.ok(await page.locator('#overview-create').isEnabled());
  // A pending ingestion must not re-open the old demo after a selection change.
  fail=false;
  const pending=Promise.withResolvers();
  await page.route('**/api/v1/ingest/create',route=>pending.resolve(route),{times:1});
  await click('overview-create');
  const held=await pending.promise;
  assert.ok(await page.locator('#gx-latency').isDisabled());
  await page.evaluate(()=>document.querySelector('#clear').click());
  await held.fallback();
  await page.waitForFunction(()=>!document.querySelector('#overview-create').disabled);
  assert.ok(await page.locator('#gx-guide').isHidden());
  assert.equal(await page.locator('#gx-source').textContent(),'');
  assert.ok(await page.locator('#gx-brief').isHidden());
  assert.equal(await page.locator('#gx-brief').textContent(),'');
  assert.deepEqual(writes,['/api/v1/ingest/create','/api/v1/enterprise-correlation/ai-review','/api/v1/ai-telemetry','/api/v1/enterprise-correlation/ai-review',...Array(9).fill('/api/v1/ingest/create')]);
  assert.deepEqual(errors,[]);
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
  try {
    for(const [width,height] of [[1440,900],[1600,1000],[1920,1080]]){
      const page=await browser.newPage({viewport:{width,height}});
      await check(page,width);
      await page.close();
      console.log('GAMMA_GUIDED_DEMO_PASS',width,height);
    }
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
