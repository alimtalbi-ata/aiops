"use strict";
// Replay with intercepted GETs only. Run alongside the pinned Twin and Copilot trees.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const { TWIN, COPILOT } = process.env;
const gamma = path.resolve(__dirname, "../vertical");
const { adaptEnterpriseGraph } = require(path.join(TWIN, "enterprise_twin_schema_adapter.cjs"));
const { validateTwinInventory, directTwinRelations } = require(path.join(TWIN, "twin_topology_contract.cjs"));
const tickets = require(path.join(COPILOT, "incidents.json"));
const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = process.argv[3];
const rows = Object.values(cases);
const edgeKey = e => JSON.stringify([e.source_id, e.target_id, e.relation_type]);
const catalog = [];
for (const [run, row] of Object.entries(cases)) {
  const { wire, enterprise, dynamic } = row;
  const { inventory } = adaptEnterpriseGraph(wire.graph, wire);
  assert.equal(enterprise.run_id, run);
  assert.equal(inventory.run_id, run);
  assert.equal(inventory.incident_id, enterprise.incident_id);
  assert.deepEqual(inventory.incident_roots, [enterprise.root]);
  assert.deepEqual(dynamic.copilot.sources, dynamic.context.evidence);
  const graph = validateTwinInventory(inventory);
  row.direct = directTwinRelations(graph, enterprise.root, 1).map(edgeKey).sort();
  assert.ok(row.direct.length);
  row.inventory = inventory;
  catalog.push({ ...dynamic.core.run, severity: "UNKNOWN", created_at: enterprise.timeline[0].occurred_at });
}
assert.equal(rows.length, 43);
assert.equal(new Set(rows.flatMap(r => r.dynamic.context.evidence.map(e => e.evidence_id))).size, 172);
console.log("TWIN_CMDB_INVENTORY_PASS", rows.length);
if (process.argv.includes("--unit-only")) process.exit(0);

