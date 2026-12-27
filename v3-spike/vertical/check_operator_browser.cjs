const { chromium } = require('playwright');
const assert = require('node:assert/strict');

function fixture(letter) {
  const run_id = 'RUN-' + letter.repeat(16);
  const incident_id = 'INC-CI-INGEST-' + letter.toLowerCase().repeat(32);
  const run = { run_id, incident_id, mode: 'DEMO', status: 'RUNNING' };
  const evidence = [{ evidence_id: 'EVD-' + letter.repeat(16), payload_hash: letter.toLowerCase().repeat(64) }];
  const safety = { production_authorized: false, tenant_acl_qualified: false, policy: 'DENY', rca: 'UNKNOWN' };
  return {
    binding: 'VERIFIED_DYNAMIC_LAB_NODE', production_authorized: false,
    core: { classification: 'SYNTHETIC_CANONICAL_RUN', ...safety, run },
    context: { classification: 'SYNTHETIC_LAB_CONTEXT', ...safety, run_id, evidence,
      affected: [{ node_id: 'NODE-CI-' + letter, depth: 0 }] },
    copilot: {
      classification: 'SYNTHETIC_COPILOT_CONTEXT', run_id, incident_id, confidence: null,
      operational_decision: 'DENY', production_authorized: false, sources: evidence, answer: 'Observation ' + letter,
      analysis: { classification: 'SYNTHETIC_RULE_BASED_ANALYST', root_cause: 'UNKNOWN',
        confidence: null, evidence_ids: [evidence[0].evidence_id], hypothesis: 'Hypothesis ' + letter },
      criticism: { classification: 'SYNTHETIC_RULE_BASED_CRITIC', causality_established: false,
        operational_decision: 'DENY', production_authorized: false, evidence_supported: true }
    }
  };
}

async function check(page) {
  const a = fixture('A'), b = fixture('B');
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/api/v1/incident-catalog', route => route.fulfill({ json: {
    classification: 'SYNTHETIC_GAMMA_INCIDENT_CATALOG', bounded: true, limit: 50, truncated: false,
    production_authorized: false, tenant_acl_qualified: false, operational_decision: 'DENY',
    items: [a, b].map(data => ({ ...data.core.run, severity: 'P1', created_at: '2026-01-01T10:00:00Z' }))
  } }));
  await page.goto('http://127.0.0.1:8765/operator.html');
  // A fulfilled HTTP route alone does not mean the UI has consumed its body.
  await page.evaluate(() => {
    window.consumed = [];
    const json = Response.prototype.json;
    Response.prototype.json = async function (...args) {
      const body = await json.apply(this, args);
      const id = this.headers.get('x-test-response');
      if (id) requestAnimationFrame(() => window.consumed.push(id));
      return body;
    };
  });

  let sequence = 0;
  async function hold(data, trigger) {
    const id = String(++sequence);
    const url = 'http://127.0.0.1:8765/api/v1/incident-context/dynamic?run_id=' + data.core.run.run_id;
    const pending = Promise.withResolvers();
    await page.route(url, route => pending.resolve(route), { times: 1 });
    await trigger();
    const timer = setTimeout(() => pending.reject(Error('Missing request ' + url)), 5000);
    const route = await pending.promise.finally(() => clearTimeout(timer));
    assert.equal(route.request().method(), 'GET');
    return async () => {
      await route.fulfill({ json: data, headers: { 'x-test-response': id } });
      await page.waitForFunction(key => window.consumed.includes(key), id, { timeout: 5000 });
    };
  }

  const open = data => hold(data, () => page.getByRole('button', { name: 'Select ' + data.core.run.run_id, exact: true }).click());
  const core = data => hold(data, () => page.locator('#load-core').click());
  const read = id => page.locator('#' + id).textContent();
  async function verify(data) {
    const { run_id, incident_id } = data.core.run;
    const { evidence_id, payload_hash } = data.context.evidence[0];
    assert.equal(await read('overview-identity'), run_id + ' · ' + incident_id);
    assert.equal(await read('overview-evidence'), evidence_id + ' · ' + payload_hash);
    assert.ok((await read('context-result')).includes(incident_id + '\n' + run_id));
    assert.ok((await read('core-result')).includes(run_id + '\n' + incident_id));
  }

  // First prove that the exact A responses are accepted while A is active.
  await page.locator('#overview-persisted-refresh').click();
  const showA = await open(a);
  await showA();
  const showCoreA = await core(a);
  await showCoreA();
  await verify(a);

  // Isolate selection invalidation before any new request can supersede A.
  const lateContext = await hold(a, () => page.locator('#load-dynamic-context').click());
  const lateCore = await core(a);
  await page.evaluate(run => selectDynamicRun(run.run_id, run.incident_id), b.core.run);
  await lateContext();
  await lateCore();
  for (const id of ['context-result', 'core-result']) {
    assert.equal(await read(id), 'UNKNOWN / DENY — selection changed');
  }
  assert.equal(await read('overview-identity'), '');
  assert.equal(await read('overview-evidence'), '');

  // Switch through the actual queue and deliver the first read after B is displayed.
  const showB = await open(b);
  await showB();
  const oldA = await open(a);
  const latestB = await open(b);
  await latestB();
  const showCoreB = await core(b);
  await showCoreB();
  await verify(b);
  await oldA();
  await verify(b);

  const mismatch = fixture('B');
  mismatch.core.run.incident_id = a.core.run.incident_id;
  const wrongCore = await core(mismatch);
  await wrongCore();
  assert.equal(await read('core-result'), 'UNKNOWN / DENY — Core unavailable or unverified');
  assert.deepEqual(errors, []);
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const [width, height] of [[1440, 900], [1600, 1000], [1920, 1080]]) {
      const page = await browser.newPage({ viewport: { width, height } });
      await check(page);
      await page.close();
      console.log('GAMMA_BROWSER_RUN_SWITCH_PASS', width, height);
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
