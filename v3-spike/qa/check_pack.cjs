const {chromium}=require("playwright"),assert=require("node:assert/strict");
const fs=require("node:fs"),{pathToFileURL,fileURLToPath}=require("node:url");
async function illustratedReport(printer,view){
 const {folder,entries}=view;
 assert.match(folder,/^s3-[234]-(standard|unanswered|precheck)$/);
 const crypto=require("node:crypto");
 const frames=entries.map(({shot,label,detail})=>{
  assert.match(shot.file,/^capture-\d+\.webp$/);
  const bytes=fs.readFileSync("Studio/"+folder+"/"+shot.file);
  assert.equal(crypto.createHash("sha256").update(bytes).digest("hex"),shot.sha256);
  return {shot,label,detail,src:"data:image/webp;base64,"+bytes.toString("base64")};
 });
 // Keep the five original pages and append only the selected replay's frames.
 await printer.addStyleTag({content:`
  @page capture{size:A4 landscape;margin:10mm}
  section.frame{page:capture;break-before:page;height:187mm;display:flex;flex-direction:column}
  .frame header{align-items:center;font-size:10pt;padding:7px 0}
  .frame h1{font-size:18pt;margin:5px 0 12px}
  .frame main{display:grid;grid-template-columns:198mm 1fr;gap:6mm;align-items:start}
  .frame img{width:198mm;display:block;border-radius:4px}
  .frame aside{background:#edf5f6;padding:4mm;border-top:3px solid #08786d}
  .frame p{font-size:9.5pt;line-height:1.32}
  .frame h2{color:#10665e;font-size:11pt}
  .frame footer{margin-top:auto;display:flex;justify-content:space-between;font-size:8pt}
  .frame code{font-size:8pt}
 `});
 await printer.evaluate(async ({frames,meta})=>{
  function put(parent,tag,text){
   const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
  }
  for(const [i,{shot,label,detail,src}] of frames.entries()){
   const page=put(document.body,"section","");page.className="frame";
   const top=put(page,"header","");
   put(top,"span","GAMMA LAB　/　GLPI nº "+meta.ticket+"　·　"+meta.name);
   put(top,"span","CAPTURE　"+(i+1)+" / "+frames.length);
   put(page,"h1",(shot.ms/1000).toFixed(3).replace(".",",")+" s　·　"+shot.label);
   const main=put(page,"main","");
   const img=put(main,"img","");img.alt=label;img.src=src;
   const box=put(main,"aside","");
   put(box,"h2",label);put(box,"p",detail);
   put(page,"small","Temps relatif au début de la vidéo · Suivis GLPI rapprochés par thème · Justifications reconstituées et échanges simulés.");
   const foot=put(page,"footer","");
   put(foot,"span",meta.run+"　/　"+meta.proof);
   put(foot,"code",shot.file+" · SHA-256 source "+shot.sha256);
   await img.decode();
   if(img.naturalWidth!==1920||img.naturalHeight!==1018)throw Error(shot.file);
  }
 },{frames,meta:{ticket:view.ticket,name:view.name,run:view.run,proof:view.proof}});
 assert.equal(await printer.locator("section.frame img").count(),entries.length);
 const pdf=await printer.pdf({preferCSSPageSize:true,printBackground:true});
 const file=folder+"/rapport-illustre.pdf";
 fs.writeFileSync("Studio/"+file,pdf);
 fs.appendFileSync("Studio/SHA256SUMS",crypto.createHash("sha256").update(pdf).digest("hex")+"  "+file+"\n");
 console.log("STUDIO_ILLUSTRATED_PASS",folder,entries.length);
}
function checkReviewRecords(){
 const result={total:0,partial:0,manual:0};
 function refused(fn){
  try{fn()}catch{return}
  throw Error("invalid review accepted");
 }
 for(const row of archiveCatalog){
  const other=archiveCatalog.find(item=>item!==row);
  for(const mode of ["prior","full","rotation","partial"]){
   for(const fmt of mode==="prior"?["initial"]:["initial","inverted","single"]){
    const missing=mode==="partial"?row.focus.missing:null;
    const phases=row.focus.audit.phases.slice(0,2);
    const refs=phases.filter(p=>p.phase!==missing).map(p=>p.evidence_id);
    const make=(choice,ids=refs)=>reviewRecord(row,mode,fmt,choice,"À vérifier",ids);
    const record=make("request");
    const {human_review:human,model_verdicts:models}=record;
    if(validateReview(record)!==row||validateReview(make("escalate"))!==row)throw Error("wrong incident");
    if(record.missing_phase!==missing||human.requested_phase!==missing||human.manual_check!==null)throw Error("request scope");
    if(record.root_cause!=="UNKNOWN"||record.operational_decision!=="DENY"||record.l4!=="HOLD"||
       record.production_authorized!==false||record.authenticated!==false||record.action_authorized!==false)throw Error("authority");
    const choices=fmt==="inverted"?[row.trials.inverted[mode]]:fmt==="single"?row.trials.single[mode]:row.focus.audit.variants[mode];
    if(models.length!==choices.length||models.some((m,i)=>m.role!==(i?"CRITIC":"ANALYST")||
       m.verdict!==choices[i].verdict||JSON.stringify(m.citations)!==JSON.stringify(choices[i].citations)))throw Error("wrong AI role");
    const revision=mode==="prior"?"69baeb2a":fmt==="initial"?"4952b0a7":"0ce58e8c";
    if(!record.source_revision.startsWith(revision))throw Error("source revision");
    refused(()=>make("manual",[refs[0]]));
    refused(()=>make("request",[refs[0],refs[0]]));
    refused(()=>make("request",[other.ids[3]]));
    refused(()=>make("escalate",[row.ids[5]]));
    refused(()=>make("approve"));
    refused(()=>validateReview({...record,action_authorized:true}));
    refused(()=>validateReview({...record,incident_id:other.ids[2]}));
    refused(()=>validateReview({...record,source_revision:"unknown"}));
    refused(()=>validateReview({...record,model_verdicts:[]}));
    refused(()=>validateReview({...record,extra:true}));
    const altered=structuredClone(record);
    altered.human_review.evidence[0].value++;
    refused(()=>validateReview(altered));
    if(missing){
     const hidden=phases.find(p=>p.phase===missing);
     if(human.evidence.length!==1||JSON.stringify(record).includes(hidden.evidence_id)||
        JSON.stringify(record).includes(hidden.payload_hash))throw Error("masked signal");
     refused(()=>make("request",[hidden.evidence_id]));
     refused(()=>make("manual",row.ids.slice(3,5)));
     result.partial++;
    }else if(mode!=="prior"&&!row.focus.included){
     refused(()=>make("manual"));
    }else{
     const manual=make("manual");
     if(validateReview(manual)!==row||manual.human_review.manual_check!==row.focus.audit.expected)throw Error("manual reference");
     result.manual++;
    }
    result.total++;
   }
  }
 }
 refused(()=>reviewRecord(archiveCatalog[0],"prior","single","request","Test",[archiveCatalog[0].ids[3]]));
 refused(()=>reviewRecord(s3Catalog[0],"full","initial","request","Test",[s3Catalog[0].ids[3]]));
 return result;
}

function checkFollowupRecords(){
 const result={archived:0,unanswered:0,manual:0};
 function refused(fn){
  try{fn()}catch{return}
  throw Error("invalid followup accepted");
 }
 for(const row of archiveCatalog){
  const phases=row.focus.audit.phases.slice(0,2);
  const missing=phases.find(p=>p.phase===row.focus.missing);
  const original=phases.find(p=>p!==missing);
  for(const fmt of ["initial","inverted","single"]){
   const first=reviewRecord(row,"partial",fmt,"request","Besoin de la mesure",[original.evidence_id]);
   const complete=(choice="escalate",format=fmt,mode="full")=>reviewRecord(row,mode,format,choice,"Lecture complète",row.ids.slice(3,5));
   const escalation=reviewRecord(row,"partial",fmt,"escalate","Sans réponse",[original.evidence_id]);
   const unanswered=followupRecord(first,"unanswered",escalation);
   validateFollowup(JSON.parse(JSON.stringify(unanswered)));
   if(unanswered.archived_measurement!==null||JSON.stringify(unanswered).includes(missing.evidence_id)||
      JSON.stringify(unanswered).includes(missing.payload_hash))throw Error("hidden receipt leaked");
   result.unanswered++;
   const retrieved=followupRecord(first,"archived",complete());
   validateFollowup(JSON.parse(JSON.stringify(retrieved)));
   const reply=retrieved.archived_measurement;
   if(reply.evidence_id!==missing.evidence_id||reply.payload_hash!==missing.payload_hash||
      reply.phase!==first.missing_phase||reply.value!==missing.value||reply.occurred_at!==missing.occurred_at||
      retrieved.reassessment.model_verdicts.length!==(fmt==="inverted"?1:2))throw Error("mismatched reply");
   result.archived++;
   if(row.focus.included){
    const manual=followupRecord(first,"archived",complete("manual"));
    validateFollowup(manual);
    result.manual++;
   }else refused(()=>followupRecord(first,"archived",complete("manual")));
   const other=archiveCatalog.find(item=>item!==row);
   const otherDecision=reviewRecord(other,"full",fmt,"escalate","Autre dossier",other.ids.slice(3,5));
   refused(()=>followupRecord(first,"archived",otherDecision));
   refused(()=>followupRecord(first,"archived",escalation));
   refused(()=>followupRecord(first,"unanswered",complete()));
   refused(()=>followupRecord(first,"unanswered",first));
   refused(()=>followupRecord(first,"archived",complete("request")));
   refused(()=>followupRecord(first,"archived",complete("escalate",fmt,"rotation")));
   refused(()=>followupRecord(first,"archived",complete("escalate",fmt==="single"?"initial":"single")));
   refused(()=>followupRecord(first,"archived",reviewRecord(row,"full",fmt,"escalate","Incomplet",[original.evidence_id])));
   refused(()=>followupRecord(complete("request"),"archived",complete()));
   refused(()=>followupRecord(escalation,"archived",complete()));
   refused(()=>validateFollowup({...unanswered,archived_measurement:reply}));
   refused(()=>validateFollowup({...retrieved,outcome:"live"}));
   refused(()=>validateFollowup({...retrieved,action_authorized:true}));
   refused(()=>validateFollowup({...retrieved,archived_measurement:{...reply,value:reply.value+1}}));
   refused(()=>validateFollowup({...retrieved,reassessment:{...retrieved.reassessment,production_authorized:true}}));
   refused(()=>validateFollowup({...retrieved,request:{...first,model_verdicts:[]}}));
  }
 }
 return result;
}

