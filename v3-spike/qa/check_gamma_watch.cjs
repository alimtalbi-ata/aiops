"use strict";
const {chromium}=require("playwright"),fs=require("node:fs"),a=require("node:assert/strict");
const dir=require("node:path").resolve(process.argv[2]);
(async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1040},acceptDownloads:true});
  const errors=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
  await page.context().setOffline(true);
  await page.goto(require("node:url").pathToFileURL(dir+"/GAMMA-Supervision-P061.html").href);
  await page.screenshot({path:dir+"/desktop.png",fullPage:true});
  for(let i=0;i<3;i++){
   await page.selectOption("#run",String(i));
   await page.click("#benefit");
   const before=await page.locator("#panel small").first().innerText(),tick=await page.inputValue("#slider");
   a.equal(await page.locator("#check").count(),1);
   await page.uncheck("#history");
   a.equal(await page.inputValue("#slider"),tick);a.equal(await page.locator("#panel small").first().innerText(),before);
   a.equal(await page.locator("#check").count(),0);
   await page.check("#history");a.equal(await page.locator("#check").count(),1);
   a.equal(await page.locator("#panel small").first().innerText(),before);
   const checked=await page.evaluate(i=>{
    const d=JSON.parse(document.querySelector("#data").textContent),s=GammaWatch.monitor(d.rules,d.campaigns[i].history);
    const slider=document.querySelector("#slider");
    return d.campaigns[i].frames.filter((f,j)=>{
     slider.value=j+1;slider.dispatchEvent(new Event("input"));
     const rows=s(f),items=document.querySelectorAll("#list .item");
     if(rows.length!==items.length)return false;
     const card=document.querySelector("#panel"),check=card.querySelector("#check");
     if(!rows.length)return !check;
     const first=items[0].innerText;
     return rows.some(r=>first.includes(r.rule.resource.replace("NODE-CI-ENT-",""))&&
       card.innerText.includes(r.rule.metric)&&(check?.textContent??null)===r.guide);
    }).length;
   },i);
   a.equal(checked,120);
   for(const id of ["missing","conflict","guide"]){
    await page.click("#"+id);a.equal(await page.locator("#check").count(),Number(id==="guide"));
    const pending=page.waitForEvent("download");await page.click("#export");
    const result=JSON.parse(fs.readFileSync(await (await pending).path()));
    a.equal(result.state,({guide:"GUIDE",missing:"MISSING_BEFORE",conflict:"CONFLICT"})[id]);
    a.deepEqual([result.production_authorized,result.action_authorized,result.worker_submissions,result.root_cause],[false,false,0,"UNKNOWN"]);
   }
  }
  await page.click("#reset");await page.click("#play");
  await page.waitForFunction(()=>Number(document.querySelector("#slider").value)>1);
  await page.click("#play");await page.click("#prev");await page.click("#next");
  await page.fill("#query","zzzxxxx");a.equal(await page.locator("#results h3").count(),0);
  await page.fill("#query","verrou SQL");a.match(await page.locator("#results h3").first().innerText(),/SQL/);
  await page.click("#guide");
  for(const width of [1440,390]){
   await page.setViewportSize({width,height:900});
   a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await page.screenshot({path:dir+"/mobile.png",fullPage:true});
  await page.goto(require("node:url").pathToFileURL(dir+"/GAMMA-Reprise-P062.html").href);
  for(const width of [390,1280]){
    await page.setViewportSize({width,height:900});
    for(const mode of ["cold","stale","resumed"]){
      await page.locator('label[for="'+mode+'"]').click();
      const card=page.locator("article:visible");
      a.equal(await card.count(),1);
      a.equal(await card.getAttribute("class"),mode);
      a.equal((await card.innerText()).includes("Comparer les refus"),mode==="resumed");
      a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.click("summary");
    a.ok(await page.locator("details p").first().isVisible());
    a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.screenshot({path:dir+"/restart-"+width+".png",fullPage:true});
    await page.click("summary");
  }
  console.log("RESTART_CHROMIUM_PASS 6 views");
  const input=JSON.parse(fs.readFileSync(dir+"/watch.json"));
  const watch=require("./gamma_watch.js");
  let missing=0;
  const counts=input.campaigns.map(c=>{
    const rows=c.frames.flatMap(watch.monitor(input.rules,c.history)).filter(r=>r.state==="MISSING_BEFORE");
    missing+=rows.length;
    return rows.filter(r=>r.rule.resource==="NODE-CI-ENT-STORAGE-PAR"&&r.rule.metric==="capacity_used").length;
  });
  a.equal(missing,551);a.deepEqual(counts,[2,5,3]);
  await page.goto(require("node:url").pathToFileURL(dir+"/GAMMA-Collecte-P063.html").href);
  for(const width of [390,1280]){
    await page.setViewportSize({width,height:900});
    for(const [j,count] of counts.entries()){
      await page.selectOption("#run",String(j));
      a.equal(await page.locator("#steps button").count(),count);
      for(let i=0;i<count;i++){
        await page.locator("#steps button").nth(i).click();
        a.equal(await page.locator("#percent").innerText(),"93,75 %");
        await page.uncheck("#early");
        a.equal(await page.locator("#title").innerText(),"Conseil suspendu");
        a.equal(await page.locator("#before").innerText(),"Absente");
        await page.check("#early");
        a.equal(await page.locator("#title").innerText(),"Contrôle proposé");
        a.ok((await page.locator("#source").innerText()).endsWith("t1 et t"+(i+2)));
        a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
    }
    await page.screenshot({path:dir+"/capacity-"+width+".png",fullPage:true});
  }
  console.log("CAPACITY_CHROMIUM_PASS 40 views");
  await page.goto(require("node:url").pathToFileURL(dir+"/GAMMA-Mesures-P064.html").href);
  const rates=JSON.parse(fs.readFileSync(dir+"/rates.json"));
  a.ok(rates.measured.cpu&&rates.measured.cpu.total>0);
  a.equal(await page.locator("#object").innerText(),"0 % → 20 %");
  const expected=rates.trials.map((t,i)=>{
    const c=input.campaigns[i%3];
    return c.frames.flatMap(watch.monitor(input.rules,c.history)).filter(r=>r.state==="MISSING_BEFORE"&&
      r.rule.resource===t.asset&&r.rule.metric===t.metric).length;
  });
  a.deepEqual(expected,[6,8,4,5,10,3]);
  for(const width of [390,1280]){
    await page.setViewportSize({width,height:900});
    for(const [j,count] of expected.entries()){
      await page.selectOption("#run",String(j));
      a.equal(await page.locator("#steps button").count(),count);
      for(let i=0;i<count;i++){
        await page.locator("#steps button").nth(i).click();
        await page.uncheck("#early");
        a.equal(await page.locator("#title").innerText(),"Conseil suspendu");
        await page.check("#early");
        a.equal(await page.locator("#advice").innerText(),rates.trials[j].rows[i+1].guide);
        a.ok((await page.locator("#source").innerText()).endsWith("t1 et t"+(i+2)));
        a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
    }
    await page.screenshot({path:dir+"/rates-"+width+".png",fullPage:true});
  }
  console.log("RATES_CHROMIUM_PASS 144 views");
  await page.goto(require("node:url").pathToFileURL(dir+"/GAMMA-Console-P065.html").href);
  for(const width of [390,1280]){
    await page.setViewportSize({width,height:900});
    for(const i of [0,2,1]){
      await page.locator("#timeline button").nth(i).click();
      for(const j of [1,2,3,0]){
        await page.locator("#tabs button").nth(j).click();
        const body=await page.locator("#panel").innerText();
        if(j===0)a.ok(body.includes(i===1?"40 %":"0 %"));
        if(j===1)a.ok(body.includes("HTTP 404 × "+(i===1?4:0)));
        if(j===2)a.ok(body.includes("Cause racine non établie"));
        if(j===3)a.ok(body.includes("Aucune commande transmise"));
        a.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      const pending=page.waitForEvent("download");await page.click("#export");
      const file=JSON.parse(fs.readFileSync(await (await pending).path()));
      a.deepEqual([file.history.length,file.selected,file.action_authorized,file.worker_submissions],[i+1,i+1,false,0]);
    }
    await page.screenshot({path:dir+"/console-"+width+".png",fullPage:true});
    await page.click("#panel button");a.equal(await page.locator("#panel table").count(),1);
  }
  console.log("CONSOLE_CHROMIUM_PASS 24 views 6 exports");
  a.deepEqual(errors,[]);console.log("WATCH_CHROMIUM_PASS 360 frames 9 exports");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
