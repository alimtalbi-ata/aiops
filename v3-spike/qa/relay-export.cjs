const {chromium}=require('playwright'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 try{
  for(const [width,height] of [[1920,1080],[1440,900]]){
   const page=await browser.newPage({viewport:{width,height},offline:true});
   const errors=[],images=new Set();
   page.on('pageerror',err=>errors.push(err.message));
   page.on('request',req=>{if(/^https?:/.test(req.url()))errors.push('external request')});
   page.setDefaultTimeout(5000);
   await page.goto(pathToFileURL(process.env.RUNNER_TEMP+'/relay.html').href);
   const get=id=>page.locator('#'+id),click=id=>get(id).click();
   for(const [tab,id] of [[0,2],[3,3],[1,4]]){
    if(tab)await click('link-'+tab);
    assert.ok((await get('link-record').innerText()).includes('nº '+id));
    assert.equal(await get('link-steps').locator('button').count(),6);
    for(const [i,title] of ['Demande','Canal','Reprise','Avis IA','Retour','Relecture'].entries()){
     if(i)await click('link-next');
     const img=get('link-image');
     await img.evaluate(el=>el.decode());
     assert.equal(await img.getAttribute('data-ticket'),'archive');
     assert.ok((await get('link-title').innerText()).includes(title));
     assert.match(await get('link-source').innerText(),/53028036321/);
     assert.equal(await get('link-next').isHidden(),i===5);
     const hash=await img.evaluate(async el=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(el.src)))).join("."));
     images.add(hash);
    }
    await click('link-relay');
    assert.equal(await get('link-image').getAttribute('data-ticket'),String(id));
   }
   assert.equal(images.size,18);assert.deepEqual(errors,[]);
   console.log('OFFLINE_RELAY_PASS',width,height,images.size);
   await page.close();
  }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
