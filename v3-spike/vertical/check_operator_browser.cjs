const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
 const browser = await chromium.launch({headless:true});
 try {
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  await page.route('**/api/v1/incident-context/dynamic?run_id=*', async route => {
   // Hold the original Run response until after the selection has changed.
   await new Promise(resolve => setTimeout(resolve,250));
   const run = new URL(route.request().url()).searchParams.get('run_id');
   const incident = run.endsWith('A') ? 'INC-A' : 'INC-B';
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({
    binding:'VERIFIED_DYNAMIC_LAB_NODE',production_authorized:false,
    core:{classification:'SYNTHETIC_CANONICAL_RUN',production_authorized:false,
      tenant_acl_qualified:false,policy:'DENY',rca:'UNKNOWN',
      run:{run_id:run,incident_id:incident,mode:'DEMO',status:'OBSERVING'}},
    context:{classification:'SYNTHETIC_LAB_CONTEXT',run_id:run,production_authorized:false,
      tenant_acl_qualified:false,policy:'DENY',rca:'UNKNOWN',affected:[],evidence:[]}
   })});
  });
  await page.goto('http://127.0.0.1:8765/operator.html');
  await page.locator("header details > summary").first().click();
  const a='RUN-AAAAAAAAAAAAAAAA', b='RUN-BBBBBBBBBBBBBBBB';
  await page.evaluate(([run]) => selectDynamicRun(run,'INC-A'),[a]);
  await page.locator('#load-core').click();
  await page.evaluate(([run]) => selectDynamicRun(run,'INC-B'),[b]);
  await page.waitForTimeout(500);
  assert.match(await page.locator('#core-result').innerText(),/UNKNOWN \/ DENY — selection changed/);
  await page.locator('#load-core').click();
  await page.waitForFunction(() => document.querySelector('#core-result').textContent.includes('RUN-BBBBBBBBBBBBBBBB'));
  const core = await page.locator('#core-result').innerText();
  assert.ok(core.includes(b) && !core.includes(a),core);
  // Context read started on A must not overwrite B after a Run switch.
  await page.evaluate(([run]) => selectDynamicRun(run,'INC-A'),[a]);
  await page.evaluate(([run]) => { void loadContext(false,run); },[a]);
  await page.evaluate(([run]) => selectDynamicRun(run,'INC-B'),[b]);
  await page.waitForTimeout(500);
  assert.match(await page.locator('#context-result').innerText(),/UNKNOWN \/ DENY — selection changed/);
  // A scoped response with an incident inconsistent with the selected catalogue is denied.
  await page.evaluate(([run]) => selectDynamicRun(run,'INC-WRONG'),[b]);
  await page.locator('#load-core').click();
  await page.waitForFunction(() => document.querySelector('#core-result').textContent.includes('Core unavailable or unverified'));
  assert.match(await page.locator('#core-result').innerText(),/UNKNOWN \/ DENY/);
  // A delayed stored review must not repopulate the newly selected incident.
  const ia='INC-CI-INGEST-'+'a'.repeat(32), ib='INC-CI-INGEST-'+'b'.repeat(32);
  const review={review_id:'AI-'+'c'.repeat(32),receipt_sha256:'d'.repeat(64),run_ids:[a,b],
   roles:[{role:'ANALYST',verdict:'SELECT_CANDIDATE',model:'local'},
          {role:'CRITIC',verdict:'CHALLENGE_CANDIDATE',model:'primary'}],
   state:'DISPUTED',evidence_count:8,incident_evidence_ids:['EV-A1','EV-A2','EV-A3','EV-A4'],
   sre_reference:{run_id:a,reference_id:'SRE-K8S-TRIAGE-001',version:1,observed_evidence:false,
    resource:'NODE-CI-ENT-K8S-PAR',citation_id:'REF-'+'e'.repeat(64),sha256:'f'.repeat(64),
    model_reviews:{ANALYST:'APPLICABLE_CHECK',CRITIC:'UNCERTAIN'}}};
  let received,release,hold=false;
  const started=new Promise(resolve=>{received=resolve}),gate=new Promise(resolve=>{release=resolve});
  await page.route('**/api/v1/ai-stored-review?*',async route=>{
   const args=new URL(route.request().url()).searchParams;
   const run=args.get('run_id');
   if(hold&&run===a){received();await gate;}
   await route.fulfill({json:{classification:'GAMMA_LAB_STORED_REVIEW',run_id:run,
    incident_id:args.get('incident_id'),inference_performed:false,operational_decision:'DENY',
    production_authorized:false,review:run===a?review:null}});
  });
  const show=(run,incident)=>page.evaluate(async ([id,inc])=>{
   selectDynamicRun(id,inc);overviewIncident=inc;
   await showStoredReview(id,inc);
   return document.querySelector('#stored-review').textContent;
  },[run,incident]);
  const text=await show(a,ia);
  assert.match(text,/Hypothèse contestée/);
  assert.match(text,/Pertinence incertaine/);
  assert.match(text,/Preuves observées · EV-A1/);
  assert.match(text,/Référence documentaire · SRE-K8S-TRIAGE-001/);
  assert.doesNotMatch(text,/Vérification proposée/);
  review.sre_reference.model_reviews.CRITIC='APPLICABLE_CHECK';
  assert.match(await show(a,ia),/Vérification proposée/);
  for(const change of [{run_id:b},{observed_evidence:true},{citation_id:'invalid'}]){
   const original=review.sre_reference;
   review.sre_reference={...original,...change};
   assert.match(await show(a,ia),/non vérifié · DENY/);
   review.sre_reference=original;
  }
  hold=true;
  const pending=show(a,ia);
  await started;
  const empty=await show(b,ib);
  assert.match(empty,/Aucune revue enregistrée/);
  release();
  assert.equal(await pending,empty);
  console.log('GAMMA_STORED_SRE_PASS');
  console.log('GAMMA_BROWSER_RUN_SWITCH_PASS — Chromium, delayed HTTP response, scoped Core, stale context, incident mismatch');
 } finally { await browser.close(); }
})().catch(err => {console.error(err);process.exit(1);});
