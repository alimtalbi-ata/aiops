// Two isolated loopback fixtures, no network requests to the actual applications.
const assert=require("node:assert/strict");
const path=require("node:path");
module.exports=async function checkSession(chromium,dir){
 const ext=__dirname;
 const ctx=await chromium.launchPersistentContext(path.join(dir,"profile"),{
  channel:"chromium",headless:true,
  args:["--disable-extensions-except="+ext,"--load-extension="+ext]
 });
 try{
  ctx.setDefaultTimeout(7500);
  const marker="[SYNTHETIC] NOVASHOP_S3_LAB_HISTORICAL POLICY=DENY RUN-AA9E10DF0C1BDAC1 EVD-C22B5DAF901ED1D5";
  await ctx.route("**/*",route=>route.fulfill({contentType:"text/html",body:"<p id=fixture>"+marker+"</p>"}));
  const a=await ctx.newPage(),b=await ctx.newPage();
  const ticket="http://127.0.0.1:18080/front/ticket.form.php?id=2";
  await a.goto(ticket);
  await b.goto("http://127.0.0.1:18065/aiops-lab/channels/incident-lab");
  const button=(page,id)=>page.locator("#gamma-assistant #"+id);
  for(const page of [a,b]){
   await button(page,"launch").click();
   await button(page,"propose").click();
   await button(page,"reason").fill(page===a?"local-A":"local-B");
  }
  // Dispatch both intents directly. Pointer stability waits can outlast the
  // synchronization interval, when the other tab has already closed the form.
  for(const page of [a,b])assert.ok(await button(page,"review").isVisible());
  await Promise.all([button(a,"yes").dispatchEvent("click"),button(b,"no").dispatchEvent("click")]);
  for(const page of [a,b]){
   await button(page,"status").filter({hasText:"Décision enregistrée"}).waitFor();
   assert.ok(await button(page,"propose").isHidden());
  }
  const left=await button(a,"feed").innerText(),right=await button(b,"feed").innerText();
  const decision=text=>text.match(/Simulation validée|Proposition refusée/g);
  assert.equal(decision(left)?.length,1);
  assert.deepEqual(decision(left),decision(right));
  assert.ok(!left.includes("local-B")&&!right.includes("local-A"));
  assert.equal([left,right].filter(t=>t.includes("Motif")).length,1);
  await a.reload();
  await button(a,"launch").click();
  await button(a,"status").filter({hasText:"Décision enregistrée"}).waitFor();
  assert.ok(!(await button(a,"feed").innerText()).includes("local-"));
  await a.goto(ticket+"&id=3");
  await button(a,"launch").click();
  assert.ok(await button(a,"propose").isHidden());
  await a.goto(ticket.replace("id=2","id=4"));
  await button(a,"launch").click();
  assert.ok(await button(a,"propose").isHidden());
  const board="http://127.0.0.1:13000/d/gamma-s3-2/noc";
  await a.goto(board);
  await a.locator("#gamma-assistant").waitFor({state:"attached"});
  assert.ok(await button(a,"launch").isHidden());
  await a.locator("#fixture").evaluate(p=>p.append(" GLPI nº 2 CI 49044515561"));
  await button(a,"launch").click();
  assert.ok(await button(a,"propose").isHidden());
  await button(a,"proof").click();
  assert.match(await button(a,"feed").innerText(),/EVD-C22B5DAF901ED1D5/);
  await a.locator("#fixture").evaluate(p=>p.append(" EVD-DD01C92922FACC73"));
  await button(a,"panel").waitFor({state:"hidden"});
  assert.ok(await button(a,"launch").isHidden());
  // Pages carrying the wrong ticket, Run or Evidence cannot open a review.
  const channel="http://127.0.0.1:18065/aiops-lab/channels/incident-lab";
  const cases=require("./incidents.json");
  for(const id of [3,4]){
   const c=cases[id],foreign=cases[id===3?4:3];
   await b.goto(channel+"-"+id);
   await button(b,"launch").click();
   assert.ok(await button(b,"propose").isHidden());
   await b.locator("#fixture").evaluate((p,t)=>p.textContent=t,c.run+" "+foreign.evidence);
   await b.waitForTimeout(1400);
   assert.ok(await button(b,"propose").isHidden());
   await b.locator("#fixture").evaluate((p,t)=>p.textContent=t,c.run+" "+c.evidence);
   await button(b,"panel").waitFor({state:"hidden"});
   await b.locator("#fixture").evaluate((p,t)=>p.textContent=t,"Ticket GLPI #"+id+" "+c.run+" "+c.evidence);
   await button(b,"launch").click();
   await button(b,"propose").click();
   await button(b,"reason").fill("Motif temporaire "+id);
   await button(b,id===3?"no":"yes").click();
   await button(b,"status").filter({hasText:"Décision enregistrée"}).waitFor();
   await a.goto(ticket.replace("id=2","id="+id));
   await a.locator("#fixture").evaluate((p,t)=>p.textContent=t,"NOVASHOP_S3_LAB_HISTORICAL POLICY=DENY "+c.run+" "+c.evidence);
   await button(a,"scope").waitFor({state:"attached"});
   await a.waitForTimeout(1400);
   await button(a,"launch").click();
   await button(a,"status").filter({hasText:"Décision enregistrée"}).waitFor();
   const text=await button(a,"feed").innerText();
   assert.ok(text.includes(c.run)&&!text.includes(foreign.run)&&!text.includes("Motif temporaire"));
   assert.match(text,id===3?/Proposition refusée/:/Simulation validée/);
  }
  await b.goto(channel+"-30");
  await button(b,"launch").waitFor({state:"attached"});
  assert.ok(await button(b,"launch").isHidden());
  console.log("GAMMA_COPILOT_SESSION_PASS");
 }finally{await ctx.close();}
 await module.exports.checkDelayed(chromium,dir);
};