async function operator(page) {
  let selected, foreign;
  const origin = "http://127.0.0.1:8765";
  await page.route(origin + "/**", route => {
    const url = new URL(route.request().url());
    const file = url.pathname.slice(1);
    if (["operator.html", "operator-guide.js", "operator.css"].includes(file))
      return route.fulfill({ path: path.join(gamma, file) });
    if (file === "api/v1/incident-catalog") return route.fulfill({ json: {
      classification: "SYNTHETIC_GAMMA_INCIDENT_CATALOG", items: catalog, limit: 50, truncated: false,
      bounded: true, production_authorized: false, tenant_acl_qualified: false, operational_decision: "DENY"
    } });
    const row = cases[url.searchParams.get("run_id")];
    if (file === "api/v1/incident-context/dynamic" && row) {
      selected = row;
      return route.fulfill({ json: row.dynamic });
    }
    if (file === "api/v1/enterprise-context" && row) return route.fulfill({ json: row.enterprise });
    if (file === "api/v1/enterprise-inventory" && selected)
      return route.fulfill({ json: foreign || selected.inventory });
    return route.fulfill({ status: 404, json: {} });
  });
  const locate = id => page.locator("#" + id);
  await page.goto(origin + "/operator.html");
  await locate("overview-persisted-refresh").click();
  await locate("overview-persisted-status").filter({ hasText: "43 persisted" }).waitFor();
  for (const [index, row] of rows.entries()) {
    const { run_id, incident_id, root, scenario_bindings } = row.enterprise;
    await locate("overview-persisted").selectOption(run_id);
    assert.equal(await locate("gx-twin-path").count(), 0, "previous path retained");
    await locate("overview-persisted-open").click();
    const modeled = locate("overview-modeled-scenario");
    await modeled.filter({ hasText: row.scenario }).waitFor();
    const fingerprint = locate("overview-modeled-hash");
    if (!await fingerprint.isVisible()) await modeled.locator("details > summary").click();
    await fingerprint.waitFor();
    assert.equal(await fingerprint.innerText(), scenario_bindings[0].binding_sha256);
    assert.equal(await locate("overview-identity").textContent(), run_id + " · " + incident_id);
    assert.match(await locate("overview-context-summary").textContent(), /UNKNOWN.*DENY/);
    await locate("gx-relations-load").click();
    await locate("gx-twin-target").waitFor();
    assert.equal(await locate("gx-relations-root").inputValue(), root);
    const actual = await page.locator("#gx-relations-diagram [data-edge-key]").evaluateAll(
      nodes => nodes.map(n => n.dataset.edgeKey).sort());
    assert.deepEqual(actual, row.direct);
    await page.locator("#gx-twin-path-evidence > summary").click();
    const proofs = await page.locator("#gx-twin-path-evidence li").allInnerTexts();
    assert.deepEqual(proofs.sort(), row.dynamic.context.evidence.map(
      e => e.evidence_id + " · SHA-256 " + e.payload_hash).sort());
    // Export only paths actually offered by GAMMA and highlighted in the graph.
    // The pinned catalogs have at most one reachable application per root.
    const buttons = page.locator("#gx-twin-apps button");
    const count = await buttons.count();
    assert.ok(count <= 1);
    row.path = [];
    if (count) {
      await buttons.first().click();
      const target = await locate("gx-twin-target").inputValue();
      const edges = await page.locator("[data-path-edge=true]").evaluateAll(
        nodes => nodes.map(n => JSON.parse(n.dataset.edgeKey)));
      assert.ok(edges.length > 0 && edges.length <= 3);
      assert.equal(await page.locator("#gx-twin-path-result p").getAttribute("data-route-kind"), "dependent");
      row.path.push(target);
      while (edges.length) {
        const index = edges.findIndex(([from]) => from === row.path.at(-1));
        assert.ok(index >= 0);
        const [[from, to, type]] = edges.splice(index, 1);
        assert.ok(["requires", "depends", "depends_on"].includes(type));
        assert.ok(row.inventory.edges.some(e => e.source_id === from && e.target_id === to && e.relation_type === type));
        assert.ok(!row.path.includes(to));
        row.path.push(to);
      }
      assert.equal(row.path.at(-1), root);
    }
    if (row.scenario === "PDU_OUTLET_FAILURE") {
      assert.equal(await locate("gx-relations-depth").inputValue(), "3");
      assert.equal(await locate("gx-twin-target").inputValue(), "NODE-CI-ENT-APP-PAY");
      assert.equal(await page.locator("#gx-twin-path-result p").getAttribute("data-route-kind"), "dependent");
      const marked = await page.locator("[data-path-edge=true]").evaluateAll(
        nodes => nodes.map(n => n.dataset.edgeKey).sort());
      const expected = [["APP-PAY", "ESXI-PAR"], ["ESXI-PAR", "PSU-PAR"], ["PSU-PAR", "PDU-PAR"]]
        .map(([a,b]) => JSON.stringify(["NODE-CI-ENT-" + a, "NODE-CI-ENT-" + b, "requires"])).sort();
      assert.deepEqual(marked, expected);
      await locate("gx-twin-path").screenshot({ path: path.join(out, "power-payments.png") });
      await locate("gx-twin-target").selectOption("NODE-CI-ENT-CACHE-PAY");
      assert.equal(await page.locator("#gx-twin-path-result p").getAttribute("data-route-kind"), "neighbor");
    }
    if (count) await locate("gx-relations-depth").selectOption("1");
    if (index === 0) {
      for (const field of ["run_id", "incident_id", "incident_roots"]) {
        foreign = { ...row.inventory, [field]: rows[1].inventory[field] };
        await locate("gx-relations-load").click();
        await locate("gx-relations-status").filter({ hasText: "UNKNOWN / DENY" }).waitFor();
        assert.equal(await locate("gx-twin-path").count(), 0);
        assert.ok(await locate("gx-relations-impact").isDisabled());
      }
      foreign = undefined;
    }
  }
  console.log("GAMMA_TWIN_BROWSER_PASS", rows.length, "runs, 172 receipts, 3 mismatches denied");
}

