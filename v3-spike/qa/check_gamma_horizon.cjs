"use strict";
const {chromium}=require("playwright");
const path=require("node:path"), fs=require("node:fs"), assert=require("node:assert/strict");
const dir=path.resolve(process.argv[2]);
const url=require("node:url").pathToFileURL(path.join(dir,"GAMMA-Triage-LAB.html")).href;
const data=JSON.parse(fs.readFileSync(path.join(dir,"triage.json"),"utf8"));
(async()=>{
  const browser=await chromium.launch();
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1040},acceptDownloads:true});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(r.url()!==url&&!r.url().startsWith("blob:"))errors.push("unexpected request");});
    await page.route("**/*",route=>(route.request().url()===url||route.request().url().startsWith("blob:"))?route.continue():route.abort());
    page.setDefaultTimeout(7500);
    const get=id=>page.locator("#"+id), tab=k=>page.locator('[data-variant="'+k+'"]');
    const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
    const report=async button=>{
      const [d]=await Promise.all([page.waitForEvent("download"),get(button).click()]);
      const record=JSON.parse(fs.readFileSync(await d.path(),"utf8"));
      await d.delete();return record;
    };
    await page.goto(url);
    await get("citations").locator("button").first().waitFor();
    assert.equal(await get("list").locator("button").count(),59);
    await page.screenshot({path:path.join(dir,"desktop.png"),fullPage:true});
    const check=await page.evaluate(()=>{
      const stats=JSON.parse(document.getElementById("context").textContent);
      const get=id=>document.getElementById(id);
      let views=0, cited=0, models=0, local=0, notes=0;
      for(const [index,sample] of stats.samples.entries()){
        get("list").children[index].click();
        const a=sample.window.signals[0],rule=stats.rules.find(r=>r.resource===a.resource&&r.metric===a.metric);
        if(get("next").textContent!==rule.guide||get("title").textContent!==rule.title)throw Error("wrong guide");
        if(get("study").hidden!==(!stats.study||sample.group!=="E10"))throw Error("incorrect study");
        if(rule.paths.length===0){
          if(!get("paths").textContent.includes("Aucun chemin technique"))throw Error("unsupported impact");
          if(rule.nearby.some(x=>x.kind==="access")&&!get("paths").textContent.includes("Accès individuel"))
            throw Error("missing user scope");
          local++;
        }
        if(sample.group==="E10"){
          for(const row of sample.window.signals.filter(x=>x.message)){
            if(!get("timeline").textContent.includes(row.message)||
               !Array.from(get("timeline").querySelectorAll("summary")).some(el=>el.textContent.includes(sample.summaries[row.phase])))
              throw Error("lost source log");
            notes++;
          }
        }
        if(!get("study").hidden){
          if(get("history").querySelectorAll("article").length!==2)throw Error("missing peer");
          const filters=Array.from(get("history").querySelectorAll("[data-review]"));
          if(filters.length!==2||filters.some((node,i)=>node.dataset.review!==
             (stats.study.results[sample.key].screening[["ANALYST","CRITIC"][i]]==="MATCH"?"keep":"hold")))
            throw Error("wrong screening");
          models++;
        }
        for(const [mode,state] of Object.entries({original:"GUIDE",missing:"MISSING_DURING",conflict:"CONFLICT",
                                                duplicate:"GUIDE",normal:"WITHIN",stale:"STALE"})){
          document.querySelector('[data-variant="'+mode+'"]').click();
          const raw=get("raw").value;
          const result=GammaSignalReview.review(raw,stats.rules);
          if(result.state!==state||result.action_authorized||result.root_cause!=="UNKNOWN")throw Error("unsafe result");
          if((get("next").textContent===rule.guide)!==(state==="GUIDE"))throw Error("stale advice");
          if(mode!=="original"&&(!get("study").hidden||get("history").textContent))throw Error("stale votes");
          if(get("citations").children.length!==result.citations.length)throw Error("wrong references");
          for(const [i,id] of result.citations.entries()){
            get("citations").children[i].click();
            if(!Array.from(get("timeline").querySelectorAll("details[open]")).some(el=>el.textContent.includes(id)))
              throw Error("wrong link");
            cited++;
          }
          views++;
        }
      }
      return {views,cited,models,local,notes};
    });
    assert.deepEqual(check,{views:354,cited:236,models:data.study?16:0,local:5,notes:32});
    for(const width of [390,1280]){
      await page.setViewportSize({width,height:900});
      await get("sql").click();
      assert.ok(await fits());
      if(data.study){
        await page.locator("#study > summary").click();
        assert.equal(await page.locator("#history article").count(),2);
        assert.ok(await fits());
      }
      await page.locator("#quick > summary").click();
      await get("observed").fill("non");
      await get("calculate").click();
      assert.match(await get("quickError").innerText(),/deux nombres/);
      await get("observed").fill("40,5");
      await get("calculate").click();
      assert.equal(await get("state").innerText(),"Seuil non franchi");
      assert.ok(await get("study").isHidden());
      const custom=await report("export");
      assert.equal(custom.incident_sha256,null);
      assert.equal(custom.window.signals.length,2);
      assert.equal(custom.window.signals[1].value,40.5);
      assert.equal(custom.review.action_authorized,false);
      assert.ok(await fits());
      await get("localBack").click();
      await get("search").fill("failed_backup_jobs");
      await page.locator("#list button").click();
      await page.locator("#twin > summary").click();
      assert.ok(await fits());
      await get("paths").locator("button").filter({hasText:"OBJECT-LYO"}).click();
      assert.match(await get("title").innerText(),/stockage objet/);
      assert.match(await get("paths").innerText(),/STORAGE-LYO/);
      assert.ok(await fits());
      await get("search").fill("io_latency_ms");
      assert.equal(await page.locator("#list button").count(),1);
      await page.locator("#list button").click();
      assert.match(await get("title").innerText(),/latence du SAN/);
      await tab("conflict").click();
      assert.equal(await get("citations").locator("button").count(),0);
      assert.ok(await fits());
      if(width===390)await page.screenshot({path:path.join(dir,"mobile.png"),fullPage:true});
      await tab("duplicate").click();
      assert.match(await get("dedup").innerText(),/5 reçus · 4 distincts/);
      await get("power").click();
      const original=await report("export");
      assert.equal(original.review.state,"GUIDE");
      assert.equal(original.review.action_authorized,false);
      await get("open").click();
      const input=await report("sample");
      assert.deepEqual(input,original.window);
      input.signals[1].value=310;
      input.signals[2].message="<img src=x onerror=alert(1)>";
      await get("raw").fill(JSON.stringify(input));
      assert.ok(await get("export").isDisabled());
      await get("apply").click();
      assert.equal(await get("state").innerText(),"Seuil non franchi");
      assert.equal(await page.locator("#timeline img").count(),0);
      assert.ok(await get("study").isHidden());
      const changed=await report("export");
      assert.equal(changed.incident_sha256,null);
      assert.equal(changed.review.guide,null);
      assert.ok(await fits());
      await get("open").click();
      await get("raw").fill("{");
      await get("apply").click();
      assert.equal(await get("state").innerText(),"Format à vérifier");
      assert.ok(await get("export").isDisabled());
      await get("restore").click();
      await get("group").selectOption("E10");
      assert.equal(await page.locator("#list button").count(),16);
    }
    assert.deepEqual(errors,[]);
    console.log("HORIZON_CHROME_PASS",check,"two widths, exports, no external requests");
  }finally{await browser.close();}
})().catch(err=>{console.error(err); process.exitCode=1;});
