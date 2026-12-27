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
  console.log('GAMMA_BROWSER_RUN_SWITCH_PASS — Chromium, delayed HTTP response, scoped Core, stale context, incident mismatch');
 } finally { await browser.close(); }
})().catch(err => {console.error(err);process.exit(1);});
