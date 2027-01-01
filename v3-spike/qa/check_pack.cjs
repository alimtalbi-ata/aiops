const {chromium}=require("playwright"),assert=require("node:assert/strict");
const fs=require("node:fs"),{pathToFileURL,fileURLToPath}=require("node:url");
(async()=>{
 const browser=await chromium.launch({channel:"chrome"});
 try{
  for(const [width,height] of [[1440,900],[1920,1080]]){
   const page=await browser.newPage({offline:true,viewport:{width,height}});
   const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
   page.setDefaultTimeout(7500);
   await page.goto(pathToFileURL("Studio/index.html").href);
   const film=page.locator("#film");
   for(const [i,count] of [29,25,28,24,26].entries()){
    await page.locator("#list button").nth(i).click();
    await page.waitForFunction(()=>document.querySelector("video").readyState>=2&&!document.querySelector("#marks button").disabled);
    const marks=page.locator("#marks button");
    assert.equal(await marks.count(),count);
    assert.equal(await page.locator("#events article").count(),9);
    assert.equal(await page.locator("#events article b").filter({hasText:"Mattermost"}).count(),5);
    for(const url of await page.locator("a").evaluateAll(links=>links.map(a=>a.href)))assert.ok(fs.existsSync(fileURLToPath(url)));
    await marks.nth(10).click();
    await page.waitForFunction(()=>film.currentTime>1&&!film.seeking);
    await marks.last().click();
    await page.waitForFunction(()=>film.currentTime>=film.duration-0.2&&!film.seeking);
    await marks.first().click();
    await page.waitForFunction(()=>film.currentTime<0.2&&!film.seeking);
    await film.evaluate(v=>v.play());
    await page.waitForFunction(()=>film.currentTime>0.1);
    await film.evaluate(v=>v.pause());
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   for(const link of ["GAMMA-Preuves-S3.html","twin/GAMMA-43-incidents.html"]){
    await page.locator('a[href="'+link+'"]').click();
    await page.waitForURL("**/"+link);
    assert.ok((await page.title()).length>0);
    await page.goBack();
   }
   assert.deepEqual(errors,[]);
   console.log("STUDIO_TWIN_PACK_PASS",width,height);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