// Hold real worker responses only in a disposable copy. No hooks in the shipped extension.
module.exports.checkDelayed=async function checkDelayed(chromium,dir){
 const fs=require("node:fs"),ext=path.join(dir,"delayed");
 fs.mkdirSync(ext);
 for(const f of ["manifest.json","session.js"])fs.copyFileSync(path.join(__dirname,f),path.join(ext,f));
 const src=fs.readFileSync(path.join(__dirname,"copilot.js"),"utf8");
 const anchor="const row=await chrome.runtime.sendMessage({ticket:id,key,op});";
 assert.equal(src.split(anchor).length,2);
 fs.writeFileSync(path.join(ext,"copilot.js"),src.replace(anchor,anchor+`
   if(op==="read"&&document.body.hasAttribute("data-delay")){
    document.body.dataset.held=row.state;
    await new Promise(resolve=>document.addEventListener("release-read",resolve,{once:true}));
    delete document.body.dataset.held;
    throw Error("delayed read failure");
   }`));
 const ctx=await chromium.launchPersistentContext(path.join(dir,"delayed-profile"),{
  channel:"chromium",headless:true,args:["--disable-extensions-except="+ext,"--load-extension="+ext]
 });
 try{
  ctx.setDefaultTimeout(7500);
  const marker="[SYNTHETIC] NOVASHOP_S3_LAB_HISTORICAL POLICY=DENY RUN-AA9E10DF0C1BDAC1 EVD-C22B5DAF901ED1D5";
  await ctx.route("**/*",route=>route.fulfill({contentType:"text/html",body:"<body data-delay>"+marker+"</body>"}));
  const a=await ctx.newPage(),b=await ctx.newPage();
  const el=(p,id)=>p.locator("#gamma-assistant #"+id);
  await a.goto("http://127.0.0.1:18080/front/ticket.form.php?id=2");
  await b.goto("http://127.0.0.1:18065/aiops-lab/channels/incident-lab");
  const release=p=>p.evaluate(()=>{delete document.body.dataset.delay;document.dispatchEvent(new Event("release-read"))});
  for(const p of [a,b]){
   await el(p,"launch").click();
   await p.locator("body[data-held]").waitFor({state:"attached"});
   assert.ok(await el(p,"propose").isEnabled(),"POLL_BLOCKED_REVIEW");
   await el(p,"propose").click();
   const reason=p===a?"private-A":"private-B";
   await el(p,"reason").fill(reason);
   await release(p);
   await p.locator("body[data-held]").waitFor({state:"detached"});
   assert.equal(await el(p,"reason").inputValue(),reason);
   assert.ok(await el(p,"review").isVisible());
  }
  await Promise.all([a,b].map(p=>p.evaluate(()=>{document.body.dataset.delay="yes"})));
  for(const p of [a,b]){
   await p.locator("body[data-held=pending]").waitFor({state:"attached"});
   assert.ok(await el(p,"yes").isEnabled()&&await el(p,"no").isEnabled());
  }
  await Promise.all([el(a,"yes").click(),el(b,"no").click()]);
  for(const p of [a,b]){
   await el(p,"status").filter({hasText:"Décision enregistrée"}).waitFor();
   await release(p);
   assert.equal(await el(p,"status").innerText(),"Décision enregistrée");
   assert.ok(await el(p,"review").isHidden());
  }
  const texts=await Promise.all([a,b].map(p=>el(p,"feed").innerText()));
  const verdict=t=>t.match(/Simulation validée|Proposition refusée/g);
  assert.equal(verdict(texts[0])?.length,1);
  assert.deepEqual(verdict(texts[0]),verdict(texts[1]));
  assert.ok(!texts[0].includes("private-B")&&!texts[1].includes("private-A"));
  assert.equal(texts.filter(t=>t.includes("private-")).length,1);
  console.log("GAMMA_DELAYED_HITL_PASS");
 }finally{await ctx.close();}
};
