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
  console.log("GAMMA_COPILOT_SESSION_PASS");
 }finally{await ctx.close();}
};
