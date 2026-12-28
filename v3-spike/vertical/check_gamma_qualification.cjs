const { chromium } = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");

(async () => {
  const file = process.argv[2] || "qualification.json";
  const report = JSON.parse(fs.readFileSync(file, "utf8"));
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM});
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(3000);
    let started = false;
    await page.route("**/*", route => {
      const path = new URL(route.request().url()).pathname;
      if(path==="/api/v1/gamma/qualification"){
        if(route.request().method()==="POST"){
          started=true;
          return route.fulfill({json:{status:"running",job:"test",done:1}});
        }
        return route.fulfill({json:started?{status:"complete",job:"test",report:JSON.parse(fs.readFileSync(file,"utf8"))}:{status:"idle"}});
      }
      const asset = {"/":"operator.html", "/operator.css":"operator.css", "/operator-guide.js":"operator-guide.js"}[path];
      return route.fulfill(asset ? {path:asset} : {status:404});
    });
    await page.goto("http://127.0.0.1:7777/");
    const panel = page.locator("#gamma-qualification");
    await panel.locator("summary").click();
    const input = panel.locator("input");
    const mode = panel.locator("select").first();
    await panel.getByText("Lancer les 3 campagnes hors ligne").click();
    await panel.getByText(/413 essais préparés/).waitFor();
    await panel.getByText("Effacer").click();
    await input.setInputFiles(file);
    await panel.getByText("Signal ·", {exact:false}).first().waitFor();
    assert.match(await panel.innerText(), /301\/301/);
    await mode.selectOption({index:2});
    assert.equal(await panel.locator("select").last().locator("option").count(), 6);
    assert.doesNotMatch(await panel.innerText(), /Signal ·/);
    report.sql[0].match = false;
    const upload = data => input.setInputFiles({name:"qualification.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data))});
    await upload(report);
    await panel.getByText(/1 écart/).waitFor();
    await mode.selectOption({index:3});
    await panel.getByText("Écart à examiner").waitFor();
    const keys = report.rows.filter(r=>r.expected_checks?.length).map(r=>r.input_sha256);
    const empty = () => Object.fromEntries(keys.map(k=>[k,{status:"NOT_RUN"}]));
    report.campaigns = {
      extended:{total:203,idle:203,assessed:0,correct:0,chronology:0,abstained:0,incomplete:0},
      differential:{total:60,idle:55,assessed:4,correct:3,chronology:2,abstained:1,incomplete:0}
    };
    report.evaluations = {IA:empty(), RAG:empty()};
    await upload(report);
    await panel.getByText("Rapport absent").waitFor();
    await panel.getByText("0/203",{exact:true}).waitFor();
    await panel.getByText("3/4",{exact:true}).waitFor();
    report.evaluations.E25 = empty();
    report.evaluations.E25[keys[0]] = {status:"COMPLETE", chronology_match:false,
      ANALYST:{guide_match:true}, CRITIC:{guide_match:true}};
    report.evaluations.IA[keys[1]] = {status:"MODEL_ABSTAINED"};
    await upload(report);
    await panel.getByText("Rapport absent").waitFor({state:"detached"});
    await mode.selectOption({label:"IA/RAG · Écarts"});
    await panel.getByText("Écarts · COMPLETE").waitFor();
    assert.equal(await panel.locator("select").last().locator("option").count(), 1);
    await mode.selectOption({label:"IA/RAG · Abstentions"});
    await panel.getByText("Abstentions · MODEL_ABSTAINED").waitFor();
    delete report.evaluations.RAG[keys[0]];
    await upload(report);
    await panel.getByText(/Rapport incompatible/).waitFor();
    await upload({});
    await panel.getByText(/Rapport incompatible/).waitFor();
    assert.equal(await panel.locator("select").count(), 0);
    await panel.getByText("Effacer").click();
    assert.equal(await panel.getByRole("status").innerText(), "");
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
