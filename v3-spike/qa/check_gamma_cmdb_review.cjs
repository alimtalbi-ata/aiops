"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { chromium } = require("playwright");

(async () => {
  const folder = process.argv[2], expected = JSON.parse(fs.readFileSync(path.join(folder, "results.json")));
  const url = require("node:url").pathToFileURL(path.resolve(folder, "GAMMA-43-incidents-IA.html")).href;
  const browser = await chromium.launch({headless:true});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1040}});
    const errors = [];
    page.setDefaultTimeout(6000);
    page.on("pageerror", e=>errors.push(e.message));
    page.on("request", r=>{if(r.url()!==url) errors.push("external request");});
    await page.route("**/*",route=>route.request().url()===url?route.continue():route.abort());
    await page.goto(url);
    const get = id=>page.locator("#"+id);
    await get("roles").locator("article").first().waitFor();
    await page.screenshot({path:path.join(folder,"desktop.png"),fullPage:true});
    const rows = JSON.parse(await get("data").textContent()).items;
    assert.equal(rows.length,43);
    let links=0;
    for(const row of rows){
      await get("dossier").selectOption(row.scenario);
      assert.equal(await get("run").innerText(),row.run_id);
      const policy=expected.runs[row.run_id].triage;
      assert.equal(await get("answer-key").textContent(),row.guide);
      assert.equal(await get("answer-key").isVisible(),false);
      if(policy.state==="SRE_GUIDE") assert.equal(await get("check").innerText(),policy.guide);
      else assert.equal(await page.locator(".scope strong").innerText(),"Revue humaine");
      for(const role of ["ANALYST","CRITIC"]){
        const outcome=expected.runs[row.run_id].full[role];
        const node=page.locator('article[data-role="'+role+'"]');
        assert.equal(await node.locator(".outcome").getAttribute("data-pass"),String(outcome.verdict==="ALIGNED"));
        assert.equal(await node.locator(".line").getAttribute("data-pass"),
          String(expected.runs[row.run_id].masked[role].verdict==="EXPECTED_ABSTENTION"));
        if(outcome.guide) {
          const discarded=node.locator(".reject p");
          assert.equal(await discarded.textContent(),outcome.guide);
          assert.equal(await discarded.isVisible(),false);
          await node.locator(".reject summary").click();
          assert.equal(await discarded.innerText(),outcome.guide);
        }
        const buttons=node.locator("[data-cite]");
        assert.equal(await buttons.count(),outcome.citations.filter(x=>x!=="unknown").length);
        for(const button of await buttons.all()){
          const phase=await button.getAttribute("data-cite");
          await button.click();
          assert.equal(await get("receipt").innerText(),row.phases.find(p=>p.phase===phase).evidence_id);
          links++;
        }
      }
    }
    await get("reference").fill("EVD-C6F496B1FA8C2C42");
    await get("lookup").locator("button").click();
    assert.equal(await get("receipt").innerText(),"EVD-C6F496B1FA8C2C42");
    assert.equal(await get("dossier").inputValue(),"SAN_LATENCY");
    for(const width of [390,1280]){
      await page.setViewportSize({width,height:840});
      for(const [id,pass] of [["next-pass",true],["next-review",false]]){
        const members=Object.values(expected.runs).filter(r=>r.matched===pass);
        assert.equal(await get(id).isDisabled(),!members.length);
        if(members.length){
          await get(id).click();
          assert.equal(expected.runs[await get("run").innerText()].matched,pass);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        }
      }
      if(width===390) await page.screenshot({path:path.join(folder,"mobile.png"),fullPage:true});
    }
    assert.deepEqual(errors,[]);
    console.log("CMDB_BLIND_BROWSER_PASS 43 cases,",links,"citation links, 2 widths, no network");
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
