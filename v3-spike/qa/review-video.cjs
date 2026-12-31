const {chromium}=require("playwright"),assert=require("node:assert/strict");
const fs=require("node:fs"),cp=require("node:child_process"),crypto=require("node:crypto");
const out=process.env.OUT,root=process.env.RUNNER_TEMP;
const kit=(script,...args)=>JSON.parse(cp.execFileSync("python3",["../kit/release-lab/"+script,...args],{encoding:"utf8"}));
(async()=>{
 assert.equal(process.env.RUNNER_ENVIRONMENT,"github-hosted");
 kit("demo_addon.py","build",root+"/layout");
 const activation=kit("demo_addon_install.py","install",root+"/layout",root+"/store","--environment","LAB","--expected","NONE");
 assert.equal(activation.readback,"PASS");
 const lab=cp.spawn("python3",["-u","-c","import http_demo; s=http_demo.server(); assert s.noc_snapshot; print(s.server_port); s.serve_forever()"],{stdio:["ignore","pipe","inherit"],env:{...process.env,GAMMA_OCI_NOC:"1",GAMMA_OCI_UI:"LAB_OFFLINE",GAMMA_OCI_STORE:root+"/store",GAMMA_OCI_ACTIVE:activation.active}});
 let browser,page;
 try{
  const {value:port}=await require("node:readline").createInterface({input:lab.stdout})[Symbol.asyncIterator]().next();
  assert.match(port,/^\d+$/);
  const origin="http://127.0.0.1:"+port;
  browser=await chromium.launch({channel:"chrome",headless:false,args:["--auto-select-tab-capture-source-by-title=GAMMA V3","--auto-accept-this-tab-capture","--window-size=1960,1200"]});
  page=await browser.newPage({viewport:{width:1920,height:1080}});
  const errors=[],writes=[];
  page.on("pageerror",e=>{errors.push(e.message);console.log("JS",e.message.slice(0,200))});
  page.setDefaultTimeout(10000);
  await page.route("**/*",route=>{
   const req=route.request(),u=new URL(req.url());
   if(req.method()!=="GET")writes.push(req.method());
   if(u.protocol==="blob:")return route.continue();
   if(u.origin===origin&&req.method()==="GET"&&/^\/(?:operator-guide\.js|operator\.css|copilot\/copilot\.js|demo-shots\/[a-z0-9-]+\.png)?$/.test(u.pathname))return route.continue();
   return route.fulfill({status:403,json:{policy:"DENY"}});
  });
  const click=id=>page.locator("#"+id).click(),bot=id=>page.locator("#gamma-assistant #"+id),tap=id=>bot(id).click();
  const status=page.locator("#recording-status");
  await page.goto(origin+"/");
  await click("wall-open");await click("wall-close");
  const c=JSON.parse(fs.readFileSync("copilot/incidents.json"))["2"];
  const view=JSON.parse(fs.readFileSync("copilot/copilot.js","utf8").match(/ const reviews=(.+);/)[1])["2"];
  await page.locator('[data-to="gx-capture"]').click();
  await page.evaluate(({c,view})=>{
   selectedDynamicRun=c.run;overviewIncident=c.incident;
   $("overview-identity").textContent=c.run+" · "+c.incident;$("overview-content").hidden=false;
   const node_id="NODE-CI-NOVASHOP-IMAGES",binding={scenario_id:c.scenario,unit:"boolean",threshold:1,comparison:"lt",...view.evidence[0]};
   const t=Date.parse(c.when)/1000;
   renderOverviewContextSummary({root:"NODE-S3",evidence:[binding],affected:[{node_id:"NODE-S3",depth:0},{node_id,depth:1}],
    novashop_observation:{...binding,value:0,observed_at:t,oldest_sample_at:t,classification:"PROMETHEUS_LAB_OBSERVATION",
    production_authorized:false,action_authorized:false,causality_established:false,operational_decision:"DENY",triggered:true,potential_capabilities:[{node_id}]}},{},{},$("overview-context-summary"));
  },{c,view});
  const consent=page.locator("#recording-consent");
  await page.locator("#gx-path [data-step=diagnosis]").filter({hasText:"2 avis archivés"}).waitFor();
  await consent.check();await click("record-start");
  await page.locator("#record-stop").waitFor();
  console.log("TAB_CAPTURE_STARTED");
  const pause=()=>page.waitForTimeout(2100);
  await click("wall-open");await click("wall-s0");await click("wall-grafana");
  await page.locator("#wall-image").evaluate(el=>el.decode());await pause();
  await click("shot-ticket");await pause();await tap("flow-open");await pause();
  await tap("take");await pause();await tap("audit-open");await pause();await tap("audit-next");await pause();
  await tap("audit-next");await pause();await tap("audit-close");
  for(const id of ["investigate","collect","attach","qualify","send-request"]){await tap(id);await pause()}
  await tap("case-close");
  await click("wall-mm");await pause();await tap("launch");await tap("audit-chat");
  await pause();for(let i=0;i<4;i++){await tap("audit-next");await pause();}
  const save=async(locator,name)=>{
   const [file]=await Promise.all([page.waitForEvent("download"),locator.click()]);
   const path=out+"/"+(name||file.suggestedFilename());await file.saveAs(path);return path;
  };
  await tap("audit-close");await tap("close");await click("link-0");await tap("flow-open");
  await bot("reply-by").fill("Astreinte SRE · LAB");
  await bot("reply").fill("Exercice isolé. Aucune maintenance confirmée. Limiter le test au modèle local et vérifier les trois médias.");
  await pause();await tap("respond");await pause();await tap("submit-plan");
  await bot("judge").fill("Supervision LAB");
  await bot("why").fill("Périmètre limité au modèle local. Interrompre si une lecture échoue ou si la sonde reste à zéro.");
  await pause();await tap("accept-plan");await pause();await tap("simulate");await pause();
  await tap("verify-health");await pause();await tap("finish");await pause();
  assert.match(await bot("case-report").innerText(),/Contrôle de santé historique · PASS/);
  await save(bot("case-export"),"GLPI-2-rapport.txt");
  await tap("audit-open");const journal=await save(bot("audit-save"),"journal.json");
  await tap("audit-close");await tap("case-close");await click("wall-close");await click("record-stop");
  const video=await save(page.locator("#record-download")),meta=await save(page.locator("#gx-marks-download"));
  const doc=JSON.parse(fs.readFileSync(meta)),bytes=fs.readFileSync(video);
  console.log("MARKERS",doc.markers.map(m=>m.label));
  assert.equal(doc.video_sha256,crypto.createHash("sha256").update(bytes).digest("hex"));
  assert.equal(doc.run_id,c.run);assert.equal(doc.incident_id,c.incident);assert.equal(doc.classification,"LOCAL_NAVIGATION_ONLY");
  assert.equal(doc.production_authorized,false);
  for(const name of ["Avis Analyst","Avis Critic","Politique","Mattermost · Question SRE","Rapport"])
   assert.ok(doc.markers.some(m=>m.label==="Démo GLPI nº 2 · "+name),name);
  const messages=doc.markers.filter(m=>m.label.includes("Mattermost · "));
  assert.equal(new Set(messages.map(m=>m.label)).size,5);
  assert.doesNotMatch(fs.readFileSync(journal,"utf8"),/Aucune maintenance confirmée|Interrompre si/);
  assert.equal(JSON.parse(fs.readFileSync(journal)).review.review_sha256,view.review_sha256);
  await consent.uncheck();
  const reopen=async index=>page.locator("#gx-archive").setInputFiles([{name:doc.video,mimeType:"video/webm",buffer:bytes},{name:"index.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(index))}]);
  for(const bad of [{incident_id:"INC-B"},{production_authorized:true},{video_sha256:"0".repeat(64)}]){
   await reopen({...doc,...bad});await status.filter({hasText:/Archive refusée/}).waitFor();
  }
  await reopen(doc);await status.filter({hasText:/empreinte vidéo concordante/}).waitFor();
  await page.locator("#gx-clip-marks").getByText(/Avis Critic/).first().click();
  await page.waitForFunction(()=>document.querySelector("#record-preview").currentTime>0);
  await page.locator("#gx-run-review summary").first().click();
  const review=JSON.parse(fs.readFileSync(await save(page.locator("#gx-run-export"),"bilan.json")));
  assert.equal(review.video.video_sha256,doc.video_sha256);assert.equal(review.operational_decision,"DENY");
  assert.deepEqual(review.opinions,{});
  for(const role of ["analyst","critic"]){
   const row=review.checks.find(c=>c.name==="Archive E33 · "+role);
   assert.ok(row.expected.includes(view[role].verdict)&&row.expected.includes(view.review_id));
   assert.equal(row.status,"NOT_EVALUATED");
  }
  await page.locator("#gx-reference-file").setInputFiles(out+"/bilan.json");
  await page.locator("#gx-reference-table").waitFor();
  assert.deepEqual(writes,[]);assert.deepEqual(errors,[]);
  console.log("GAMMA_REVIEW_TAB_REPLAY_PASS",bytes.length,doc.markers.length);
 }catch(e){if(page)console.log("Studio",await page.locator("#recording-status").textContent({timeout:1500}).catch(()=>"missing"));throw e}
 finally{await browser?.close();lab.kill()}
})().catch(e=>{console.error(e);process.exitCode=1});
