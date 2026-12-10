/* Run with node --test tests/test_e17_decision_panel.cjs.
 * DOM and fetch are in-memory doubles. No application request is sent. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app/portal/e17_named_operator_app.py"), "utf8");
const script = source.match(/_DECISION_SCRIPT = r'''([\s\S]+?)'''/)[1];
const run = "RUN-AAAAAAAAAAAAAAAA";
const base = {run_id: run, operational_decision: "DENY", production_authorized: false};
const request = {...base, decision: "HUMAN_APPROVAL", request_id: "b".repeat(32)};
const admitted = {...base, decision: "SIMULATE_ONLY", receipt_id: "HITL-" + "c".repeat(32),
                  receipt_sha256: "d".repeat(64)};
const sent = {...base, state: "SUBMITTED", disposition: "ATTEMPTED",
              verification: "UNKNOWN", automatic_retry: false};

function mount(queue) {
  const handlers = {};
  const ids = ["request", "approve", "refuse", "submit"];
  const buttons = Object.fromEntries(ids.map(id => [id, {
    disabled: true, addEventListener: (type, f) => { assert.equal(type, "click"); handlers[id] = f; }
  }]));
  const status = {};
  const calls = [];
  vm.runInNewContext(script, {
    AbortSignal,
    document: {
      querySelector: id => id === "#decision-panel" ? {dataset: {run}} : status,
      getElementById: id => buttons[id],
    },
    fetch: async (route, args) => {
      assert.equal(args.method, "POST");
      assert.equal(args.mode, "same-origin");
      assert.equal(args.redirect, "error");
      calls.push([route.split("/").at(-1), JSON.parse(args.body)]);
      const item = queue.shift();
      if (item instanceof Error) throw item;
      return {ok: true, json: async () => item};
    },
  });
  return {calls, status, click: (id, isTrusted = true) => handlers[id]({isTrusted}),
          enabled: () => ids.filter(id => !buttons[id].disabled)};
}

test("no call on load, pending/approval/submission require distinct gestures", async () => {
  const p = mount([request, admitted, sent]);
  assert.deepEqual(p.enabled(), ["request"]);
  await p.click("request", false);
  await p.click("submit");
  assert.deepEqual(p.calls, []);
  await Promise.all([p.click("request"), p.click("request")]);
  assert.deepEqual(p.calls, [["request", {run_id: run}]]);
  assert.deepEqual(p.enabled(), ["approve", "refuse"]);
  await p.click("approve");
  assert.deepEqual(p.calls.at(-1), ["decide", {run_id: run, request_id: request.request_id, approved: true}]);
  assert.equal(p.calls.length, 2);
  assert.deepEqual(p.enabled(), ["submit"]);
  await Promise.all([p.click("submit"), p.click("submit")]);
  assert.deepEqual(p.calls.at(-1), ["submit", {run_id: run, receipt_id: admitted.receipt_id,
                                              receipt_sha256: admitted.receipt_sha256}]);
  assert.equal(p.calls.length, 3);
  assert.deepEqual(p.enabled(), []);
  assert.match(p.status.textContent, /Rétablissement non vérifié/);
});

test("refusal, foreign result and ambiguous reply close the panel with no retry", async () => {
  const p = mount([request, {...base, decision: "DENY"}]);
  await p.click("request");
  await p.click("refuse");
  await p.click("submit");
  assert.deepEqual(p.calls.map(c => c[0]), ["request", "decide"]);
  assert.equal(p.calls[1][1].approved, false);
  assert.deepEqual(p.enabled(), []);
  for (const second of [{...admitted, run_id: "RUN-BBBBBBBBBBBBBBBB"}, new Error("transport")]) {
    const q = mount([request, second]);
    await q.click("request");
    await q.click("approve");
    await q.click("submit");
    await q.click("approve");
    assert.equal(q.calls.length, 2);
    assert.deepEqual(q.enabled(), []);
  }
});