async function checkSanExample(page,width){
 const loc=id=>page.locator("#"+id);
 if(width===1440){
  fs.mkdirSync("Studio/revue",{recursive:true});
  async function capture(name){
   await page.mouse.move(20,20);
   await loc("reviewDialog").evaluate(d=>{d.scrollTop=0;document.activeElement.blur()});
   assert.ok(await loc("reviewDialog").evaluate(d=>d.scrollWidth<=d.clientWidth&&d.scrollHeight<=d.clientHeight+1),
     "Cropped SAN example: "+name);
   const bytes=await page.screenshot({animations:"disabled",caret:"hide"});
   const file="revue/"+name+".png";
   const hash=require("node:crypto").createHash("sha256").update(bytes).digest("hex");
   fs.writeFileSync("Studio/"+file,bytes);
   fs.appendFileSync("Studio/SHA256SUMS",hash+"  "+file+"\n");
  }
  await loc("archivePicker").selectOption("SAN_CAPACITY");
  await loc("trialOpen").click();
  await loc('auditModes [data-mode="partial"]').click();
  await loc("openReview").click();
  await loc("reviewRefs input").check();
  await loc("requestOption input").check();
  await loc("reviewReason").fill("Le volume indique zéro octet libre. Je demande la valeur de référence pour mesurer la baisse et vérifier si elle est récente.");
  await capture("demande");
  await loc("withReading").click();
  await loc("reviewRefs input").first().check();
  await loc("manualReview").check();
  await loc("reviewReason").fill("L’espace libre passe de 2 Gio à zéro en 30 secondes. Je propose de vérifier les allocations et les instantanés avant d’attribuer une cause.");
  await capture("mesure");
  await loc("backToRequest").click();
  await loc("noReply").click();
  await loc('reviewForm input[value="escalate"]').check();
  await loc("reviewReason").fill("Sans référence, la variation reste inconnue. Je sollicite l’équipe stockage pour contrôler l’historique du volume.");
  await capture("attente");
  await loc("closeReview").click();
  await loc("closeAudit").click();
 }
 await loc("sanExample summary").click();
 await page.waitForFunction(()=>[...document.querySelectorAll("#sanSteps img")].every(i=>i.naturalWidth===1440&&i.naturalHeight===900));
 assert.equal(await loc("sanSteps img").count(),3);
 await loc("startSAN").click();
 assert.match(await loc("reviewScope").textContent(),/SAN_CAPACITY.*Mesure retirée.*Champ unique/);
 assert.equal(await loc("reviewReason").inputValue(),"");
 assert.equal(await loc("reviewForm input:checked").count(),0);
 await loc("closeReview").click();
 await loc("closeAudit").click();
 console.log("STUDIO_SAN_EXAMPLE_PASS",width);
}
async function checkReviewUI(page,width,height){
 const loc=id=>page.locator("#"+id);
 const choice=value=>page.locator('#reviewForm input[value="'+value+'"]');
 const refs=loc("reviewRefs").locator("input");
 const submit=loc("saveReview");
 const why="Mesure à confirmer <test> & comparaison avec le pool SAN.";
 async function download(){
  const pending=page.waitForEvent("download");
  await submit.click();
  return JSON.parse(fs.readFileSync(await (await pending).path(),"utf8"));
 }
 async function loadReview(record){
  await loc("reviewFile").setInputFiles({name:"review.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(record))});
 }
 const counts=await page.evaluate(checkReviewRecords);
 assert.deepEqual(counts,{total:430,partial:129,manual:295});
 const paths=await page.evaluate(checkFollowupRecords);
 assert.deepEqual(paths,{archived:129,unanswered:129,manual:126});
 await loc("openReview").click();
 assert.ok(await loc("reviewDialog").evaluate(d=>d.scrollWidth<=d.clientWidth&&d.scrollHeight<=d.clientHeight+1));
 assert.ok(await loc("manualReview").isDisabled());
 assert.equal(await refs.count(),1);
 assert.equal(await refs.first().inputValue(),"EVD-8EACD546C8CF4D6F");
 await choice("request").check();
 await refs.first().check();
 await loc("reviewReason").fill("   ");
 assert.ok(await submit.isDisabled());
 assert.ok(await loc("withReading").isDisabled());
 await loc("reviewReason").fill(why);
 const one=await download();
 assert.equal(one.human_review.requested_phase,"baseline");
 assert.equal(one.human_review.evidence[0].value,0);
 assert.equal(one.human_review.justification,why);
 await loc("closeReview").click();
 await loc('auditModes [data-mode="full"]').click();
 await loc('formatTabs [data-format="single"]').click();
 await loc("openReview").click();
 assert.equal(await loc("reviewReason").inputValue(),"");
 assert.equal(await refs.count(),2);
 await choice("manual").check();
 await loc("reviewReason").fill(why);
 await refs.first().check();
 assert.ok(await submit.isDisabled());
 await refs.last().check();
 const both=await download();
 assert.equal(both.human_review.evidence.length,2);
 assert.equal(both.format,"single");
 await loc("closeReview").click();
 await loc("closeAudit").click();
 await loc("overreach").click();
 assert.equal(await loc("reviewPicker option").count(),41);
 await loc("inspectReview").click();
 assert.equal(await loc('auditModes [aria-pressed=true]').getAttribute("data-mode"),"partial");
 assert.equal(await loc('formatTabs [aria-pressed=true]').getAttribute("data-format"),"single");
 await loc("closeAudit").click();
 await loc("sensitivity").click();
 assert.equal(await loc("reviewPicker option").count(),21);
 await loc("reviewPicker").selectOption({index:1});
 await loc("inspectReview").click();
 assert.equal(await loc('auditModes [aria-pressed=true]').getAttribute("data-mode"),"rotation");
 assert.match(await loc("auditRoles").innerText(),/Premier ordre/);
 await loc("closeAudit").click();
 await loadReview({...one,production_authorized:true});
 await page.waitForFunction(()=>document.querySelector("#lookupError").textContent.includes("refusée"));
 assert.ok(!await loc("reviewDialog").isVisible());
 await loadReview(one);
 await loc("reviewDialog").waitFor();
 assert.equal(await loc("archivePicker").inputValue(),"SAN_CAPACITY");
 assert.ok(await loc("manualReview").isDisabled());
 assert.ok(await choice("request").isChecked());
 assert.equal(await loc("reviewReason").inputValue(),why);
 assert.deepEqual(await download(),one);
 async function printable(replay){
  const pending=page.waitForEvent("download");
  await loc("printFollowup").click();
  const html=fs.readFileSync(await (await pending).path(),"utf8");
  const report=await page.context().browser().newPage({offline:true});
  await report.setContent(html);
  assert.equal(await report.locator("script,test,img,iframe").count(),0);
  const body=await report.locator("body").innerText();
  assert.ok(body.includes("GLPI")&&body.includes("Mattermost")&&body.includes("Production DENY"));
  assert.ok(body.includes(why)&&body.includes(replay.reassessment.human_review.justification));
  assert.equal(body.includes("EVD-570954E695D4943C"),replay.outcome==="archived");
  assert.equal(body.includes("08c12e907c0cacd1c5c4b1b89bf0c527ddb2263764812d1d57ebcac196578d41"),replay.outcome==="archived");
  assert.ok((await report.pdf({preferCSSPageSize:true})).length>10000);
  await report.close();
 }
 await loc("noReply").click();
 assert.ok(await loc("manualReview").isDisabled());
 assert.ok(!await choice("request").isVisible());
 assert.equal(await refs.count(),1);
 assert.ok(await refs.first().isChecked());
 assert.equal(await loc("reviewReason").inputValue(),"");
 await choice("escalate").check();
 await loc("reviewReason").fill("La référence manque, demander une seconde lecture.");
 const pending=await download();
 assert.deepEqual(pending.request,one);
 assert.equal(pending.outcome,"unanswered");
 await printable(pending);
 await loc("backToRequest").click();
 assert.equal(await loc("reviewReason").inputValue(),why);
 await loc("withReading").click();
 assert.equal(await refs.count(),2);
 assert.ok(!await refs.first().isChecked());
 assert.ok(await refs.last().isChecked());
 assert.ok(await refs.last().isDisabled());
 assert.match(await loc("reviewModels").innerText(),/→/);
 await choice("manual").check();
 await loc("reviewReason").fill("L’espace libre passe de 2 Gio à zéro. <test> Vérification du pool proposée.");
 assert.ok(await submit.isDisabled());
 await refs.first().check();
 const complete=await download();
 assert.deepEqual(complete.request,one);
 assert.equal(complete.archived_measurement.value,2147483648);
 assert.equal(complete.reassessment.human_review.choice,"manual");
 await loc("handoff summary").click();
 assert.equal(await loc("handoffContents section").count(),2);
 assert.equal(await loc("handoffContents test").count(),0);
 assert.ok(await loc("reviewDialog").evaluate(d=>d.scrollWidth<=d.clientWidth));
 await printable(complete);
 for(const record of [pending,complete]){
  await loc("closeReview").click();
  await loc("closeAudit").click();
  await loadReview(record);
  await loc("reviewDialog").waitFor();
  assert.deepEqual(await download(),record);
 }
 console.log("STUDIO_CMDB_FOLLOWUP_PASS",width,height,paths);
 await loc("closeReview").click();
 await loc("closeAudit").click();
 await loadReview({...pending,archived_measurement:complete.archived_measurement});
 await page.waitForFunction(()=>document.querySelector("#lookupError").textContent.includes("refusée"));
 assert.ok(!await loc("reviewDialog").isVisible());
 await checkSanExample(page,width);
 await loadReview(both);
 await loc("reviewDialog").waitFor();
 assert.equal(await loc("reviewDialog test").count(),0);
 assert.deepEqual(await download(),both);
 await loc("closeReview").click();
 console.log("STUDIO_CMDB_REVIEW_PASS",width,height,counts);
}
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
   if(width===1440){
    const printer=await browser.newPage({offline:true});
    const reports=await page.evaluate(()=>views.map(v=>({folder:v.folder,html:reportHTML(v),name:v.name,ticket:v.ticket,run:v.run,proof:v.proof,entries:decisionScreens(v)})));
    for(const report of reports){
     const {folder,html}=report;
     assert.match(folder,/^s3-[234]-(standard|unanswered|precheck)$/);
     await printer.setContent(html);
     assert.equal(await printer.locator("section").count(),5);
     assert.equal(await printer.locator("table tr").count(),4);
     assert.equal(await printer.locator("script").count(),0);
     const file=folder+"/rapport.pdf";
     const pdf=await printer.pdf({preferCSSPageSize:true,printBackground:true});
     assert.equal(pdf.subarray(0,4).toString(),"%PDF");
     if(!fs.existsSync("Studio/"+file)){
      fs.writeFileSync("Studio/"+file,pdf);
      const digest=require("node:crypto").createHash("sha256").update(pdf).digest("hex");
      fs.appendFileSync("Studio/SHA256SUMS",digest+"  "+file+"\n");
     }
     await illustratedReport(printer,report);
    }
    await printer.close();
   }
   async function checkPrintable(button,reason){
    const pending=page.waitForEvent("download");
    await page.locator(button).click();
    const download=await pending;
    const html=fs.readFileSync(await download.path(),"utf8");
    const report=await browser.newPage({offline:true});
    await report.setContent(html);
    assert.equal(await report.locator("section").count(),6);
    assert.ok((await report.locator("section").last().textContent()).includes(reason));
    assert.equal(await report.locator("script,test").count(),0);
    assert.ok((await report.pdf({preferCSSPageSize:true})).length>10000);
    await report.close();
   }
   await page.locator('a[href="capacity/index.html"]').click();
   await page.waitForURL("**/capacity/index.html");
   const seen=new Set();
   const variants=await page.evaluate(()=>{
    let allowed=0,blocked=0;
    function refuses(fn){try{fn()}catch{return}throw Error("unexpected acceptance")}
    for(const batch of data)for(const row of batch.rows){
     const make=(key,refs)=>reviewRecord(batch,row,key,"Motif",refs);
     for(const key of Object.keys(options)){
      if(key==="plan"&&row.status!=="RECOVERED"){
       refuses(()=>make(key,[1,3]));blocked++;continue;
      }
      const record=make(key,[1,3]);
      if(validateReview(JSON.parse(JSON.stringify(record))).row!==row)throw Error("wrong run");
      allowed++;
      for(const field of ["authenticated","production_authorized","action_authorized"])refuses(()=>validateReview({...record,[field]:true}));
      refuses(()=>validateReview({...record,run_id:batch.rows.find(x=>x.run!==row.run).run}));
      refuses(()=>validateReview({...record,archive_sha256:data.find(x=>x!==batch).sha256}));
      refuses(()=>validateReview({...record,critic:row.analyst}));
      const altered=structuredClone(record);
      altered.human.observations[0].reading[1]="forged";
      refuses(()=>validateReview(altered));
     }
     for(const refs of [[0],[1,1],[1,4],[1,5],[-1,3],[3,3]])refuses(()=>make("request",refs));
     refuses(()=>make("plan",[2]));
     refuses(()=>make("execute",[1,2]));
    }
    return {allowed,blocked};
   });
   assert.deepEqual(variants,{allowed:60,blocked:12});
   const exchanges=await page.evaluate(()=>{
    let answered=0,silent=0;
    function refuses(fn){try{fn()}catch{return}throw Error("unexpected follow-up accepted")}
    for(const batch of data)for(const row of batch.rows){
     const ask=reviewRecord(batch,row,"request","Question",[1,3]);
     const build=(choice)=>exchangeRecord(ask,"answered","Réponse",choice,"Motif");
     const none=exchangeRecord(ask,"silent",null,"escalate","Attente");
     validateExchange(none);silent++;
     for(const choice of ["plan","advise","escalate"]){
      if(choice==="plan"&&row.status!=="RECOVERED"){refuses(()=>build(choice));continue}
      const record=build(choice);
      validateExchange(JSON.parse(JSON.stringify(record)));answered++;
      for(const field of ["authenticated","production_authorized","action_authorized"]){
       refuses(()=>validateExchange({...record,[field]:true}));
       refuses(()=>validateExchange({...record,final:{...record.final,[field]:true}}));
      }
      refuses(()=>validateExchange({...record,question:"Autre question"}));
      refuses(()=>validateExchange({...record,final:{...record.final,run_id:batch.rows.find(x=>x.run!==row.run).run}}));
      refuses(()=>validateExchange({...record,request:{...ask,archive_sha256:data.find(x=>x!==batch).sha256}}));
     }
     refuses(()=>build("request"));
     refuses(()=>exchangeRecord(ask,"answered","   ","advise","Motif"));
     refuses(()=>exchangeRecord(ask,"silent",null,"plan","Motif"));
     refuses(()=>exchangeRecord(ask,"silent",null,"advise","Motif"));
     refuses(()=>validateExchange({...none,answer:"Fausse réponse"}));
     refuses(()=>exchangeRecord(reviewRecord(batch,row,"request","Question",[3]),"answered","Oui","plan","Motif"));
    }
    return {answered,silent};
   });
   assert.deepEqual(exchanges,{answered:42,silent:18});
   const standalone=await browser.newPage({offline:true,viewport:{width,height}});
   standalone.on("pageerror",e=>errors.push(e.message));
   standalone.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
   let portableCount=0;
   function writeSample(name,bytes){
    const file="capacity/exemple-suivi."+name;
    fs.writeFileSync("Studio/"+file,bytes);
    const digest=require("node:crypto").createHash("sha256").update(bytes).digest("hex");
    fs.appendFileSync("Studio/SHA256SUMS",digest+"  "+file+"\n");
   }
   async function inspectPortable(row,expected,kind){
    const pending=page.waitForEvent("download");
    await page.locator("#savePortable").click();
    const download=await pending;
    assert.equal(download.suggestedFilename(),"GAMMA-revue-"+row.run+".html");
    const html=fs.readFileSync(await download.path(),"utf8");
    await standalone.setContent(html);
    assert.equal(await standalone.locator("script,iframe,test,a,link,button,form").count(),0);
    const body=await standalone.locator("body").innerText();
    for(const text of [row.run,row.incident,row.review,expected,"GLPI","Mattermost","Production DENY"])assert.ok(body.includes(text),text);
    assert.equal(await standalone.locator("tbody tr").count(),row.points.length);
    assert.equal(await standalone.locator("figure").count(),row.shots.length);
    assert.equal(body.includes("ACT-"),row.status==="RECOVERED");
    if(kind==="silent")assert.ok(!body.includes("Le quota est confirmé"));
    for(const [idx,shot] of row.shots.entries()){
     const img=standalone.locator("figure img").nth(idx);
     const original=fs.readFileSync("Studio/capacity/"+shot.file).toString("base64");
     assert.ok(html.includes('src="data:image/png;base64,'+original+'"'));
     assert.equal(await img.getAttribute("alt"),shot.run);
     assert.deepEqual(await img.evaluate(async i=>{await i.decode();return [i.naturalWidth,i.naturalHeight]}),[1600,1000]);
    }
    if(kind==="answered"&&width===1440)writeSample("pdf",await standalone.pdf({preferCSSPageSize:true,printBackground:true}));
    portableCount++;
   }
   let firstReview,savedExchange;
   const packets=new Set();
   for(let p=0;p<2;p++){
    await page.locator("#passes button").nth(p).click();
    for(let i=0;i<3;i++){
     await page.locator("#families button").nth(i).click();
     for(let k=0;k<3;k++){
      await page.locator("#outcomes button").nth(k).click();
      assert.equal(await page.locator("#series div").count(),[6,5,4][k]);
      assert.match(await page.locator("#trace").textContent(),[/Retour à la référence/,/HTTP 409/,/Avis consultatif/][k]);
      assert.equal(await page.locator("#shots button").count(),3-k);
      for(let j=0;j<3-k;j++){
       await page.locator("#shots button").nth(j).click();
       const key=(await page.locator("#caption").innerText()).split(" · ")[1];
       const file=await page.locator("#picture").evaluate(async img=>{await img.decode();return [img.src,img.naturalWidth,img.naturalHeight]});
       assert.ok(file[0].endsWith(key+".png"));
       assert.deepEqual(file.slice(1),[1600,1000]);
       seen.add(key);
      }
      const current=await page.evaluate(()=>data[pass].rows.find(r=>r.status===status&&r.family===family));
      for(let stage=0;stage<4;stage++){
       await page.locator("#walk button").nth(stage).click();
       const target=[0,0,Math.min(1,2-k),2-k][stage];
       assert.equal(await page.locator("#picture").getAttribute("src"),current.shots[target].file);
       assert.equal(await page.locator("#gallery figure.linked img").getAttribute("src"),current.shots[target].file);
       assert.equal(await page.locator("#series .linked").count(),stage<2?4:k===2?0:1);
       const notes=await page.locator("#focusNotes").innerText();
       for(const id of ["ticket","thread"]){
        const linked=await page.locator("#"+id+" > .linked").allTextContents();
        assert.ok(linked.length);
        for(const t of linked)assert.ok(notes.replace(/\s/g,"").includes(t.replace(/\s/g,"")));
       }
       if(stage===1)for(const token of [current.review,current.analyst.verdict,current.critic.verdict])assert.ok(notes.includes(token));
       if(width===1920&&stage===1&&p===1&&k===1&&current.family==="DISK_CAPACITY"){
        await page.evaluate(()=>window.scrollTo(0,0));
        const pic=await page.screenshot({fullPage:true});
        fs.writeFileSync("Studio/capacity/exemple-decision.png",pic);
        fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  capacity/exemple-decision.png\n");
       }
       if(stage===2)assert.ok(notes.includes("Demande non transmise"));
       if(stage===3){
        assert.equal(notes.includes("HTTP 409"),k===1);
        assert.equal(notes.includes("ACT-"),k===0);
       }
      }
      await page.locator("#askNoc").click();
      assert.ok((await page.locator("#botRun").textContent()).includes(current.run));
      await page.locator("#askText").fill("Pourquoi cette décision ?");
      await page.locator("#askText").press("Enter");
      const reply=page.locator("#answers article").last();
      for(const token of [current.review,current.analyst.verdict,current.critic.verdict,...current.critic.evidence_ids])
       assert.ok((await reply.textContent()).includes(token));
      if(width===1920&&p===1&&k===1&&current.family==="DISK_CAPACITY"){
       await page.evaluate(()=>window.scrollTo(0,0));
       const pic=await page.screenshot();
       fs.writeFileSync("Studio/capacity/exemple-assistant.png",pic);
       fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  capacity/exemple-assistant.png\n");
      }
      await page.locator("#askText").fill("<test>zzz</test>");
      await page.locator("#askText").press("Enter");
      assert.equal(await page.locator("#answers test").count(),0);
      assert.match(await reply.textContent(),/Aucun thème reconnu/);
      await page.locator("#answers article").nth(1).locator("button").first().click();
      assert.ok(await page.locator("#report").isVisible());
      assert.ok(await page.locator("#ticket > div:focus").count());
      for(const id of ["ticket","thread"]){
       await page.locator("#"+id+" .askSource").click();
       assert.equal(await page.locator("#answers article").count(),1);
       assert.equal(await page.locator("#answers section").count(),id==="ticket"?3:4);
       await page.keyboard.press("Escape");
       await page.locator("#bot").waitFor({state:"hidden"});
       assert.ok(await page.locator("#report").isVisible());
      }
      await page.locator("#return").click();
      await page.locator("#openReport").click();
      const report=page.locator("#report");
      assert.ok(await report.isVisible());
      const body=await report.innerText();
      for(const field of [current.run,current.incident,current.review,current.analyst.verdict,current.critic.verdict,
        ...current.analyst.evidence_ids,...current.critic.evidence_ids])assert.ok(body.includes(field),field);
      assert.equal(body.includes("HTTP 409"),k===1);
      assert.equal(body.includes("ACT-"),k===0);
      assert.equal(body.includes("Aucune soumission"),k!==0);
      assert.equal(await report.locator("figure").count(),3-k);
      for(const [idx,image] of current.shots.entries()){
       const img=report.locator("figure img").nth(idx);
       await img.evaluate(i=>i.decode());
       assert.equal(await img.getAttribute("src"),image.file);
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      const file="capacity/reports/"+current.run+".pdf";
      assert.ok(!packets.has(file));
      packets.add(file);
      assert.equal(await page.locator("#packet").getAttribute("href"),"reports/"+current.run+".pdf");
      if(width===1440){
       fs.mkdirSync("Studio/capacity/reports",{recursive:true});
       const pdf=await page.pdf({preferCSSPageSize:true,printBackground:true});
       assert.ok(pdf.length>50000);
       fs.writeFileSync("Studio/"+file,pdf);
       const digest=require("node:crypto").createHash("sha256").update(pdf).digest("hex");
       fs.appendFileSync("Studio/SHA256SUMS",digest+"  "+file+"\n");
      }
      assert.ok(fs.existsSync("Studio/"+file));
      await report.locator("figure button").first().click();
      assert.equal(await page.locator("#picture").getAttribute("src"),current.shots[0].file);
      assert.ok(!await report.isVisible());
      await page.locator("#practice").click();
      assert.equal(await page.locator("#signals input").count(),4);
      assert.ok(!await page.locator("#dashboard").isVisible());
      assert.equal(await page.locator('#choices input[value="plan"]').isDisabled(),k!==0);
      assert.equal(await page.locator("#why").inputValue(),"");
      await page.locator("#choices input").nth(k===2?3:k).check();
      await page.locator("#signals input").nth(3).check();
      await page.locator("#why").fill("   ");
      assert.ok(await page.locator("#compare").isDisabled());
      const sample=p===1&&i===1&&k===1;
      const reason=sample?"Le quota passe de 64 à 4 Kio libres. Critic conteste le candidat. Je demande à l’équipe stockage de vérifier l’ordre des relevés et les écritures avant toute intervention.":"Comparer les observations du LAB <test> & confirmer la durée.";
      await page.locator("#why").fill(reason);
      if(!k)assert.ok(await page.locator("#compare").isDisabled());
      await page.locator("#signals input").nth(1).check();
      if(sample&&width===1440){
       await page.mouse.move(10,10);
       await page.evaluate(()=>{document.activeElement.blur();window.scrollTo(0,0)});
       const pic=await page.screenshot({fullPage:true,caret:"hide"});
       fs.writeFileSync("Studio/capacity/exemple-revue.png",pic);
       fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  capacity/exemple-revue.png\n");
      }
      await page.locator("#compare").click();
      const annotation=page.locator("#annotation");
      assert.match(await annotation.innerText(),/Même orientation/);
      assert.ok((await annotation.textContent()).includes(reason));
      assert.equal(await annotation.locator("test").count(),0);
      await inspectPortable(current,reason,"review");
      if(sample){
       await annotation.locator("button").first().click();
       await page.locator('#choices input[value="request"]').check();
       await page.locator("#startExchange").click();
       const reply=page.locator("#reply");
       await page.locator('#answerForm input[value="answered"]').check();
       assert.ok(await page.locator('#nextSteps input[value="plan"]').isDisabled());
       await page.locator('#nextSteps input[value="escalate"]').check();
       await page.locator("#replyWhy").fill("L’ordre des relevés reste à vérifier. Je transmets le dossier à l’équipe stockage.");
       await reply.fill("  ");
       assert.ok(await page.locator("#finish").isDisabled());
       const response="Le quota est confirmé à 64 Kio. Les écritures à l’origine de la hausse restent à identifier.";
       await reply.fill(response);
       if(width===1440){
        await page.mouse.move(10,10);
        await page.evaluate(()=>document.activeElement.blur());
        const pic=await page.screenshot({fullPage:true,caret:"hide"});
        fs.writeFileSync("Studio/capacity/exemple-suivi.png",pic);
        fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  capacity/exemple-suivi.png\n");
       }
       await page.locator("#finish").click();
       for(const selector of ["#ticket","#thread"]){
        const text=await page.locator(selector+" .localExchange").innerText();
        assert.ok(text.includes(reason)&&text.includes(response)&&text.includes("stockage"));
       }
       const event=page.waitForEvent("download");
       await page.locator("#saveOpinion").click();
       savedExchange=JSON.parse(fs.readFileSync(await (await event).path(),"utf8"));
       assert.equal(savedExchange.answer,response);
       await inspectPortable(current,response,"answered");
       if(width===1440)writeSample("json",JSON.stringify(savedExchange,null,2));
       await annotation.locator("button").first().click();
       assert.equal(await reply.inputValue(),response);
       await page.locator('#answerForm input[value="silent"]').check();
       assert.ok(await reply.isDisabled());
       assert.equal(await reply.inputValue(),"");
       await page.locator("#replyWhy").fill("Aucune réponse reçue <test> escalade.");
       await page.locator("#finish").click();
       assert.equal(await page.locator("#report test").count(),0);
       assert.ok(!(await report.innerText()).includes(response));
       await inspectPortable(current,"Aucune réponse reçue <test> escalade.","silent");
       assert.match(await page.locator("#ticket .localExchange").innerText(),/Aucune réponse/);
      }
      if(!firstReview){
       const event=page.waitForEvent("download");
       await page.locator("#saveOpinion").click();
       firstReview=JSON.parse(fs.readFileSync(await (await event).path(),"utf8"));
       assert.equal(firstReview.run_id,current.run);
       await annotation.locator("button").first().click();
       await page.locator('#choices input[value="request"]').check();
       await page.locator("#compare").click();
       assert.match(await annotation.innerText(),/Orientation différente/);
      }
      await page.locator("#return").click();
      assert.equal(await annotation.textContent(),"");
     }
    }
   }
   async function loadOpinion(record){
    await page.locator("#opinionFile").setInputFiles({name:"review.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(record))});
   }
   await loadOpinion({...firstReview,action_authorized:true});
   await page.waitForFunction(()=>document.querySelector("#loadStatus").textContent.includes("refusée"));
   assert.ok(await page.locator("#dashboard").isVisible());
   await loadOpinion(savedExchange);
   await page.locator("#annotation").waitFor();
   await page.locator("#thread .askSource").click();
   await page.locator("#prompts").getByText("HITL",{exact:true}).click();
   assert.ok((await page.locator("#answers .localExchange").textContent()).includes(savedExchange.answer));
   await page.locator("#dismissBot").click();
   console.log("STUDIO_CAPACITY_ASSISTANT_PASS",width,height,packets.size);
   assert.ok((await page.locator("#thread .localExchange").innerText()).includes(savedExchange.answer));
   await page.locator("#return").click();
   await page.locator("#openReport").click();
   assert.equal(await page.locator(".localExchange").count(),0);
   await page.locator("#return").click();
   assert.equal(portableCount,20);
   await standalone.close();
   console.log("STUDIO_CAPACITY_PORTABLE_PASS",width,height,portableCount);
   console.log("STUDIO_CAPACITY_EXCHANGE_PASS",width,height,exchanges);
   await loadOpinion(firstReview);
   await page.locator("#annotation").waitFor();
   assert.ok((await page.locator("#caseId").textContent()).includes(firstReview.run_id));
   assert.ok((await page.locator("#annotation").textContent()).includes(firstReview.human.justification));
   await page.keyboard.press("Escape");
   assert.ok(await page.locator("#dashboard").isVisible());
   console.log("STUDIO_CAPACITY_HITL_PASS",width,height,variants);
   assert.equal(seen.size,36);
   assert.equal(packets.size,18);
   console.log("STUDIO_CAPACITY_REPORTS_PASS",width,height,packets.size);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   console.log("STUDIO_CAPACITY_PASS",width,height,seen.size);
   await page.locator('a[href="../index.html"]').click();
   await page.waitForURL("**/Studio/index.html");
   await page.locator("#openLibrary").click();
   assert.equal(await page.locator("#archivePicker option").count(),46);
   const audit=await page.evaluate(()=>{
    let count=0;
    for(const row of catalog){
     row.ids.forEach((value,i)=>{
      const match=exactReference(catalog,value.toLowerCase());
      if(!match||match.row!==row||match.i!==i||exactReference([row,row],value))throw Error(value);
      displayReference(row,i);
      if(!row.recordings){
       const link=document.querySelector(".receipts a[aria-current=true]");
       if(link.hash!=="#"+row.ids[i<3?4:i])throw Error("phase mismatch");
      }else if(document.querySelectorAll("#referenceResult button").length!==row.recordings.length)throw Error("replay mismatch");
      count++;
     });
    }
    return count;
   });
   assert.equal(audit,313);
   await page.locator("#scores summary").click();
   assert.deepEqual(await page.locator("#scoreBody meter").evaluateAll(bars=>bars.map(b=>b.value)),[0, 12, 0, 0, 0, 0, 43, 43, 0, 25, 0, 27, 0, 2]);
   assert.ok((await page.locator("#pairCount").textContent()).startsWith("0 / 43"));
   assert.ok((await page.locator("#singleCount").textContent()).startsWith("0 / 43"));
   const exception=page.locator("#exceptions button");
   assert.equal(await exception.count(),1);
   await exception.click();
   assert.equal(await page.locator("#archivePicker").inputValue(),"SAN_CONTROLLER_DOWN");
   assert.ok((await page.locator("#referenceResult .alertText").textContent()).includes("absent"));
   await page.locator("#archivePicker").selectOption("SAN_CAPACITY");
   await page.locator("#referenceResult .auditRow").first().click();
   const auditBox=page.locator("#auditDialog");
   assert.ok(await auditBox.isVisible());
   assert.ok((await page.locator("#auditRoles section").last().innerText()).includes("Incident / Journal"));
   assert.ok((await page.locator("#auditRoles section").last().innerText()).includes("manquantes · Référence"));
   assert.ok(await auditBox.evaluate(d=>d.scrollWidth<=d.clientWidth));
   await page.locator('#auditModes [data-mode="partial"]').click();
   assert.equal(await page.locator("#auditProof .withheld").count(),1);
   assert.equal(await page.locator("#auditProof .withheld a").count(),0);
   assert.equal(await page.locator("#auditRoles .correct").count(),2);
   await checkReviewUI(page,width,height);
   assert.equal(await page.evaluate(()=>{
    let count=0;
    for(const row of archiveCatalog)for(const mode of ["prior","full","rotation","partial"]){
     auditView(row,mode);
     const cards=Array.from(document.querySelectorAll("#auditProof>div"));
     if(cards.length!==4)throw Error("phase count");
     row.focus.audit.phases.forEach((phase,i)=>{
      const link=cards[i].querySelector("a");
      const hidden=mode==="partial"&&phase.phase===row.focus.missing;
      if(hidden?link!==null:link.hash!=="#"+row.ids[i+3])throw Error("wrong receipt");
      if(hidden&&cards[i].textContent.includes(phase.evidence_id))throw Error("masked reference exposed");
      if(!hidden&&phase.value===0&&cards[i].querySelector("p").textContent[0]!=="0")throw Error("zero lost");
     });
     const roles=document.querySelectorAll("#auditRoles section");
     row.focus.audit.variants[mode].forEach((choice,k)=>{
      if(!roles[k].textContent.includes(verdicts[choice.verdict]))throw Error("wrong role");
      if(choice.guide&&!roles[k].textContent.includes(choice.guide))throw Error("missing guide");
     });
     if((mode==="partial")===document.getElementById("auditGuide").textContent.includes(row.focus.audit.expected))throw Error("guide visibility");
     count++;
    }
    return count;
   }),172);
   await page.locator("#closeAudit").click();
   console.log("STUDIO_JUSTIFICATIONS_PASS",width,height,172);
   await page.locator("#trialOpen").click();
   assert.equal(await page.locator('#formatTabs [aria-pressed=true]').getAttribute("data-format"),"single");
   await page.locator('#formatTabs [data-format="inverted"]').click();
   assert.ok((await page.locator("#auditRoles").textContent()).includes("ANALYST INITIAL"));
   await page.locator('#auditModes [data-mode="rotation"]').click();
   assert.equal(await page.locator('#formatTabs [aria-pressed=true]').getAttribute("data-format"),"inverted");
   assert.equal(await page.evaluate(()=>{
    let cases=0;
    for(const row of archiveCatalog)for(const mode of ["full","rotation","partial"]){
     for(const fmt of ["single","inverted"]){
      auditView(row,mode,fmt);
      const roles=document.querySelectorAll("#auditRoles section");
      const entries=fmt==="single"?row.trials.single[mode]:[row.trials.inverted[mode]];
      entries.forEach((choice,k)=>{
       if(!roles[k].textContent.includes(verdicts[choice.verdict]))throw Error("wrong verdict");
       if(choice.guide&&!roles[k].textContent.includes(choice.guide))throw Error("wrong cited guide");
      });
      const links=document.querySelectorAll("#auditProof a");
      if(links.length!==(mode==="partial"?3:4))throw Error("missing controls");
      for(const link of links)if(!link.href.includes("formats-preuves.html#")||!row.ids.includes(link.hash.slice(1)))throw Error("foreign evidence");
      cases++;
     }
    }
    return cases;
   }),258);
   await page.locator("#closeAudit").click();
   console.log("STUDIO_FORMATS_PASS",width,height,258);
   const input=page.locator("#lookupInput");
   await input.fill("evd-c6f496b1fa8c2c42");
   await input.press("Enter");
   const selected=page.locator(".receipts a[aria-current=true]");
   assert.equal(await selected.locator("b").textContent(),"Journal ↗");
   const href=await selected.evaluate(a=>a.href);
   await input.fill("EVD-C6F496B1FA8C2C4");
   await input.press("Enter");
   assert.ok((await page.locator("#lookupError").textContent()).includes("absente"));
   assert.equal(await selected.evaluate(a=>a.href),href);
   const twin=await browser.newPage({offline:true,viewport:{width,height}});
   twin.on("pageerror",e=>errors.push(e.message));
   twin.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
   await twin.goto(href);
   assert.equal(await twin.locator("#receipt").textContent(),"EVD-C6F496B1FA8C2C42");
   assert.equal(await twin.locator("#scenario").textContent(),"SAN_LATENCY");
   assert.equal(await twin.locator("#roles [data-role]").count(),2);
   assert.equal(await twin.evaluate(()=>{
    let total=0;
    for(const item of items)for(const p of item.phases){
     const result=resolveReference(items,p.evidence_id);
     if(!result||result.row!==item)throw Error("archive mismatch");
     show(result.row.scenario,result.index);
     if(by("receipt").textContent!==p.evidence_id)throw Error("evidence mismatch");
     total++;
    }
    return total;
   }),172);
   const focusHref=await page.locator(".focusLink").evaluate(a=>a.href);
   await twin.goto(focusHref);
   assert.equal(await twin.locator("#receipt").textContent(),"EVD-C6F496B1FA8C2C42");
   assert.equal(await twin.locator("#scenario").textContent(),"SAN_LATENCY");
   assert.equal(await twin.evaluate(async()=>{
    let n=0;
    for(const row of items){
     show(row.scenario,1);
     await Promise.resolve();
     for(const mode of ["full","rotation","partial"]){
      document.querySelector('[data-view="'+mode+'"]').click();
      const incomplete=mode==="partial";
      const flags=[...document.querySelectorAll("#roles article > .tag")].map(e=>e.dataset.pass);
      if(flags.length!==2||flags.some(f=>f!==String(incomplete)))throw Error(row.scenario+" "+mode);
      if(incomplete!==document.querySelector(".scope strong").textContent.includes("bloquée"))throw Error("triage mismatch");
      if(by("run").textContent!==row.run_id)throw Error("wrong run");
      n++;
     }
    }
    return n;
   }),129);
   console.log("STUDIO_FOCUS_PASS",width,height,129);
   await twin.goto(focusHref.replace("controle.html","formats-preuves.html"));
   assert.equal(await twin.locator("#receipt").textContent(),"EVD-C6F496B1FA8C2C42");
   assert.equal(await twin.locator("#roles .alt").count(),2);
   assert.ok(await twin.locator("#forms").isVisible());
   await twin.goto("about:blank");
   await twin.goto(href.split("#")[0]+"#"+await page.evaluate(()=>current.proof));
   assert.equal(await twin.locator("#receipt").count(),0);
   assert.ok((await twin.locator("body").innerText()).includes("absente"));
   await twin.goto(focusHref.split("#")[0]+"#INVALID");
   assert.equal(await twin.locator("#roles").count(),0);
   assert.ok((await twin.locator("body").innerText()).includes("absente"));
   await twin.close();
   await page.locator("#archivePicker").selectOption("NOVASHOP_S3_DOWN");
   assert.equal(await page.locator("#referenceResult button").count(),2);
   await page.locator("#referenceResult button").last().click();
   assert.equal(await page.locator("#list button").nth(3).getAttribute("aria-pressed"),"true");
   console.log("STUDIO_ARCHIVE_SEARCH_PASS",audit,width,height);
   const film=page.locator("#film");
   const overview=page.locator("#overview"),routes=page.locator("#routes tr");
   await page.locator("#openOverview").click();
   assert.equal(await routes.count(),5);
   assert.equal(await overview.locator(".pass").count(),2);
   assert.equal(await overview.locator(".warn").count(),3);
   assert.equal(await overview.locator(".objectLine").count(),9);
   assert.ok(await overview.evaluate(d=>d.scrollWidth<=d.clientWidth));
   for(const [k,size] of [2,1,2].entries()){
    await page.locator("#incidents button").nth(k).click();
    assert.equal(await routes.count(),size);
    assert.ok((await routes.first().innerText()).includes("GLPI nº "+(k+2)));
   }
   await page.locator("#allRoutes").click();
   assert.equal(await routes.count(),5);
   for(const [i,row] of (await routes.all()).entries()){
    const width=await row.locator(".rail span").evaluateAll(items=>items.reduce((n,x)=>n+parseFloat(x.style.width),0));
    assert.ok(width>0&&width<=100.001);
    assert.equal(await row.locator("td button").count(),[6,4,6,2,5][i]);
    assert.ok(fs.existsSync(fileURLToPath(await row.locator("a").evaluate(a=>a.href))));
   }
   await page.locator("#healthMode").click();
   const panel=page.locator("#healthChart"),choices=page.locator("#healthRoutes button");
   assert.equal(await choices.count(),5);
   for(let j=0;j<5;j++){
    await choices.nth(j).click();
    const data=await page.evaluate(i=>views[i],j);
    assert.ok((await panel.innerText()).includes(data.outcome.title));
    assert.equal(await panel.locator(".unmeasured").count(),data.metrics.after?0:3);
    assert.equal(await panel.locator(".track em").count(),data.metrics.limit?(data.metrics.after?6:3):0);
    for(const [k,obj] of data.metrics.during.entries()){
     const pair=panel.locator(".healthPair").nth(k);
     assert.equal(await pair.locator("strong").textContent(),obj.name);
     const readings=[obj,...(data.metrics.after?[data.metrics.after[k]]:[])];
     assert.deepEqual(await pair.locator("b").allTextContents(),readings.map(r=>"HTTP "+r.code+" · "+r.ms.toFixed(3).replace(".",",")+" ms"));
    }
    assert.ok(await overview.evaluate(d=>d.scrollWidth<=d.clientWidth));
    if(j===2&&width===1920){
     const pic=await page.screenshot();
     fs.writeFileSync("Studio/noc-sante.png",pic);
     fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  noc-sante.png\n");
    }
   }
   await page.locator("#decisionMode").click();
   const verdicts=page.locator("#verdicts");
   assert.equal(await choices.last().getAttribute("aria-pressed"),"true");
   for(let j=0;j<5;j++){
    await choices.nth(j).click();
    const view=await page.evaluate(i=>views[i],j);
    const cards=verdicts.locator("section");
    assert.equal(await cards.count(),4);
    for(let n=0;n<3;n++){
     assert.equal(await cards.nth(n).locator("h2").textContent(),view.events[n].title);
     assert.equal(await cards.nth(n).locator("p").textContent(),view.events[n].why);
    }
    const human=await cards.last().textContent();
    assert.ok(human.includes(view.steps.filter(s=>s.title.startsWith("Demande HITL · ")).at(-1).detail));
    const choice=view.steps.find(s=>s.title.startsWith("Décision · "));
    assert.equal(!!choice,j!==3);
    if(choice)assert.ok(human.includes(choice.detail));
    assert.ok((await verdicts.innerText()).includes(view.outcome.title));
    assert.ok((await verdicts.innerText()).includes(view.proof));
    assert.equal(await panel.locator(".healthPair").count(),0);
    assert.ok(await overview.evaluate(d=>d.scrollWidth<=d.clientWidth));
    const viewerNoc=page.locator("#evidenceViewer");
    const startTime=await page.locator("#film").evaluate(f=>f.currentTime);
    for(const [n,expected] of ["Avis Analyst","Avis Critic","Politique","Question HITL"].entries()){
     await cards.nth(n).locator(".screens").click();
     assert.ok((await viewerNoc.locator("#evidenceCaption").textContent()).endsWith(expected));
     await page.keyboard.press("Escape");
     await viewerNoc.waitFor({state:"hidden"});
    }
    await cards.nth(1).locator(".screens").click();
    const images=viewerNoc.locator("#evidenceList button");
    assert.equal(await images.count(),view.shots.length);
    const indices=new Set();
    for(const b of await images.all()){
     await b.click();
     const img=viewerNoc.locator("img");
     await img.evaluate(n=>n.decode());
     const src=await img.getAttribute("src");
     const shot=view.shots.find(s=>view.folder+"/"+s.file===src);
     assert.ok(shot);
     assert.ok(!indices.has(shot.index));
     indices.add(shot.index);
     assert.equal(await b.getAttribute("aria-pressed"),"true");
     assert.ok((await viewerNoc.locator("#evidenceCaption").textContent()).includes((shot.ms/1000).toFixed(3).replace(".",",")));
     const note=await viewerNoc.locator("#evidenceText").textContent();
     assert.ok(!note.startsWith("Capture du replay")&&!note.includes("Aucun suivi distinct"));
     const title=shot.label.split(" · ").at(-1);
     const phase={"Réception":"Réception","Investigation":"Investigation","Cause":"Cause racine","Proposition":"Proposition","Simulation":"Exécution","Contrôle de santé":"Santé"}[title];
     if(phase)assert.ok(note.includes(view.steps.find(s=>s.title.startsWith(phase+" · ")).detail));
     if(title==="Réponse attendue")assert.ok(!note.includes("Réponse reçue"));
     if(title==="Rapport"&&j===3)assert.ok(note.includes("Sans réponse"));
     if(shot.index>view.links.indexOf("report"))assert.ok(note.includes("Relecture du même avis"));
     if(title==="Contrôle de santé"&&width===1920&&j===2){
      const pic=await page.screenshot();
      fs.writeFileSync("Studio/noc-cycle.png",pic);
      fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  noc-cycle.png\n");
     }
     if(shot.label.endsWith("Mattermost · Critic")){
      assert.ok((await viewerNoc.locator("#evidenceText").textContent()).includes(view.events[6].why));
      if(j===2&&width===1920){
       const pic=await page.screenshot();
       fs.writeFileSync("Studio/noc-captures.png",pic);
       fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  noc-captures.png\n");
      }
     }
    }
    assert.deepEqual([...indices],view.shots.map(s=>s.index));
    assert.ok(await page.locator("#newerFrame").isDisabled());
    await page.locator("#magnify").click();
    assert.ok(await page.locator("#photoViewport").evaluate(n=>n.scrollWidth>n.clientWidth));
    await page.keyboard.press("ArrowLeft");
    assert.equal(await page.locator("#magnify").getAttribute("aria-pressed"),"false");
    assert.equal(await page.locator("#screenNumber").textContent(),(view.shots.length-1)+" / "+view.shots.length);
    await page.keyboard.press("ArrowRight");
    assert.ok(await page.locator("#newerFrame").isDisabled());
    console.log("STUDIO_LIFECYCLE_PASS",width,height,j,indices.size);
    for(const id of [0,1,2,3,5,6,7,8,"report"])assert.ok(indices.has(view.links.indexOf(id)));
    assert.ok(await viewerNoc.evaluate(d=>d.scrollWidth<=d.clientWidth));
    await viewerNoc.locator("#evidenceClose").click();
    assert.equal(await page.locator("#film").evaluate(f=>f.currentTime),startTime);
    assert.equal(await choices.nth(j).getAttribute("aria-pressed"),"true");
    if(j===1&&width===1920){
     const pic=await page.screenshot();
     fs.writeFileSync("Studio/noc-avis.png",pic);
     fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  noc-avis.png\n");
    }
   }
   await verdicts.locator(".screens").first().click();
   await page.locator("#evidenceList button").filter({hasText:"Résultats CLI"}).click();
   await page.locator("#evidenceSeek").click();
   await page.waitForFunction(()=>!film.seeking&&document.querySelector("#marks button[aria-pressed=true]")?.textContent.includes("Résultats CLI"));
   assert.equal(await page.locator("#list button").nth(4).getAttribute("aria-pressed"),"true");
   await page.locator("#openOverview").click();
   await page.locator("#decisionMode").click();
   console.log("STUDIO_NOC_SCREENS_PASS",width,height);
   await verdicts.locator("section").nth(1).getByText("Mattermost ↗",{exact:true}).click();
   await page.waitForFunction(()=>!film.seeking&&document.querySelector("#marks button[aria-pressed=true]")?.textContent.includes("Mattermost · Critic"));
   assert.equal(await page.locator("#list button").nth(4).getAttribute("aria-pressed"),"true");
   await page.locator("#openOverview").click();
   await page.locator("#decisionMode").click();
   await page.locator("#healthMode").click();
   assert.equal(await choices.last().getAttribute("aria-pressed"),"true");
   assert.equal(await verdicts.count(),0);
   console.log("STUDIO_NOC_DECISION_PASS",width,height);
   await page.locator("#incidents button").nth(2).click();
   assert.equal(await choices.count(),2);
   await choices.last().click();
   assert.equal(await panel.locator(".track").count(),3);
   await panel.locator("nav button").last().click();
   await page.waitForFunction(()=>!film.seeking&&document.querySelector("#latest").textContent.includes("Échec simulé"));
   assert.equal(await page.locator("#list button").nth(4).getAttribute("aria-pressed"),"true");
   await page.locator("#openOverview").click();
   assert.ok(await routes.first().isVisible());
   console.log("STUDIO_HEALTH_BOARD_PASS",width,height);
   await routes.nth(4).locator(".warn").click();
   await page.waitForFunction(()=>!film.seeking&&document.querySelector("#latest").textContent.includes("Échec simulé"));
   assert.equal(await page.locator("#list button").nth(4).getAttribute("aria-pressed"),"true");
   for(const [i,count] of [29,25,28,24,26].entries()){
    await page.locator("#list button").nth(i).click();
    await page.waitForFunction(()=>document.querySelector("video").readyState>=2&&!document.querySelector("#marks button").disabled);
    const marks=page.locator("#marks button");
    const illustrated=page.locator('#links a[download="rapport-illustre.pdf"]');
    assert.equal(await illustrated.getAttribute("href"),await page.evaluate(()=>current.folder+"/rapport-illustre.pdf"));
    assert.equal(await marks.count(),count);
    assert.equal(await page.locator("#events article").count(),9);
    assert.equal(await page.locator("#events article b").filter({hasText:"Mattermost"}).count(),5);
    for(const url of await page.locator("a").evaluateAll(links=>links.map(a=>a.href)))assert.ok(fs.existsSync(fileURLToPath(url)));
    await page.locator("#present").click();
    const guide=page.locator("#stageDialog"),notes=page.locator("#stageNotes");
    assert.ok((await guide.innerText()).includes("Grafana"));
    assert.ok(!(await guide.innerText()).includes("Suite · "));
    assert.ok(await guide.evaluate(g=>g.scrollWidth<=g.clientWidth&&g.scrollHeight<=g.clientHeight+1));
    await page.locator("#stageMovie").evaluate(v=>v.playbackRate=4);
    await page.locator("#playStop").click();
    await page.waitForFunction(()=>document.querySelector("#progress").value===2);
    assert.ok(await page.locator("#stageMovie").evaluate(v=>v.paused));
    await page.keyboard.press("ArrowLeft");
    const total=await page.locator("#progress").evaluate(p=>p.max);
    assert.ok(total>=12);
    let pauses=0;
    const groupReason="Vérification collective du périmètre "+i;
    for(let n=1;n<=total;n++){
     await page.locator("#still").evaluate(img=>img.decode());
     assert.equal(await page.locator("#progress").evaluate(p=>p.value),n);
     assert.equal((await notes.textContent()).includes("Suite · "),n===total);
     if(await page.locator("#guideDecision").isVisible()){
      pauses++;
      assert.ok(!(await notes.textContent()).includes("EXERCICE LOCAL"));
      await page.locator("#guideDecision").click();
      assert.equal(await page.locator("#choiceForm input:disabled").count(),i===3?2:0);
      await page.locator('input[value="defer"]').check();
      await page.locator("#motive").fill(groupReason);
      await page.locator("#choiceForm button").click();
      assert.ok(await guide.isVisible());
      assert.ok((await notes.textContent()).includes(groupReason));
      assert.ok(!(await notes.textContent()).includes("que le parcours"));
      assert.ok(!(await notes.textContent()).includes("différent du parcours"));
      await page.locator("#guideDecision").click();
      assert.equal(await page.locator("#motive").inputValue(),groupReason);
      await page.locator("#cancelPractice").click();
      await page.keyboard.press("ArrowLeft");
      assert.ok(!(await notes.textContent()).includes(groupReason));
      await page.keyboard.press("ArrowRight");
     }
     if(n<total)await page.keyboard.press("ArrowRight");
    }
    assert.equal(pauses,1);
    assert.ok((await notes.textContent()).includes(i===3?"Même orientation":"Choix différent"));
    await checkPrintable("#groupPrint",groupReason);
    const groupPending=page.waitForEvent("download");
    await page.locator("#groupExport").click();
    const groupDownload=await groupPending;
    const groupRecord=JSON.parse(fs.readFileSync(await groupDownload.path(),"utf8"));
    assert.equal(groupRecord.justification,groupReason);
    assert.equal(groupRecord.choice,"defer");
    assert.equal(groupRecord.action_authorized,false);
    assert.ok(await page.locator("#playStop").isDisabled());
    await page.keyboard.press("Escape");
    await page.waitForFunction(()=>!film.seeking&&document.querySelector("#synced").textContent.includes("Suite · "));
    await marks.first().click();
    await page.waitForFunction(()=>!film.seeking);
    const feed=page.locator("#feed"),nextMessage=page.locator("#nextMessage");
    await page.locator("#chatTab").click();
    assert.equal(await feed.locator("div").count(),0);
    for(let n=1;n<=6;n++){
     await nextMessage.click();
     await page.waitForFunction(()=>!film.seeking);
     assert.equal(await feed.locator(".message").count(),n-1);
     assert.equal(await feed.locator(".ticketNote").count(),1);
    }
    const critic=feed.locator(".message").nth(2);
    await critic.locator("summary").click();
    const why=await page.locator("#events article").nth(6).locator("p").textContent();
    assert.equal(await critic.locator("details p").textContent(),why);
    await nextMessage.click();
    await page.waitForFunction(()=>!film.seeking);
    assert.ok((await page.locator("#chatStatus").textContent()).includes(i===3?"Sans réponse":"Réponse reçue"));
    await page.locator("#toReport").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await feed.locator(".ticketNote").count(),[6,4,6,2,5][i]);
    assert.ok(await nextMessage.isDisabled());
    await critic.locator("button").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await feed.locator(".message").count(),3);
    assert.equal(await feed.locator(".ticketNote").count(),1);
    await page.locator("#count").click();
    await marks.first().click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await feed.locator("div").count(),0);
    const practice=page.locator("#practice");
    await practice.click();
    assert.ok(await film.evaluate(v=>v.paused));
    assert.equal(await page.locator("#choiceForm input:disabled").count(),i===3?2:0);
    assert.equal(await page.locator("#comparison").textContent(),"");
    const choice=["accept","reject","defer","defer","accept"][i];
    await page.locator('input[value="'+choice+'"]').check();
    await page.locator("#motive").fill("   ");
    await page.locator("#choiceForm button").click();
    assert.ok(await page.locator("#result").isHidden());
    const reason="LAB <test> · vérifier la cible "+i;
    await page.locator("#motive").fill(reason);
    await page.locator("#choiceForm button").click();
    assert.ok((await page.locator("#comparison").textContent()).includes(reason));
    assert.equal(await page.locator("#comparison test").count(),0);
    assert.equal((await page.locator("#comparison h2").textContent()).startsWith("Même"),i!==2);
    await checkPrintable("#printPractice",reason);
    const pending=page.waitForEvent("download");
    await page.locator("#exportPractice").click();
    const download=await pending;
    const record=JSON.parse(fs.readFileSync(await download.path(),"utf8"));
    assert.equal(record.choice,choice);
    assert.equal(record.justification,reason);
    assert.equal(record.production_authorized,false);
    assert.equal(record.action_authorized,false);
    assert.ok((await page.locator("#ref").textContent()).includes(record.evidence_id));
    assert.ok(record.recorded_event.includes(["autorisée","Refus","autorisée","Sans réponse","autorisée"][i]));
    await page.locator("#reviewPractice").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.ok((await page.locator("#latest").textContent()).includes(record.recorded_event));
    await practice.click();
    assert.equal(await page.locator("#motive").inputValue(),"");
    await page.keyboard.press("Escape");
    await marks.first().click();
    await page.waitForFunction(()=>!film.seeking);
    const upload=page.locator("#importPractice");
    await page.locator("#list button").nth((i+1)%5).click();
    await upload.setInputFiles(await download.path());
    await page.waitForSelector("#exercise[open] #result",{state:"visible"});
    assert.equal(await page.locator("#list button").nth(i).getAttribute("aria-pressed"),"true");
    assert.ok((await page.locator("#comparison").textContent()).includes(reason));
    assert.ok((await page.locator("#comparison").textContent()).includes("non authentifiés"));
    assert.equal(await page.locator("#comparison test").count(),0);
    await page.locator("#cancelPractice").click();
    const corrupt=[{recorded_reason:"inventé"},{action_authorized:true},{offset_ms:0},{scenario:"inconnu"},
      {justification:" "},{choice:i===3?"accept":"invalid"},{recording:"autre.webm"}];
    for(const patch of corrupt){
     await page.locator("#list button").nth(i).click();
     await upload.setInputFiles({name:"invalid.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify({...record,...patch}))});
     await page.waitForFunction(()=>document.querySelector("#importStatus").textContent.includes("refusé"));
     assert.equal(await page.locator("#exercise[open]").count(),0);
    }
    await page.waitForFunction(()=>film.readyState>=2);
    const helper=page.locator("#ask"),thread=page.locator("#thread");
    const topic=label=>page.locator("#topics").getByText(label,{exact:true}).click();
    await helper.click();
    assert.equal(await thread.textContent(),"");
    await topic("Rapport");
    assert.equal(await thread.locator("section").count(),0);
    await page.keyboard.press("Escape");
    await marks.filter({hasText:"Avis Critic"}).first().click();
    await page.waitForFunction(()=>!film.seeking);
    await helper.click();
    await page.locator("#query").fill("Pourquoi cette décision ?");
    await page.locator("#query").press("Enter");
    assert.equal(await thread.locator("section").count(),2);
    assert.ok((await thread.textContent()).includes("AGREE_CANDIDATE"));
    await topic("Mattermost");
    assert.equal(await thread.locator("section").count(),2);
    await page.locator("#dismiss").click();
    await page.locator("#toReport").click();
    await page.waitForFunction(()=>!film.seeking);
    await helper.click();
    await topic("Mattermost");
    assert.equal(await thread.locator("section").count(),5);
    await topic("HITL");
    assert.ok((await thread.textContent()).includes(i===3?"Sans réponse":"Réponse reçue"));
    await topic("Rapport");
    assert.ok((await thread.textContent()).includes("Suite · "));
    await topic("Mesures CLI");
    await thread.locator("section").filter({hasText:"Collecte CLI"}).locator("button").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.ok((await page.locator("#latest").textContent()).includes("Collecte CLI"));
    await helper.click();
    await topic("Rapport");
    assert.equal(await thread.locator("section").count(),0);
    await page.keyboard.press("Escape");
    await marks.first().click();
    await page.waitForFunction(()=>!film.seeking);
    const health=page.locator("#health");
    assert.equal(await health.textContent(),"Rapport à venir");
    assert.equal(await page.locator("#affected").textContent(),["3/3","1/3","3/3","3/3","3/3"][i]);
    assert.ok((await page.locator("#bars").textContent()).includes(["11,088","10,444","812,891","11,088","812,891"][i]));
    assert.equal(await page.locator("#bars em").count(),i===2||i===4?3:0);
    await page.locator("#toReport").click();
    await page.waitForFunction(()=>!film.seeking);
    const passed=i===0||i===2;
    assert.equal(await health.textContent(),passed?"PASS · 3 lectures HTTP 200":"Non effectué");
    assert.equal(await page.locator("#bars span").filter({hasText:"200 · "}).count(),passed?3:0);
    await page.locator("#toCli").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await health.textContent(),"Rapport à venir");
    assert.equal(await page.locator("#bars span").filter({hasText:"200 · "}).count(),0);
    assert.ok((await page.locator("#latest").textContent()).includes("Collecte CLI"));
    const cards=page.locator("#strip button");
    assert.ok(await cards.count()>=19);
    await page.locator("#strip img").evaluateAll(images=>Promise.all(images.map(async img=>{
     await img.decode();
     if(img.naturalWidth!==1920||img.naturalHeight!==1018)throw Error("unexpected screenshot dimensions");
    })));
    // Open a past screenshot while the player is already at the report.
    await page.locator("#toReport").click();
    await page.waitForFunction(()=>!film.seeking);
    const pausedAt=await page.locator("#film").evaluate(f=>f.currentTime);
    await page.locator("#openGrafana").click();
    await page.locator("#full").evaluate(img=>img.decode());
    assert.match(await page.locator("#caption").innerText(),/Grafana/);
    const relay=page.locator("#relayView");
    const verifyPair=async(index)=>{
     const found=await page.evaluate(idx=>{
      const ids=[[0,5],[1,6],[3,7]][idx];
      return ids.map(id=>{
       const frame=current.shots.find(s=>s.index===current.links.indexOf(id));
       return {src:current.folder+"/"+frame.file,title:current.events[id].title,reason:current.events[id].why};
      });
     },index);
     assert.equal(await relay.locator("section").count(),2);
     for(const [side,expected] of found.entries()){
      const card=relay.locator("section").nth(side);
      const img=card.locator("img");
      await img.evaluate(n=>n.decode());
      assert.equal(await img.getAttribute("src"),expected.src);
      assert.equal(await card.locator("h2").textContent(),expected.title);
      assert.equal(await card.locator("p").textContent(),expected.reason);
     }
     assert.ok(await relay.evaluate(d=>d.scrollWidth<=d.clientWidth));
    };
    await page.locator("#compareRelay").click();
    await verifyPair(0);
    for(const n of [1,2]){
     await relay.locator("#relayTabs button").nth(n).click();
     await verifyPair(n);
     if(n===1&&i===2&&width===1920){
      const pic=await page.screenshot();
      fs.writeFileSync("Studio/comparaison-critic.png",pic);
      fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  comparaison-critic.png\n");
     }
    }
    const followTab=relay.locator("#relayTabs").getByText("Décision et bilan",{exact:true});
    await followTab.click();
    const archived=await page.evaluate(()=>({
     steps:current.steps.filter(s=>s.index>current.links.indexOf(8)),
     title:current.outcome.title,question:current.events[8].title,
     report:current.folder+"/"+current.shots.find(s=>s.index===current.links.indexOf("report")).file
    }));
    assert.equal(await relay.locator("section h2").first().textContent(),archived.question);
    assert.equal(await relay.locator("section h2").last().textContent(),archived.title);
    const entries=relay.locator("#relayTimeline > div");
    assert.equal(await entries.count(),[5,3,5,1,4][i]);
    for(const [idx,step] of archived.steps.entries()){
     assert.equal(await entries.nth(idx).locator("strong").textContent(),step.title);
     assert.equal(await entries.nth(idx).locator("p").textContent(),step.detail);
    }
    assert.equal(await relay.locator(".noHealth").count(),passed?0:1);
    assert.equal(await relay.locator(".nextAction").count(),1);
    assert.ok(await relay.evaluate(d=>d.scrollWidth<=d.clientWidth));
    if(i===4&&width===1920){
     await relay.locator("img").evaluate(img=>img.decode());
     const pic=await page.screenshot();
     fs.writeFileSync("Studio/suite-hitl.png",pic);
     fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  suite-hitl.png\n");
    }
    await relay.locator("section nav button").last().click();
    assert.equal(await page.locator("#full").getAttribute("src"),archived.report);
    await page.locator("#compareRelay").click();
    assert.equal(await followTab.getAttribute("aria-pressed"),"true");
    assert.equal(await page.locator("#film").evaluate(f=>f.currentTime),pausedAt);
    await entries.first().locator("button").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await page.locator("dialog[open]").count(),0);
    assert.equal(await page.locator("#detail").textContent(),archived.steps[0].detail);
    await page.locator("#toReport").click();
    await page.waitForFunction(()=>!film.seeking);
    await page.locator("#openGrafana").click();
    await page.locator("#compareRelay").click();
    console.log("STUDIO_RELAY_OUTCOME_PASS",width,height,i);
    await page.keyboard.press("Escape");
    await relay.waitFor({state:"hidden"});
    assert.match(await page.locator("#caption").innerText(),/Grafana/);
    await page.locator("#compareRelay").click();
    await relay.locator("#relayTabs button").nth(2).click();
    const right=await relay.locator("img").last().getAttribute("src");
    await relay.locator("section button").last().click();
    assert.equal(await page.locator("#full").getAttribute("src"),right);
    await page.locator("#compareRelay").click();
    assert.equal(await relay.locator("#relayTabs button[aria-pressed=true]").innerText(),"Demande HITL");
    await relay.locator("section button").first().click();
    assert.match(await page.locator("#caption").innerText(),/Question HITL/);
    await page.locator("#closeShot").click();
    assert.equal(await page.locator("#film").evaluate(f=>f.currentTime),pausedAt);
    await page.locator("#openGrafana").click();
    await page.locator("#full").evaluate(img=>img.decode());
    console.log("STUDIO_RELAY_PAIR_PASS",width,height,i);
    await page.locator("#askShot").click();
    assert.equal(await thread.locator(".s3Graph > div").count(),3);
    assert.ok((await thread.innerText()).includes(["503","404","500 ms","503","500 ms"][i]));
    assert.match(await thread.innerText(),/reste à consulter/);
    assert.ok(!(await thread.innerText()).includes("Aucun contrôle de santé effectué"));
    if(width===1920&&i===2){
     const pic=await page.screenshot();
     fs.writeFileSync("Studio/assistant-grafana.png",pic);
     fs.appendFileSync("Studio/SHA256SUMS",require("node:crypto").createHash("sha256").update(pic).digest("hex")+"  assistant-grafana.png\n");
    }
    await topic("Rapport");
    assert.equal(await thread.locator("section").count(),1);
    await page.keyboard.press("Escape");
    await page.locator("#assistant").waitFor({state:"hidden"});
    assert.ok(await page.locator("#viewer").isVisible());
    assert.equal(await page.locator("#film").evaluate(f=>f.currentTime),pausedAt);
    await page.locator("#closeShot").click();
    await helper.click();await topic("Grafana");
    assert.ok((await thread.innerText()).includes(passed?"Contrôle historique du parcours":"Aucun contrôle de santé effectué"));
    await page.locator("#dismiss").click();
    await cards.filter({hasText:"Avis Critic"}).first().click();
    await page.locator("#askShot").click();
    assert.ok((await thread.innerText()).includes("AGREE_CANDIDATE"));
    await thread.locator("section button").first().click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await page.locator("dialog[open]").count(),0);
    assert.match(await page.locator("#marks button[aria-pressed=true]").innerText(),/Avis Critic/);
    console.log("STUDIO_SHOT_ASSISTANT_PASS",width,height,i);
    await cards.first().click();
    for(let k=0;k<await cards.count();k++){
     const card=cards.nth(k);
     assert.equal(await page.locator("#full").getAttribute("src"),await card.locator("img").getAttribute("src"));
     assert.ok((await page.locator("#caption").textContent()).includes(await card.textContent()));
     if(k+1<await cards.count())await page.keyboard.press("ArrowRight");
    }
    await page.locator("#seekShot").click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await cards.last().getAttribute("aria-pressed"),"true");
    assert.equal(await marks.nth(Number(await cards.last().getAttribute("data-index"))).getAttribute("aria-pressed"),"true");
    await cards.first().click();
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("dialog[open]").count(),0);
    const steps=page.locator("#steps button");
    assert.equal(await steps.count(),[10,8,10,6,9][i]);
    for(const [j,step] of (await steps.all()).entries()){
     await step.click();
     await page.waitForFunction(()=>!film.seeking);
     assert.equal(await step.getAttribute("aria-pressed"),"true");
     const detail=await page.locator("#detail").textContent();
     assert.ok(detail.trim());
     if(j===2)assert.ok(detail.includes("python incident_cli.py")&&detail.includes("HTTP"));
     if(j===5)assert.ok(detail.includes(i===3?"Aucune exécution":"ne vaut pas approbation"));
    }
    assert.ok((await page.locator("#latest").textContent()).includes(["Santé · PASS","Décision · Refus",
      "Santé · PASS","Sans réponse","Échec sim"][i]));
    await marks.first().click();
    await page.waitForFunction(()=>!film.seeking);
    assert.equal(await page.locator("#steps [aria-pressed=true]").count(),0);
    assert.ok((await page.locator("#detail").textContent()).includes("Choisissez une étape"));
    const panel=page.locator("#synced");
    const rows=page.locator("#events article");
    const labels=["Avis Analyst","Avis Critic","Politique","Question HITL","Mattermost · Rattachement",
      "Mattermost · Analyst","Mattermost · Critic","Mattermost · Question SRE","Mattermost · Décision attendue"];
    assert.equal(await rows.locator("button").count(),10);
    for(const [j,label] of labels.entries()){
     const row=rows.nth(j);
     const jumps=await row.locator("button").all();
     assert.equal(jumps.length,j===0?2:1);
     for(const [k,jump] of jumps.entries()){
      await jump.click();
      await page.waitForFunction(()=>!film.seeking);
      assert.equal(await row.getAttribute("aria-current"),"true");
      assert.equal(await panel.locator("p").textContent(),await row.locator("p").textContent());
      assert.equal(await panel.locator("strong").textContent(),await row.locator("strong").textContent());
      assert.equal(await marks.filter({hasText:label}).nth(k).getAttribute("aria-pressed"),"true");
     }
    }
    await marks.filter({hasText:"Rapport"}).click();
    await page.waitForFunction(()=>!film.seeking);
    assert.ok((await panel.textContent()).includes(["Santé LAB vérifiée","Refus · ticket ouvert","Santé LAB vérifiée",
      "Aucune autorisation","Échec · escalade"][i]));
    assert.ok((await panel.textContent()).includes("Suite · "));
    await marks.nth(10).click();
    await page.waitForFunction(()=>film.currentTime>1&&!film.seeking);
    await marks.last().click();
    await page.waitForFunction(()=>film.currentTime>=film.duration-0.2&&!film.seeking);
    await marks.first().click();
    await page.waitForFunction(()=>film.currentTime<0.2&&!film.seeking);
    assert.equal(await page.locator("article[aria-current=true]").count(),0);
    assert.equal(await panel.locator("small").textContent(),"LECTURE GUIDÉE");
    await film.evaluate(v=>v.play());
    await page.waitForFunction(()=>film.currentTime>0.1);
    await film.evaluate(v=>v.pause());
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   }
   for(const [pair,split,target] of [[0,5,3],[1,8,4]]){
    await page.locator("#openPaths").click();
    assert.equal(await page.locator("#pairs button").count(),2);
    await page.locator("#pairs button").nth(pair).click();
    const stage=page.locator("#stages button");
    assert.equal(await page.locator("#stages [aria-pressed=true]").getAttribute("data-step"),String(split));
    const cols=page.locator("#branches section");
    assert.equal(await cols.count(),2);
    const left=cols.first(),right=cols.last();
    for(const button of await stage.all()){
     await button.click();
     const step=Number(await button.getAttribute("data-step"));
     await page.locator("#branches img").evaluateAll(images=>Promise.all(images.map(img=>img.decode())));
     const missing=step>split;
     assert.equal(await right.locator("button").count(),missing?0:1);
     if(missing)assert.ok((await right.textContent()).includes("Étape non atteinte"));
     if(step>=0&&step<split)assert.equal(await left.locator("p").textContent(),await right.locator("p").textContent());
     if(step===split)assert.notEqual(await left.locator("strong").textContent(),await right.locator("strong").textContent());
    }
    await stage.nth(split-4).click();
    const expected=await right.locator("strong").textContent();
    await right.locator("button").click();
    await page.waitForFunction(title=>document.querySelector("#latest").textContent.includes(title)&&!film.seeking,expected);
    assert.equal(await page.locator("#list button").nth(target).getAttribute("aria-pressed"),"true");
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