async function report(page) {
  const items = rows.map(r => {
    const { run_id, incident_id, root, timeline, scenario_bindings } = r.enterprise;
    const { metric, unit, phases, binding_sha256 } = scenario_bindings[0];
    const readings = phases.map(p => {
      if (!r.review.has_messages || !["log", "event"].includes(p.phase)) return p;
      const matches = timeline.filter(t => t.evidence_id === p.evidence_id && t.payload_hash === p.payload_hash &&
        t.resource === root && t.scenario.phase === p.phase && t.occurred_at === p.occurred_at);
      assert.equal(matches.length, 1);
      assert.ok(matches[0].message?.trim());
      return { ...p, message: matches[0].message };
    });
    return { scenario: r.scenario, run_id, incident_id, root, path: r.path, metric, unit,
      phases: readings, binding_sha256, guide: r.review.guide };
  });
  assert.equal(items.filter(item => item.path.length).length, 38);
  assert.equal(new Set(items.map(item => item.guide)).size, 43);
  assert.equal(items.flatMap(item => item.phases).filter(p => p.message).length, 54);
  const data = { source: path.basename(process.argv[2]) === "archive.json" ? "Archives LAB" : "Corpus LAB régénéré", items };
  const html = fs.readFileSync(path.join(__dirname, "gamma_cmdb_report.html"), "utf8")
    .replace("@@GAMMA_CASES@@", () => JSON.stringify(data).replaceAll("<", "\\u003c"));
  const file = path.join(out, "GAMMA-43-incidents.html");
  fs.writeFileSync(file, html, { flag: "wx" });
  const url = require("node:url").pathToFileURL(file).href;
  const unexpected = [];
  page.on("request", r => { if (r.url() !== url) unexpected.push(r.url()); });
  await page.route(url, route => route.continue());
  await page.goto(url);
  const select = page.locator("#dossier");
  assert.equal(await select.inputValue(), "PDU_OUTLET_FAILURE");
  await page.screenshot({path: path.join(out, "rapport.png"), fullPage: true});
  for (const item of items) {
    await select.selectOption(item.scenario);
    assert.equal(await page.locator("#run").innerText(), item.run_id);
    assert.equal(await page.locator("#check").textContent(), item.guide);
    assert.deepEqual(await page.locator("#chain [data-node]").evaluateAll(ns => ns.map(n => n.dataset.node)), item.path);
    assert.equal(await page.locator("#empty").isVisible(), item.path.length === 0);
    for (const p of item.phases) {
      await page.locator("#phases [data-phase='" + p.phase + "']").click();
      assert.equal(await page.locator("#receipt").innerText(), p.evidence_id);
      assert.equal(await page.locator("#hash").textContent(), p.payload_hash);
      assert.equal(await page.locator("#excerpt").textContent(), p.message || "");
      assert.equal(await page.locator("#excerpt").isVisible(), Boolean(p.message));
    }
  }
  const lookup = async key => {
    await page.locator("#reference").fill(key);
    await page.locator("#reference").press("Enter");
  };
  const [first, second] = items;
  await lookup(first.run_id);
  assert.equal(await select.inputValue(), first.scenario);
  await lookup("  " + first.phases[2].evidence_id.toLowerCase() + "  ");
  assert.equal(await page.locator("#receipt").innerText(), first.phases[2].evidence_id);
  await lookup(second.incident_id);
  assert.equal(await select.inputValue(), second.scenario);
  await page.locator("#recent").selectOption(first.run_id);
  assert.equal(await page.locator("#receipt").innerText(), first.phases[2].evidence_id);
  assert.equal(await page.locator("#hash").textContent(), first.phases[2].payload_hash);
  await lookup(second.run_id.slice(0, -1));
  assert.equal(await page.locator("#feedback").getAttribute("data-error"), "true");
  assert.equal(await page.locator("#receipt").innerText(), first.phases[2].evidence_id);
  assert.ok(await page.evaluate(() => items.every(row =>
    resolveReference(items,row.scenario)?.row === row &&
    resolveReference(items,row.incident_id)?.row === row &&
    resolveReference(items,row.run_id)?.row === row &&
    row.phases.every((p,i) => {
      const match = resolveReference(items,p.evidence_id);
      return match?.row === row && match.index === i;
    })) && resolveReference([items[0],items[0]],items[0].run_id) === null));
  assert.equal(await page.locator("#recent option").count(), 6);
  await page.reload();
  assert.ok(await page.locator("#recent").isDisabled());
  console.log("GAMMA_HISTORY_PASS 301 references, exact phase restored, ambiguous matches rejected");
  for (const width of [390, 1280]) {
    await page.setViewportSize({width, height: 850});
    if (width === 390) {
      const field = await page.locator("#reference").boundingBox();
      const menu = await page.locator("#recent").boundingBox();
      assert.ok(menu.y >= field.y + field.height && menu.width >= 340);
    }
    for (const key of ["PDU_OUTLET_FAILURE", "SAN_LATENCY", "UPS_ON_BATTERY"]) {
      await page.locator('[data-case="' + key + '"]').click();
      assert.equal(await select.inputValue(), key);
      await page.locator('[data-phase="log"]').click();
      await page.locator("#details summary").click();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      if (width === 390 && key === "SAN_LATENCY")
        await page.screenshot({path: path.join(out, "rapport-mobile.png"), fullPage: true});
    }
  }
  assert.deepEqual(unexpected, []);
  console.log("GAMMA_OFFLINE_PASS 43 cases, 38 directed paths, 5 abstentions, 172 receipts, no external request");
  console.log("GAMMA_GUIDES_PASS 43 scenario guides, 54 bound messages, 16 cases without detailed logs");
}

