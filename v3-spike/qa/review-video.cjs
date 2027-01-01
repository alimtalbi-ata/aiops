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
  const id=Number(process.env.GLPI_TICKET);
  assert.ok([2,3,4].includes(id));
  const cases=JSON.parse(fs.readFileSync("copilot/incidents.json")),c=cases[id];
  const view=JSON.parse(fs.readFileSync("copilot/copilot.js","utf8").match(/ const reviews=(.+);/)[1])[id];
  // Observations from campaign 49044515561, s3.json and s3-latency.json.
  const recorded=[{"classification": "PROMETHEUS_LAB_OBSERVATION", "comparison": "lt", "incident_type": "DEPENDENCY_UNAVAILABLE", "observed_at": 1797120988, "oldest_sample_at": 1797120983.193, "production_authorized": false, "resource": "novashop-s3", "scenario_id": "NOVASHOP_S3_DOWN", "threshold": 1, "triggered": true, "unit": "boolean", "value": 0.0},
   {"classification": "PROMETHEUS_LAB_OBSERVATION", "comparison": "gt", "incident_type": "OBJECT_API_ERRORS", "observed_at": 1797121012, "oldest_sample_at": 1797121007.575, "production_authorized": false, "resource": "novashop-s3", "scenario_id": "NOVASHOP_S3_MEDIA_MISSING", "threshold": 0, "triggered": true, "unit": "boolean", "value": 1.0},
   {"classification": "PROMETHEUS_LAB_OBSERVATION", "comparison": "gt", "incident_type": "HTTP_LATENCY", "observed_at": 1797121038, "oldest_sample_at": 1797121037.122, "production_authorized": false, "resource": "novashop-s3", "scenario_id": "NOVASHOP_S3_LATENCY", "threshold": 0.5, "triggered": true, "unit": "seconds", "value": 0.8106765540000254}][id-2];
  assert.equal(recorded.scenario_id,c.scenario);
  assert.equal(recorded.observed_at,Date.parse(c.when)/1000);
  await page.evaluate(({c,view,recorded,id})=>{
   selectedDynamicRun=c.run;overviewIncident=c.incident;
   $("overview-identity").textContent=c.run+" · "+c.incident;$("overview-content").hidden=false;
   const targets=["IMAGES","TEXTS","VIDEOS"].map(key=>({node_id:"NODE-CI-NOVASHOP-"+key,relation_type:"supports"}));
   renderOverviewContextSummary({root:"NODE-CI-NOVASHOP-S3",evidence:view.evidence,affected:[{node_id:"NODE-CI-NOVASHOP-S3",depth:0},...targets.map(x=>({...x,depth:1}))],
    novashop_observation:{...recorded,...view.evidence[0],action_authorized:false,causality_established:false,
    operational_decision:"DENY",potential_capabilities:targets}},{},{},$("overview-context-summary"));
  },{c,view,recorded,id});
  const consent=page.locator("#recording-consent");
  await page.locator("#gx-path [data-step=diagnosis]").filter({hasText:"2 avis archivés"}).waitFor();
  assert.equal(await page.locator("#gx-diagnosis").count(),1);
  await page.locator("#gx-path [data-step=diagnosis]").click();
  assert.equal(await page.evaluate(()=>document.activeElement.id),"gx-diagnosis");
  await page.locator("#gx-diagnosis summary").click();
  assert.ok((await page.locator("#gx-diagnosis").innerText()).includes(view.review_id));
  await page.locator("#gx-path [data-step=capture]").click();
  await consent.waitFor({state:"visible"});
  await consent.check();await click("record-start");
  await page.locator("#record-stop").waitFor();
  console.log("TAB_CAPTURE_STARTED");
  const pause=()=>page.waitForTimeout(2100);
  await click("wall-open");await click("wall-s0");await click("wall-grafana");
  if(id!==2)await click("shot-"+(id+1));
  assert.equal(await page.locator("#wall-image").getAttribute("data-ticket"),String(id));
  await page.locator("#wall-image").evaluate(el=>el.decode());await pause();
  await click("shot-ticket");await pause();await tap("flow-open");await pause();
  await tap("take");await pause();await tap("audit-open");await pause();await tap("audit-next");await pause();
  await tap("audit-next");await pause();await tap("audit-close");
  for(const id of ["investigate","collect","attach","qualify","send-request"]){await tap(id);await pause()}
  if(id===2){
  await tap("case-close");
  await click("wall-mm");await pause();await tap("launch");await tap("audit-chat");
  }else await tap("thread-open");
  for(let i=0;i<5;i++){
   if(i)await tap("audit-next");
   const message=await bot("audit-detail").innerText();
   assert.ok(message.includes("Fil simulé nº "+id)&&message.includes(c.run)&&message.includes(c.evidence));
   if(i===3)assert.ok(message.includes(c.question));
   await pause();
  }
  await tap("audit-close");
  if(id===2){await tap("close");await click("link-0");await tap("flow-open");}
  const save=async(locator,name)=>{
   const [file]=await Promise.all([page.waitForEvent("download"),locator.click()]);
   const path=out+"/"+(name||file.suggestedFilename());await file.saveAs(path);return path;
  };
  const unanswered=process.env.REVIEW_PATH==="unanswered",failure=process.env.REVIEW_PATH==="precheck";
  if(unanswered){
   await tap("escalate");await pause();
   assert.match(await bot("case-report").innerText(),/Décision sur le plan · Aucune autorisation/);
  }else{
  await bot("reply-by").fill("Astreinte SRE · LAB");
  await bot("reply").fill(id===3?"Retrait non confirmé. Version de référence à valider avec le propriétaire du catalogue.":id===4?"Injection de 800 ms limitée au chemin S3 pendant le test LAB. Contrôler les trois lectures.":"Exercice isolé. Aucune maintenance confirmée. Limiter le test au modèle local et vérifier les trois médias.");
  await pause();await tap("respond");await pause();await tap("submit-plan");
  await bot("judge").fill("Supervision LAB");
  await bot("why").fill(id===3?"Version non validée. Restaurer maintenant pourrait écraser une suppression volontaire. Escalader au propriétaire.":id===4?"Délai injecté dans le modèle uniquement. Exiger une sonde et trois lectures sous 500 ms.":"Périmètre limité au modèle local. Interrompre si une lecture échoue ou si la sonde reste à zéro.");
  await pause();
  if(id===3){
   await tap("deny-plan");await pause();
   assert.match(await bot("case-report").innerText(),/Exécution · Non effectuée/);
   assert.equal(await bot("simulate").count(),0);
  }else{
  await tap("accept-plan");await pause();
  if(failure){
   await tap("simulate-failure");await pause();
   assert.match(await bot("case-report").innerText(),/État inchangé/);
  }else{
  await tap("simulate");await pause();
  await tap("verify-health");await pause();await tap("finish");await pause();
  assert.match(await bot("case-report").innerText(),/Contrôle de santé historique · PASS/);
  }
  }
  }
  if(failure||unanswered){
   assert.match(await bot("case-report").innerText(),/Contrôle de santé historique · Non effectué/);
   assert.equal(await bot("verify-health").count(),0);
  }
  await save(bot("case-export"),"GLPI-"+id+"-rapport.txt");
  await tap("audit-open");const journal=await save(bot("audit-save"),"journal.json");
  await tap("audit-close");await tap("case-close");await click("wall-close");await click("record-stop");
  const video=await save(page.locator("#record-download")),meta=await save(page.locator("#gx-marks-download"));
  const doc=JSON.parse(fs.readFileSync(meta)),bytes=fs.readFileSync(video);
  console.log("MARKERS",doc.markers.map(m=>m.label));
  assert.equal(doc.video_sha256,crypto.createHash("sha256").update(bytes).digest("hex"));
  assert.equal(doc.run_id,c.run);assert.equal(doc.incident_id,c.incident);assert.equal(doc.classification,"LOCAL_NAVIGATION_ONLY");
  assert.equal(doc.production_authorized,false);
  for(const name of ["Avis Analyst","Avis Critic","Politique","Rapport"])
   assert.ok(doc.markers.some(m=>m.label==="Démo GLPI nº "+id+" · "+name),name);
  assert.equal(doc.markers.some(m=>m.label.endsWith(" · Décision")),!unanswered);
  const messages=doc.markers.filter(m=>m.label.includes("Mattermost · "));
  assert.equal(new Set(messages.map(m=>m.label)).size,5);
  assert.doesNotMatch(fs.readFileSync(journal,"utf8"),/Aucune maintenance confirmée|Interrompre si/);
  assert.equal(JSON.parse(fs.readFileSync(journal)).review.review_sha256,view.review_sha256);
  const j=JSON.parse(fs.readFileSync(journal));
  assert.equal(j.ticket,id);
  assert.equal(j.events.filter(e=>e.source.startsWith("Mattermost ·")).length,5);
  assert.equal(doc.markers.some(m=>m.label.endsWith(" · Simulation")),id!==3&&!unanswered);
  assert.equal(doc.markers.some(m=>m.label.endsWith(" · Contrôle de santé")),id!==3&&!unanswered&&!failure);
  for(const other of Object.values(cases).filter(v=>v.run!==c.run)){
   for(const token of [other.run,other.incident,other.evidence])assert.ok(!JSON.stringify([doc,j]).includes(token));
  }
  await consent.uncheck();
  const reopen=async index=>page.locator("#gx-archive").setInputFiles([{name:doc.video,mimeType:"video/webm",buffer:bytes},{name:"index.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(index))}]);
  for(const bad of [{run_id:cases[id===2?3:2].run},{incident_id:cases[id===2?3:2].incident},{production_authorized:true},{video_sha256:"0".repeat(64)}]){
   await reopen({...doc,...bad});await status.filter({hasText:/Archive refusée/}).waitFor();
  }
  await reopen(doc);await status.filter({hasText:/empreinte vidéo concordante/}).waitFor();
  await page.locator("#gx-clip-marks").getByText(/Avis Critic/).first().click();
  await page.waitForFunction(()=>document.querySelector("#record-preview").currentTime>0);
  if(!await page.locator("#gx-run-review").evaluate(el=>el.open))await page.locator("#gx-run-review > summary").click();
  const review=JSON.parse(fs.readFileSync(await save(page.locator("#gx-run-export"),"bilan.json")));
  assert.equal(review.video.video_sha256,doc.video_sha256);assert.equal(review.operational_decision,"DENY");
  assert.deepEqual(review.opinions,{});
  assert.equal(review.diagnosis.schema,"gamma.diagnosis.v1");
  assert.equal(review.diagnosis.inference_performed,false);
  assert.equal(review.diagnosis.causal_assessment,"UNKNOWN");
  assert.equal(review.checks.find(c=>c.name==="Relations Twin").status,"MATCH");
  assert.equal(review.scenario_id,c.scenario);
  assert.equal(review.observation.value,recorded.value);
  assert.equal(review.observation.threshold,recorded.threshold);
  assert.deepEqual(review.evidence,view.evidence);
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
