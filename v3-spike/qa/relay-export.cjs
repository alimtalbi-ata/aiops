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
    assert.equal(await get('link-steps').locator('button').count(),7);
    for(const [i,title] of ['Demande','Canal','Reprise','Avis IA','Décision','Retour','Relecture'].entries()){
     if(i)await click('link-next');
     const img=get('link-image');
     await img.evaluate(el=>el.decode());
     assert.equal(await img.getAttribute('data-ticket'),'archive');
     assert.ok((await get('link-title').innerText()).includes(title));
     assert.match(await get('link-source').innerText(),/53148320598/);
     assert.equal(await get('link-next').isHidden(),i===6);
     const hash=await img.evaluate(async el=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(el.src)))).join("."));
     images.add(hash);
    }
    await click('link-relay');
    assert.equal(await get('link-image').getAttribute('data-ticket'),String(id));
    await click("link-view-2");
    const fs=require("node:fs"),uid="gamma-s3-"+id;
    const [download]=await Promise.all([page.waitForEvent("download"),get("link-export").locator("a").click()]);
    assert.equal(download.suggestedFilename(),uid+".json");
    const raw=fs.readFileSync(await download.path());
    assert.ok(raw.equals(fs.readFileSync("noc/"+uid+".json")));
    const board=JSON.parse(raw);
    assert.equal(board.uid,uid);
    assert.equal(board.version,2);
    assert.equal(board.panels.length,8);
    const photo=await get("link-image").getAttribute("src");
    assert.ok(Buffer.from(photo.split(",")[1],"base64").equals(fs.readFileSync("demo-shots/"+uid+".png")));
    console.log("NATIVE_GRAFANA_DOWNLOAD_PASS",width,id);
   }
   assert.equal(images.size,21);assert.deepEqual(errors,[]);
   console.log('OFFLINE_RELAY_PASS',width,height,images.size);
   await page.goto(pathToFileURL(process.env.RUNNER_TEMP+'/dossiers.html').href);
   const bot=id=>page.locator("#gamma-assistant #"+id),tap=id=>bot(id).click();
   const cases=require(process.cwd()+"/copilot/incidents.json");
   const screens=new Set(),bookmarks=[];
   async function save(p,control,name){
    const [download]=await Promise.all([p.waitForEvent("download"),control.click()]);
    assert.equal(download.suggestedFilename(),name);
    return require("node:fs").readFileSync(await download.path());
   }
   async function verifyCSV(p,getField,id,after){
    const c=cases[id],key=after?"after":"during";
    assert.ok(await getField("phase-board").isHidden());
    assert.equal(await getField("phase-board").getAttribute("href"),null);
    const bytes=await save(p,getField("phase-download"),"GLPI-"+id+"-"+c.run+"-"+key+".csv");
    const rows=bytes.toString().trimEnd().split("\r\n").map(line=>line.slice(1,-1).split('","'));
    assert.deepEqual(rows.shift(),["ticket","scenario","run","incident","evidence","phase","object","http","duration_ms"]);
    assert.deepEqual(rows,(after?["during","after"]:["during"]).flatMap(phase=>c[phase].map(([obj,status,ms])=>
     [String(id),c.scenario,c.run,c.incident,c.evidence,phase,obj,String(status),ms.toFixed(3)])));
   }
   async function dashboard(id,after,snapshot=false){
    const c=cases[id],samples=after?c.after:c.during;
    await tap("noc-open");
    const board=bot("noc-s3");
    await board.waitFor();
    await verifyCSV(page,bot,id,after);
    assert.ok((await bot("phase-caption").innerText()).includes(c.evidence));
    assert.ok((await bot("noc-origin").innerText()).includes("Nº "+id));
    assert.equal(await bot("phase-assets").locator('[data-asset="after"]').count(),after?1:0);
    const fmt=n=>n.toFixed(3).replace(".",",")+" ms";
    assert.ok(await bot("noc-metrics").evaluate(grid=>grid.children.length===3&&[...grid.children].every(card=>card.getBoundingClientRect().right<=grid.getBoundingClientRect().right+1&&card.scrollWidth<=card.clientWidth+1)));
    const stats=await bot("noc-metrics").locator("strong").allInnerTexts();
    assert.deepEqual(stats,[samples.filter(r=>r[1]===200).length+" / "+samples.length,
     fmt(Math.max(...samples.map(r=>r[2]))),id===4?samples.filter(r=>r[2]>=500).length+" / 3":samples.length+" / 3"]);
    const rows=bot("phase-measures").locator("tbody tr");
    assert.equal(await rows.count(),3);
    for(const [index,sample] of c.during.entries()){
     const row=rows.nth(index),values=after?[sample,c.after.find(r=>r[0]===sample[0])]:[sample];
     assert.equal(await row.locator("td").first().innerText(),sample[0]);
     assert.deepEqual(await row.locator("td:nth-child(2) span").allInnerTexts(),values.map(r=>r?String(r[1]):"—"));
     assert.deepEqual(await row.locator("td:last-child span").allInnerTexts(),values.map(r=>r?fmt(r[2]):"Non mesuré"));
     const bars=await row.locator(".noc-track i").evaluateAll(nodes=>nodes.map(b=>b.getBoundingClientRect().width/b.parentElement.getBoundingClientRect().width));
     assert.equal(bars.length,values.filter(Boolean).length);
     bars.forEach((v,n)=>assert.ok(Math.abs(v-values[n][2]/(id===4?1000:15))<.001));
     assert.equal(await row.locator("em").count(),id===4?values.length:0);
    }
    assert.ok(await bot("phase-stage").evaluate(s=>s.scrollWidth<=s.clientWidth+1&&s.scrollHeight<=s.clientHeight+1));
    if(snapshot&&process.env.NOC_OUT)await page.screenshot({path:process.env.NOC_OUT+"/"+width+"-"+id+"-"+(after?"comparison":"incident")+".png",animations:"disabled"});
    await tap("noc-mode");assert.ok(await board.locator(".noc-graph").first().isHidden());
    await tap("noc-mode");await bot("phase-assets").locator('[data-asset="grafana"]').click();
    assert.ok(await board.isHidden());await bot("phase-image").evaluate(el=>el.decode());
    const fs=require("node:fs"),uid="gamma-s3-"+id;
    assert.ok((await save(page,bot("phase-board"),uid+".json")).equals(fs.readFileSync("noc/"+uid+".json")));
    assert.ok((await save(page,bot("phase-download"),"GLPI-"+id+"-"+c.run+"-grafana.png")).equals(fs.readFileSync("demo-shots/"+uid+".png")));
    await bot("phase-assets").locator('[data-asset="during"]').click();
    assert.ok(await bot("phase-board").isHidden());
    assert.equal(await bot("phase-board").getAttribute("href"),null);
    await tap("phase-return");
   }
   async function review(id,count,last){
    const report=await bot("case-report").innerText();
    await tap("summary-replay");
    const position=bot("review-position"),row=bot("summary-list").locator("article");
    assert.equal(await position.getAttribute("max"),String(count-1));
    assert.ok(await bot("review-prev").isDisabled());
    for(let i=0;i<count;i++){
     if(i)await tap("review-next");
     assert.equal(await position.inputValue(),String(i));
     assert.ok((await row.innerText()).includes(cases[id].evidence));
     assert.ok(report.includes(await row.locator("span").textContent()));
     if(i<count-1)assert.equal(await bot("review-next-step").innerText(),"");
    }
    assert.ok(await bot("review-next").isDisabled());
    assert.ok((await row.innerText()).includes(last));
    assert.ok((await bot("review-next-step").innerText()).startsWith("Suite"));
    const [download]=await Promise.all([page.waitForEvent("download"),tap("route-save")]);
    const raw=require("node:fs").readFileSync(await download.path(),"utf8");
    assert.doesNotMatch(raw,/Justification locale|Brouillon privé|Tester le précontrôle|Confirmer le périmètre|Astreinte SRE/);
    const bookmark=JSON.parse(raw);
    assert.equal(bookmark.position,count-1);
    assert.equal(bookmark.ticket,id);
    assert.deepEqual(Object.keys(bookmark).sort(),["events","evidence","format","incident","position","run","source","ticket","times"]);
    bookmarks.push(bookmark);
    await tap("summary-proof");
    assert.ok((await bot("phase-origin").innerText()).includes("GLPI nº "+id));
    assert.equal(await bot("phase-assets").locator('[data-asset="after"]').count(),count===10?1:0);
    await tap("phase-return");
    await tap("review-prev");await tap("summary-ai");await tap("summary-replay");
    assert.equal(await position.inputValue(),String(count-2));
    await position.press("Home");assert.equal(await position.inputValue(),"0");
    assert.equal(await bot("case-report").innerText(),report);
   }
   for(const id of [2,3,4]){
    if(id!==2)await tap("pick-"+id);
    const c=cases[id];
    async function inspect(phase,key){
     assert.equal(await bot("phase-"+phase).getAttribute("aria-pressed"),"true");
     const before=await bot("case-state").innerText();
     await tap("phase-card");
     await bot("phase-view").waitFor();
     assert.equal(await bot("phase-assets").locator("button").first().getAttribute("data-asset"),key);
     for(const btn of await bot("phase-assets").locator("button").all()){
      await btn.click();
      const caption=await bot("phase-caption").innerText();
      assert.ok(caption.includes(c.run)&&caption.includes(c.evidence));
      const asset=await btn.getAttribute("data-asset");
      if(asset==="decision"){
       const png=await save(page,bot("phase-download"),"GLPI-"+id+"-"+c.run+"-decision.png");
       assert.ok(png.equals(Buffer.from((await bot("phase-image").getAttribute("src")).split(",")[1],"base64")));
       assert.ok(await bot("phase-board").isHidden());
       const receipt=require(process.env.RUNNER_TEMP+"/review-"+id+".json");
       assert.equal(phase,9);
       assert.equal(receipt.version,"1.5.1");
       assert.ok(caption.includes(receipt.decision)&&caption.includes(receipt.channel)&&caption.includes("53148320598"));
      }
      if(["during","after"].includes(asset)){
       assert.equal(await bot("phase-measures").locator("tbody tr").count(),c[asset].length);
       assert.equal(await bot("phase-image").isVisible(),false);
      }else{
       await bot("phase-image").evaluate(el=>el.decode());
       assert.ok(await bot("phase-image").isVisible());
       screens.add(await bot("phase-image").evaluate(async el=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(el.src)))).join(".")));
      }
     }
     if(phase===0){
      await tap("phase-zoom");
      assert.equal(await bot("phase-zoom").innerText(),"Ajuster");
      await page.keyboard.press("Escape");
     }else await tap("phase-return");
     await bot("phase-view").waitFor({state:"hidden"});
     assert.equal(await bot("case-state").innerText(),before);
     assert.equal(await bot("phase-"+phase).getAttribute("aria-pressed"),"true");
    }
    await dashboard(id,false,true);
    await inspect(0,"ticket");await tap("take");
    await inspect(1,"grafana");await tap("investigate");
    await inspect(2,"during");await tap("collect");await tap("attach");
    await inspect(3,"audit");await tap("qualify");await tap("send-request");
    await bot("reply-by").fill("LAB");
    await bot("reply").fill("Brouillon privé "+id);
    await inspect(4,"request");
    assert.equal(await bot("reply").inputValue(),"Brouillon privé "+id);
    await tap("respond");await inspect(5,"resume");await tap("submit-plan");
    await bot("judge").fill("Décideur LAB");
    const reason="Justification locale "+id+" <b>privée</b>";
    await bot("why").fill(reason);
    await inspect(6,"resume");
    assert.equal(await bot("why").inputValue(),reason);
    if(id===3){
     await tap("deny-plan");
     await tap("phase-8");assert.equal(await bot("phase-card").count(),0);
     await tap("phase-9");
    }else{
     await tap("accept-plan");await inspect(7,"resume");await tap("simulate");
     await inspect(8,"after");await tap("verify-health");await tap("finish");
    }
    const report=await bot("case-report").innerText();
    await inspect(9,"journal");
    assert.equal(await bot("case-report").innerText(),report);
    assert.ok(report.includes("Justification locale "+id));
    const panel=bot("summary-panel");
    assert.ok(await panel.evaluate(el=>el.scrollHeight<=el.clientHeight+1&&el.scrollWidth<=el.clientWidth+1));
    assert.ok((await panel.innerText()).includes(reason));
    const relay=require(process.env.RUNNER_TEMP+"/review-"+id+".json");
    assert.equal(await panel.locator(".pair b").last().innerText(),relay.decision);
    for(const [section,count,assets] of [
     ["hitl",3,["request","resume","decision","return","readback"]],
     ["ai",4,["audit","during","grafana"]],
     ["chat",5,["channel","resume","audit","decision"]],
     ["health",1,id===3?["during"]:["after","during"]]
    ]){
     await tap("summary-"+section);
     const list=bot("summary-list");
     assert.equal(await list.locator("article").count(),count);
     assert.equal((await list.innerText()).includes(reason),section==="hitl");
     if(section==="chat")assert.ok((await panel.innerText()).includes("#"+relay.channel));
     if(section==="ai")assert.ok((await list.innerText()).includes(c.evidence));
     await tap("summary-proof");
     assert.deepEqual(await bot("phase-assets").locator("button").evaluateAll(bs=>bs.map(b=>b.dataset.asset)),assets);
     assert.ok((await bot("phase-caption").innerText()).includes(c.run));
     await tap("phase-return");
     assert.equal(await bot("summary-"+section).getAttribute("aria-pressed"),"true");
     assert.equal(await bot("case-report").innerText(),report);
    }
    await dashboard(id,id!==3,id!==3);
    await review(id,id===3?8:10,id===3?"Refus":"PASS");
   }
   await page.reload();
   for(const id of [2,3,4]){
    if(id!==2)await tap("pick-"+id);
    for(const action of ["take","investigate","collect","attach","qualify","send-request"])await tap(action);
    if(id===2)await tap("escalate");
    else{
     await bot("reply-by").fill("LAB");await bot("reply").fill("Confirmer le périmètre");
     await tap("respond");await tap("submit-plan");
     await bot("judge").fill("LAB");await bot("why").fill("Tester le précontrôle");
     await tap("accept-plan");
     if(id===3){
      await tap("simulate");await tap("verify-health");await tap("finish");
      await dashboard(id,true,true);continue;
     }
     await tap("simulate-failure");
    }
    const report=await bot("case-report").innerText();
    assert.ok(report.includes("Contrôle de santé historique · Non effectué"));
    assert.ok(report.includes(id===2?"Aucune autorisation":"Échec simulé avant modification"));
    await dashboard(id,false);
    await review(id,id===2?6:9,id===2?"Sans réponse":"État inchangé");
    await tap("summary-health");await tap("summary-proof");
    assert.deepEqual(await bot("phase-assets").locator("button").evaluateAll(bs=>bs.map(b=>b.dataset.asset)),["during"]);
    await tap("phase-return");
   }
   console.log("NOC_S3_PASS",width,height,9);
   console.log("CASE_HISTORY_PASS",width,height,5);
   assert.equal(screens.size,30);assert.deepEqual(errors,[]);
   console.log("PHASE_VIEWER_PASS",width,height,screens.size);
   console.log("DECISION_REVIEW_PASS",width,height,12);
   await page.close();
   const fresh=await browser.newPage({viewport:{width,height},offline:true});
   fresh.setDefaultTimeout(5000);
   fresh.on("pageerror",err=>errors.push(err.message));
   fresh.on("request",req=>{if(/^https?:/.test(req.url()))errors.push("external request")});
   await fresh.goto(pathToFileURL(process.env.RUNNER_TEMP+"/dossiers.html").href);
   const field=id=>fresh.locator("#gamma-assistant #"+id),clickField=id=>field(id).click();
   const loadFile=async raw=>{
    const [chooser]=await Promise.all([fresh.waitForEvent("filechooser"),clickField("route-load")]);
    await chooser.setFiles({name:"case.json",mimeType:"application/json",buffer:Buffer.from(raw)});
   };
   let current=2;
   for(const mark of bookmarks){
    if(current!==mark.ticket){await clickField("pick-"+mark.ticket);current=mark.ticket;}
    await field("owner").fill("Brouillon conservé "+current);
    const state=await field("case-state").innerText();
    await loadFile(JSON.stringify(mark));
    await field("route-reader").waitFor();
    const selected=field("route-reader").locator('[aria-current="step"]');
    assert.ok((await selected.innerText()).includes(mark.events.at(-1)));
    assert.ok((await field("route-source").innerText()).includes(mark.evidence));
    await clickField("route-proof");
    await field("phase-view").waitFor();
    assert.equal(await field("phase-assets").locator('[data-asset="after"]').count(),mark.events.length===10?1:0);
    await clickField("phase-return");
    await field("route-reader").locator("li button").nth(2).click();
    await clickField("route-proof");
    await field("noc-s3").waitFor();
    await verifyCSV(fresh,field,current,false);
    assert.ok((await field("noc-origin").innerText()).includes("Nº "+current));
    assert.ok((await field("phase-caption").innerText()).includes(mark.evidence));
    assert.equal(await field("phase-assets").locator('[data-asset="after"]').count(),0);
    assert.equal(await field("phase-measures").locator(".noc-track i").count(),3);
    await clickField("phase-return");
    await field("route-reader").locator("li button").first().click();
    assert.ok((await selected.innerText()).includes("Pris en charge"));
    await clickField("route-close");
    assert.equal(await field("owner").inputValue(),"Brouillon conservé "+current);
    assert.equal(await field("case-state").innerText(),state);
    assert.equal(await field("case-report").count(),0);
   }
   await clickField("pick-3");
   const m=bookmarks[1];
   const bad=[bookmarks[0],{...m,run:"wrong"},{...m,evidence:"wrong"},{...m,source:"wrong"},
    {...m,position:999},{...m,events:[...m.events,"PASS"],times:[...m.times,m.times.at(-1)]},
    {...m,times:m.times.slice().reverse()},{...m,production_authorized:true},{...m,events:["<script>"]}];
   for(const input of [...bad.map(v=>JSON.stringify(v)),"{"," ".repeat(8193)]){
    await loadFile(input);
    await field("route-error").filter({hasText:"incompatible"}).waitFor();
    assert.equal(await field("route-reader").isVisible(),false);
   }
   assert.deepEqual(errors,[]);
   console.log("CASE_EXPORT_PASS",width,height,bookmarks.length);
   console.log("BOOKMARK_PASS",width,height,bookmarks.length,bad.length+2);
   await fresh.close();
  }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