async function sessions(page) {
  // The actual MV3 content script derives eligibility from URL, Run and Evidence.
  const ticket = "http://127.0.0.1:18080/front/ticket.form.php?id=";
  await page.route(ticket + "*", route => route.fulfill({ contentType: "text/html", body: "<p id='record'></p>" }));
  for (const id of [2,3,4]) {
    const c = tickets[id];
    await page.goto(ticket + id);
    await page.locator("#gamma-assistant #launch").waitFor();
    const count = await page.evaluate(({ c, runs }) => {
      const ui = document.querySelector("#gamma-assistant").shadowRoot;
      const button = name => ui.getElementById(name);
      const open = run => {
        document.querySelector("#record").textContent =
          "NOVASHOP_S3_LAB_HISTORICAL POLICY=DENY " + run + " " + c.evidence;
        button("launch").click();
      };
      for (const run of runs) {
        open(run);
        if (button("panel").hidden || !button("propose").hidden || !button("progress").hidden)
          throw Error("foreign CMDB Run accepted by Copilot");
        button("close").click();
      }
      open(c.run);
      if (button("propose").hidden || button("progress").hidden) throw Error("control ticket missing");
      return runs.length;
    }, { c, runs: Object.keys(cases) });
    assert.equal(count, rows.length);
    await page.locator("#gamma-assistant #propose").click();
    await page.locator("#gamma-assistant #reason").fill("LAB " + id);
    await page.locator("#gamma-assistant #" + (id === 3 ? "no" : "yes")).click();
    await page.locator("#gamma-assistant #status").filter({ hasText: "Décision enregistrée" }).waitFor();
    await page.reload();
    await page.locator("#record").evaluate((p, rec) => {
      p.textContent = "NOVASHOP_S3_LAB_HISTORICAL POLICY=DENY " + rec.run + " " + rec.evidence;
    }, c);
    await page.locator("#gamma-assistant #launch").click();
    await page.locator("#gamma-assistant #status").filter({ hasText: "Décision enregistrée" }).waitFor();
    const feed = await page.locator("#gamma-assistant #feed").innerText();
    assert.match(feed, id === 3 ? /Proposition refusée/ : /Simulation validée/);
    assert.ok(!feed.includes("Motif : LAB"));
  }
  console.log("GAMMA_COPILOT_SCOPE_PASS 129 rejected, 3 controls reloaded");
}

(async () => {
  const profile = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "gamma-cmdb-"));
  const ctx = await chromium.launchPersistentContext(profile, { channel: "chromium", headless: true,
    viewport: { width: 1600, height: 1000 },
    args: ["--disable-extensions-except=" + COPILOT, "--load-extension=" + COPILOT] });
  try {
    const errors = [];
    ctx.setDefaultTimeout(10000);
    ctx.on("page", page => page.on("pageerror", e => errors.push(e.message)));
    ctx.on("request", req => { if (req.method() !== "GET") errors.push(req.method()); });
    await ctx.route("**/*", route => route.abort());
    await operator(await ctx.newPage());
    await sessions(await ctx.newPage());
    await report(await ctx.newPage());
    assert.deepEqual(errors, []);
    console.log("GAMMA_CMDB_CHROMIUM_PASS no mutating request");
  } finally {
    await ctx.close();
    fs.rmSync(profile, { recursive: true, force: true });
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
