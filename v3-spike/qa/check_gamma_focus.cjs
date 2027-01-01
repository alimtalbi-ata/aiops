"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { chromium } = require("playwright");

(async () => {
  const folder=process.argv[2], expected=JSON.parse(fs.readFileSync(path.join(folder,"comparison.json")));
  const url=require("node:url").pathToFileURL(path.resolve(folder,"GAMMA-43-revue-SRE.html")).href;
  const browser=await chromium.launch({headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1040}});
    const errors=[];
    page.setDefaultTimeout(7500);
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(r.url()!==url)errors.push("external request");});
    await page.route("**/*",route=>route.request().url()===url?route.continue():route.abort());
    await page.goto(url);
    const get=id=>page.locator("#"+id), tab=mode=>page.locator('[data-view="'+mode+'"]');
    await get("roles").locator("article").first().waitFor();
    await page.screenshot({path:path.join(folder,"desktop.png"),fullPage:true});
    const rows=JSON.parse(await get("data").textContent()).items;
    assert.equal(rows.length,43);
    let links=0, views=0;
    for(const row of rows){
      await get("dossier").selectOption(row.scenario);
      const rec=expected.runs[row.run_id];
      assert.equal(await get("run").innerText(),row.run_id);
      assert.equal(await tab("full").getAttribute("aria-pressed"),"true");
      assert.equal(await get("answer-key").isVisible(),false);
      assert.equal(await get("answer-key").textContent(),row.guide);
      for(const mode of ["full","rotation","partial"]){
        if(mode!=="full")await tab(mode).click();
        const partial=mode==="partial";
        assert.equal(await tab(mode).getAttribute("aria-pressed"),"true");
        if(partial){
          assert.equal(await page.locator(".scope strong").innerText(),"Proposition bloquée");
          assert.match(await get("check").innerText(),rec.missing==="incident"?/incident/:/référence/);
        }else assert.equal(await get("check").innerText(),rec.triage.guide);
        for(const role of ["ANALYST","CRITIC"]){
          const advice=rec[mode][role], panel=page.locator('article[data-role="'+role+'"]');
          assert.equal(await panel.locator(".tag").getAttribute("data-pass"),
                       String(advice.verdict===(partial?"EXPECTED_ABSTENTION":"ALIGNED")));
          if(advice.guide){
            assert.equal(await panel.locator("details p").isVisible(),false);
            assert.equal(await panel.locator("details p").textContent(),advice.guide);
          }
          const buttons=panel.locator("[data-cite]");
          assert.equal(await buttons.count(),advice.citations.filter(c=>c!=="unknown").length);
          for(const btn of await buttons.all()){
            const phase=await btn.getAttribute("data-cite");
            if(partial)assert.notEqual(phase,rec.missing);
            await btn.click();
            assert.equal(await get("receipt").innerText(),row.phases.find(p=>p.phase===phase).evidence_id);
            links++;
          }
        }
        views++;
      }
    }
    const selected=async()=>expected.runs[await get("run").innerText()];
    for(const width of [390,1280]){
      await page.setViewportSize({width,height:840});
      const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
      await get("reference").fill("EVD-C6F496B1FA8C2C42");
      await get("lookup").locator("button").click();
      assert.equal(await get("receipt").innerText(),"EVD-C6F496B1FA8C2C42");
      assert.equal(await get("dossier").inputValue(),"SAN_LATENCY");
      assert.equal(await tab("full").getAttribute("aria-pressed"),"true");
      assert.ok(await fits());
      await tab("partial").click();
      assert.ok(await fits());
      if(width===390)await page.screenshot({path:path.join(folder,"mobile.png"),fullPage:true});
      const filters={
        review:r=>!r.matched, omitted:r=>!r.included,
        unstable:r=>["ANALYST","CRITIC"].some(x=>r.full[x].guide!==r.rotation[x].guide)
      };
      for(const [id,predicate] of Object.entries(filters)){
        const any=Object.values(expected.runs).some(predicate);
        assert.equal(await get(id).isDisabled(),!any);
        if(any){
          await get(id).click();
          assert.ok(predicate(await selected()));
          assert.ok(await fits());
          assert.equal(await tab(id==="unstable"?"rotation":"full").getAttribute("aria-pressed"),"true");
        }
      }
    }
    assert.equal(views,129);
    assert.deepEqual(errors,[]);
    console.log("CMDB_FOCUS_PASS 43 cases,",views,"views,",links,"citation links, 2 widths, no network");
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
