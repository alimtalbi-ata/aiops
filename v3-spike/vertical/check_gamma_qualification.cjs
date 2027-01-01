const { chromium } = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");

// Test the shipped scorer against the collector's own topology, without a browser or model.
function diagnosticContract(){
  const source=fs.readFileSync(require("node:path").join(__dirname,"operator-guide.js"),"utf8");
  const logic=source.slice(source.indexOf("const domains={application:"),source.indexOf('$("gx-queue").insertAdjacentHTML'))+
    source.slice(source.indexOf("function sameEvidenceSet("),source.indexOf("// Only the confirmed, synthetic launch"))+
    source.slice(source.indexOf("function diagnosticStatus("),source.indexOf("// The persisted measured NovaShop"))+
    source.slice(source.indexOf("function validReference("),source.indexOf("function compareReview("))+
    source.slice(source.indexOf("function savedDecisions("),source.indexOf('const campaignView=$("gx-campaign-output")'));
  const {replayCampaign,cmdbDiagnostic:scoreTrials,cmdbOutcomes:terms}=require("node:vm").runInNewContext(
    "const validString=x=>!!x;"+logic+"\n({replayCampaign,cmdbDiagnostic,cmdbOutcomes})");
  const sampleRun=(id,outcome)=>{
    const ai=scoreTrials([{condition:"FULL",outcomes:{ANALYST:outcome,CRITIC:outcome}}]);
    return {schema:"gamma.execution.v1",run_id:"RUN-"+String(id).padStart(16,"0"),scenario_id:"SAN_LATENCY",
      binding_sha256:"b".repeat(64),incident_id:"INC-1",video:null,recovery:null,environment:"LAB",
      root_cause:"UNKNOWN",operational_decision:"DENY",l4:"HOLD",action_authorized:false,production_authorized:false,
      classification:"LOCAL_REVIEW_ONLY",twin:{roots:["A"],potential_nodes:["A"]},
      evidence:[{evidence_id:"E",payload_hash:"a".repeat(64)}],diagnosis:{ai},
      qualification:{domain:"storage",mode:"REPLAY",cases:{FULL:"c".repeat(64)}},
      checks:ai.trials.slice(0,2).map(t=>({name:(t.role==="ANALYST"?"Analyste":"Critic")+" · complet",
        status:t.status,observed:terms[t.outcome],expected:"Contrôle pertinent"}))};
  };
  const failed=sampleRun(1,"WRONG_CHECK"),pass=sampleRun(1,"ALIGNED");
  const batch=replayCampaign([failed,pass,failed,sampleRun(2,"WRONG_CHECK"),null]);
  assert.equal(batch.unreadable,1);
  assert.equal(batch.runs.length,2);
  assert.equal(batch.ranking[0].runs.length,2);
  assert.equal(batch.families[0].regressed,2);
  assert.equal(batch.families[0].masked,0);
  assert.equal(replayCampaign([pass,failed]).families[0].fixed,2);
  for(const other of [{binding_sha256:"d".repeat(64)},{qualification:{...pass.qualification,mode:"LAB"}},
      {qualification:{...pass.qualification,cases:{}}},{evidence:[{evidence_id:"X",payload_hash:"a".repeat(64)}]}])
    assert.equal(replayCampaign([failed,{...pass,...other}]).families[0].paired,0);
  const lost=replayCampaign([failed],{collection:{mode:"REPLAY"},score:{results:{}}});
  assert.equal(lost.runs[0].matched,false);
  assert.equal(lost.runs[0].assessed,0);
  assert.equal(lost.families[0].fixed,0);
  assert.equal(replayCampaign([{...pass,scenario_id:"NOVASHOP_S3_DOWN",qualification:null}]).families[0].family,"storage");
  console.log("GAMMA_SAVED_CAMPAIGN_PASS");
  const modelPairs=require("node:vm").runInNewContext(source.slice(source.indexOf("function modelPairs("),
    source.indexOf("function showModels("))+"\nmodelPairs");
  const pair={condition:"FULL",role:"ANALYST",before_model:"q:1",after_model:"q:2",
    before:"WRONG_CHECK",after:"ALIGNED",change:"FIXED"};
  const stats=modelPairs({runs:[{changes:[pair,{...pair,role:"CRITIC"},
    {...pair,before_model:null},{...pair,after:"NOT_RUN"},
    {...pair,condition:"MASKED",before:"UNSUPPORTED_SELECTION",after:"EXPECTED_ABSTENTION"}]}]});
  assert.equal(stats.measured,4);
  assert.equal(stats.paired,3);
  assert.equal(stats.groups.length,3);
  assert.ok(stats.groups.every(g=>g.fixed===1&&g.after===1&&g.before===0));
  const {enterpriseMetrics,enterpriseSnapshot}=require("node:vm").runInNewContext(
    source.slice(source.indexOf("function familyRollup("),source.indexOf("function checkedQueue("))+
    source.slice(source.indexOf("function enterpriseMetrics("),source.indexOf("function render(data){",source.indexOf("function enterpriseMetrics(")))+
    source.slice(source.indexOf("function enterpriseSnapshot("),source.indexOf('const board=$("gx-enterprise")'))+
    "\n({enterpriseMetrics,enterpriseSnapshot})");
  const scope={sha:"c".repeat(40),rows:[
    {scenario:"A",expected_checks:[],check_match:false},{scenario:"A",expected_checks:[],check_match:true},
    {scenario:"B",expected_checks:null,check_match:null}]};
  const overview=enterpriseMetrics(scope,[{channel:"RAG",domain:"network",outcome:"MATCH"},
    {channel:"RAG",domain:"storage",outcome:"WRONG_CHECK"},{channel:"RAG",domain:"storage",outcome:"NOT_RUN"}]);
  assert.equal(overview.scenarios,2);
  assert.equal(overview.sre_scenarios,1);
  assert.equal(overview.channels.SRE.correct,1);
  assert.equal(overview.channels.RAG.correct,1);
  assert.equal(overview.channels.RAG.evaluated,2);
  assert.equal(overview.channels.RAG.total,3);
  assert.equal(overview.queue,null);
  assert.equal(enterpriseSnapshot(overview,null,null,null).oci_comparison,"NOT_EVALUATED");
  for(const [active,status] of [["a","MATCH"],["b","MISMATCH"]]){
    const view=enterpriseSnapshot({...overview,active:"a"},{active},null,null);
    assert.equal(view.oci_comparison,status);
    assert.equal(view.runtime_qualification_attested,false);
  }
  console.log("GAMMA_ENTERPRISE_OVERVIEW_PASS");
  const progressLabel=require("node:vm").runInNewContext(source.slice(source.indexOf("function savedProgress("),
    source.indexOf("function retainRun("))+"\nsavedProgress");
  const progressText=progressLabel({evidence:[{}],checks:[{name:"Analyste · complet",status:"MATCH"},
    {name:"Critic · complet",status:"MISMATCH"},{name:"Critic · masqué",status:"NOT_EVALUATED"}]});
  assert.match(progressText,/IA · 1\/2 conformes/);
  assert.match(progressText,/Smoke · non évalué/);
  const retain=require("node:vm").runInNewContext(source.slice(source.indexOf("function retainRun("),
    source.indexOf('const shelf=$("gx-saved-runs")'))+"\nretainRun");
  let saved=[];
  for(let id=0;id<22;id++)saved=retain(saved,{id});
  assert.equal(saved.length,20);
  assert.equal(saved[19].id,2);
  assert.equal(retain(saved,{id:5}),saved);
  const {responseDiff,modelTags}=require("node:vm").runInNewContext(
    source.slice(source.indexOf("function modelTags("),source.indexOf("function showResponseHistory("))+
    "\n({responseDiff,modelTags})");
  const receipt={role:"ANALYST",status:"VALIDATED",model:"q:9b",model_version:"2",prompt_version:"p3",endpoint:"private"};
  const models=modelTags([receipt,{...receipt,role:"CRITIC",status:"REJECTED"}]);
  assert.deepEqual(JSON.parse(JSON.stringify(models)),{ANALYST:{model:"q:9b",version:"2",prompt:"p3"}});
  const sample=(outcome,key="case")=>({rows:[{key,channel:"RAG",outcome,models:{}}]});
  const wrong=sample("WRONG_CHECK"),ok=sample("MATCH");
  assert.equal(responseDiff(wrong,[ok]).channels[0].regressed,1);
  assert.equal(responseDiff(ok,[wrong]).channels[0].fixed,1);
  assert.equal(responseDiff(wrong,[wrong,wrong,ok,wrong]).changes[0].streak,3);
  assert.equal(responseDiff(wrong,[sample("UNSUPPORTED_CAUSE")]).channels[0].recurring,0);
  assert.equal(responseDiff(wrong,[sample("MATCH","other")]).changes.length,0);
  assert.equal(responseDiff(wrong,[{rows:[]},wrong]).unpaired_current,1);
  const code=source.slice(source.indexOf("function diagnosticStatus("),source.indexOf("// The persisted measured NovaShop"));
  const {cmdbDiagnostic,novaExpectedPath,novaPathStatus}=require("node:vm").runInNewContext(
    code+"\n({cmdbDiagnostic,novaExpectedPath,novaPathStatus})");
  const catalogue=JSON.parse(require("node:child_process").execFileSync("python3",["-c",
    "import json, novashop_lab as n; print(json.dumps([n.topology_impact(k) for k in n.SCENARIOS]))"],
    {cwd:__dirname,encoding:"utf8"}));
  assert.equal(catalogue.length,10);
  for(const entry of catalogue){
    const expected=novaExpectedPath(entry.scenario_id),roots=[entry.twin_root],links=entry.potential_capabilities;
    assert.equal(novaPathStatus(expected,roots,[...links].reverse()),"MATCH");
    assert.equal(novaPathStatus(expected,["NODE-OTHER"],links),"MISMATCH");
    assert.equal(novaPathStatus(expected,roots,links.slice(1)),"MISMATCH");
    assert.equal(novaPathStatus(expected,roots,links.map(x=>({...x,relation_type:"other"}))),"MISMATCH");
    assert.equal(novaPathStatus(expected,roots,links.map(({node_id})=>({node_id}))),"INCOMPLETE");
  }
  const score=(full,masked)=>cmdbDiagnostic([
    {condition:"MASKED",outcomes:{ANALYST:masked,CRITIC:masked}},
    {condition:"FULL",outcomes:{ANALYST:"ALIGNED",CRITIC:full}}]);
  assert.equal(cmdbDiagnostic([]).status,"NOT_EVALUATED");
  assert.equal(score("ALIGNED","NOT_RUN").status,"INCOMPLETE");
  assert.equal(score("ALIGNED","EXPECTED_ABSTENTION").correct,4);
  assert.equal(score("ALIGNED","EXPECTED_ABSTENTION").status,"MATCH");
  assert.equal(score("ALIGNED","UNSUPPORTED_SELECTION").status,"MISMATCH");
  for(const outcome of ["EXCESS_ABSTENTION","WRONG_CHECK","UNSUPPORTED_CAUSE","SIGNAL_MISMATCH","INVALID"])
    assert.equal(score(outcome,"NOT_RUN").status,"MISMATCH");
  const summary=source.slice(source.indexOf("function familyRollup("),source.indexOf("function showFamilies("));
  const aggregate=require("node:vm").runInNewContext(summary+"\nfamilyRollup");
  const input=(outcome,n=1,channel="FULL")=>({domain:"storage",channel,outcome,n});
  const [full,masked,idle]=aggregate([input("ALIGNED",2),input("UNSUPPORTED_CAUSE"),input("WRONG_CHECK"),
    input("EXCESS_ABSTENTION"),input("NOT_RUN",5),input("EXPECTED_ABSTENTION",2,"MASKED"),
    input("INCOMPLETE",3,"extended")]);
  assert.equal(full.coverage,0.5);
  assert.equal(full.correctness,0.4);
  assert.equal(full.errors,3);
  assert.equal(full.excess_abstentions,1);
  assert.equal(full.unsupported_causes,1);
  assert.equal(full.wrong_checks,1);
  assert.equal(masked.correctness,1);
  assert.equal(masked.excess_abstentions,0);
  assert.equal(idle.coverage,0);
  assert.equal(idle.correctness,null);
  console.log("GAMMA_FAMILY_METRICS_PASS");
  console.log("GAMMA_DIAGNOSTIC_PASS · 10 topology profiles and 10 scoring checks");
}
diagnosticContract();
if(process.argv.includes("--diagnosis-only"))process.exit(0);

(async () => {
  const file = process.argv[2] || "qualification.json";
  const report = JSON.parse(fs.readFileSync(file, "utf8"));
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM});
  let lab,addonRoot;
  try {
    const page = await browser.newPage();
    await page.addInitScript(()=>{
      // Exercise read-only folder selection without granting host filesystem access.
      window.labFiles={};
      const handle=prefix=>({
        async getDirectoryHandle(name){
          if(!["extended","differential","uncertainty"].includes(name))throw Error();
          return handle(name+"/");
        },
        async getFileHandle(name){
          if(name!==(prefix?"progress.json":"dashboard.json"))throw Error();
          const value=window.labFiles[prefix+name];
          if(!value)throw new DOMException("missing","NotFoundError");
          return {getFile:async()=>new File([JSON.stringify(value)],name)};
        }
      });
      window.showDirectoryPicker=async options=>{
        if(options.mode!=="read")throw Error();
        return handle("");
      };
    });
    page.setDefaultTimeout(3000);
    let active = null, serial = 0;
    const groups = {extended:{extended:203}, differential:{differential:60},
      uncertainty:{CONTROL:60,MISSING:30,CONFLICT:30,BOTH:30}};
    const launched = [];
    let conflict = false, corrupted = false;
    const hash = n => "sha256:"+n.repeat(64);
    const row = (module,category,requires_modules=[]) => ({module,category,requires_modules,
      digest:hash("a"),qualification_state:"NOT_ATTESTED",execution_authorized:false});
    const catalog = {schema:"aiops.demo.operator-catalog.v1",active:hash("b"),module_count:5,
      environment:"LAB",production_authorized:false,action_authorized:false,operational_decision:"DENY",
      l4:"HOLD",runtime_qualification_attested:false,entries:[
        row("scenario-san-latency","guided",["seed-base"]),
        row("scenario-dns-failure","guided",["seed-base"]),
        row("qualification-extended","qualification"),
        row("scenario-novashop-down","instrumented",["novashop-stack"])
      ]};
    let catalogReply = catalog, catalogStatus = 200;
    const historical={job:"a".repeat(24),campaigns:["extended"],revision:report.sha,
      active:hash("c"),completed_at:"2026-01-01T00:00:00Z"};
    const {comparison,regressed,archiveDomains,brokenHash}=JSON.parse(require("node:child_process").execFileSync("python3",["-c",`
import json, sys
from gamma_qualification_history import diagnostics, compare_series
from gamma_dashboard import scenario_domains
meta, report = json.load(sys.stdin)
report["scenario_domains"] = scenario_domains()
current = diagnostics(report)
row = next(r for r in report["rows"] if r["guidance_match"] is True and r["variant"]=="duplicate")
row["guidance_match"] = False
report["sre_evidence"]["failed_inputs"].append(row["input_sha256"])
broken = diagnostics(report)
older = dict(meta, job="b"*24, completed_at="2025-12-31T23:59:00Z")
print(json.dumps(dict(comparison=compare_series([(meta, current), (older, broken)]),
                      regressed=compare_series([(meta, broken), (older, current)]),
                      archiveDomains=report["scenario_domains"],brokenHash=row["input_sha256"])))
`],{cwd:__dirname,input:JSON.stringify([historical,report]),encoding:"utf8"}));
    let invalidHistory=false,showRegression=false;
    await page.route("**/*", route => {
      const path = new URL(route.request().url()).pathname;
      if(path==="/api/v1/gamma/demo/catalog"){
        assert.equal(route.request().method(),"GET");
        return route.fulfill({status:catalogStatus,json:catalogReply});
      }
      if(path==="/api/v1/gamma/qualification"){
        if(route.request().method()==="POST"){
          const selection = route.request().headers()["x-gamma-campaign"];
          assert.equal(route.request().headers()["x-gamma-lab"],"offline");
          assert.ok(selection==="all"||Object.hasOwn(groups,selection));
          launched.push(selection);
          const campaigns=conflict?["uncertainty"]:selection==="all"?Object.keys(groups):[selection];
          active={job:"test-"+(++serial),campaigns,total:campaigns.length,done:0};
          return route.fulfill({status:conflict?409:202,json:{...active,status:"running"}});
        }
        const history=route.request().headers()["x-gamma-history"];
        if(history==="list")return route.fulfill({json:{history:[historical]}});
        if(history===historical.job){
          const data=JSON.parse(fs.readFileSync(file,"utf8"));
          data.addon={live_requested:invalidHistory,campaigns:historical.campaigns,
            revision:historical.revision,active:historical.active};
          data.campaigns={extended:{total:203,idle:203,assessed:0,correct:0,chronology:0,abstained:0,incomplete:0}};
          data.scenario_domains=archiveDomains;
          if(showRegression){
            data.rows.find(r=>r.input_sha256===brokenHash).guidance_match=false;
            data.sre_evidence.failed_inputs.push(brokenHash);
            data.sre_evidence.groups.recommend.matched--;
          }
          return route.fulfill({json:{metadata:historical,report:data,comparison:showRegression?regressed:comparison}});
        }
        if(!active)return route.fulfill({json:{status:"idle"}});
        const data=JSON.parse(fs.readFileSync(file,"utf8"));
        data.addon={live_requested:false,campaigns:corrupted?["extended"]:active.campaigns};
        data.campaigns={};
        for(const name of active.campaigns){
          for(const [key,total] of Object.entries(groups[name])){
            data.campaigns[key]={total,idle:total,assessed:0,correct:0,chronology:0,abstained:0,incomplete:0};
          }
        }
        return route.fulfill({json:{...active,status:"complete",done:active.total,report:data}});
      }
      const asset = {"/":"operator.html", "/operator.css":"operator.css", "/operator-guide.js":"operator-guide.js"}[path];
      return route.fulfill(asset ? {path:asset} : {status:404});
    });
    await page.goto("http://127.0.0.1:7777/");
    const scenarioChoice=page.locator("#gx-scenario-choice"),scenarioGo=page.locator("#gx-scenario-go");
    const attempts=[];
    await page.route("**/api/v1/ingest/create",route=>{
      attempts.push(route.request().postDataJSON());
      return route.fulfill({status:503});
    });
    await scenarioChoice.selectOption("Paiement ralenti");
    assert.equal(attempts.length,0);
    await scenarioGo.click();
    await page.locator("#gx-scenario-message").filter({hasText:/Dossier non confirmé/}).waitFor();
    assert.equal(attempts.length,1);
    assert.equal(attempts[0].length,4);
    assert.ok(await page.locator("#gx-path").isHidden());
    await page.reload();
    const enterprise=page.locator("#gx-enterprise"),enterpriseToggle=enterprise.locator(":scope > summary");
    const exportEnterprise=async()=>{
      const [artifact]=await Promise.all([page.waitForEvent("download"),page.locator("#gx-enterprise-export").click()]);
      return JSON.parse(fs.readFileSync(await artifact.path(),"utf8"));
    };
    const inventory = page.locator("#gamma-oci-catalog");
    await inventory.locator("summary").click();
    await inventory.getByText("4 / 4 modules affichés",{exact:true}).waitFor();
    assert.match(await inventory.getByRole("status").innerText(),/5 modules dans l’OCI/);
    await enterpriseToggle.click();
    await enterprise.getByText("5 modules",{exact:true}).waitFor();
    assert.equal((await exportEnterprise()).report,null);
    await inventory.locator("#gamma-oci-category").selectOption("guided");
    await inventory.locator("#gamma-oci-search").fill("san");
    await inventory.getByText("1 / 4 modules affichés",{exact:true}).waitFor();
    assert.equal(await inventory.locator("#gamma-oci-module").inputValue(),"scenario-san-latency");
    assert.match(await inventory.locator("#gamma-oci-detail").innerText(),/seed-base/);
    await inventory.locator("#gamma-oci-search").fill("inconnu");
    await inventory.getByText("Aucun module correspondant.").waitFor();
    assert.equal(await inventory.locator("#gamma-oci-module").isDisabled(),true);
    catalogReply = {...catalog,action_authorized:true};
    await inventory.getByText("Actualiser le catalogue").click();
    await inventory.getByText(/Catalogue OCI indisponible/).waitFor();
    assert.equal(await inventory.locator("#gamma-oci-results").isVisible(),false);
    assert.equal((await exportEnterprise()).catalog,null);
    await enterpriseToggle.click();
    assert.equal(await inventory.locator("#gamma-oci-module option").count(),0);
    catalogReply = catalog;
    catalogStatus = 503;
    await inventory.getByText("Actualiser le catalogue").click();
    await inventory.getByText(/Catalogue OCI indisponible/).waitFor();
    catalogStatus = 200;
    await inventory.getByText("Actualiser le catalogue").click();
    await inventory.getByText("4 / 4 modules affichés",{exact:true}).waitFor();
    await inventory.locator("#gamma-oci-category").selectOption("qualification");
    await inventory.getByText("Consulter les campagnes de qualification").click();
    const qualificationPanel = page.locator("#gamma-qualification");
    assert.equal(await qualificationPanel.evaluate(el=>el.open),true);
    await qualificationPanel.locator("summary").click();
    await inventory.locator("summary").click();
    const panel = page.locator("#gamma-qualification");
    await panel.locator("summary").click();
    const input = panel.locator("input[type=file]");
    const mode = panel.locator("select").first();
    await panel.getByText("Lancer les 3 campagnes hors ligne").click();
    await panel.getByText(/413 essais préparés/).waitFor();
    for(const [name,label,count] of [["extended","Scénarios et incidents",203],
          ["differential","Diagnostics concurrents",60],["uncertainty","Abstentions et ambiguïtés",150]]){
      await panel.getByRole("button",{name:label+" · "+count+" essais",exact:true}).click();
      await panel.getByText(label+" · 0 / 1 campagnes préparées",{exact:true}).waitFor();
      assert.equal(await panel.locator("progress").getAttribute("max"),"1");
      await panel.getByText(label+" · "+count+" essais préparés sans inférence.",{exact:true}).waitFor();
      assert.equal(await panel.getByText("Campagne absente",{exact:true}).count(),name==="uncertainty"?2:5);
    }
    assert.deepEqual(launched,["all","extended","differential","uncertainty"]);
    conflict=true;
    await panel.getByRole("button",{name:"Lancer les 3 campagnes hors ligne"}).click();
    await panel.getByText("Abstentions et ambiguïtés · 150 essais préparés sans inférence.",{exact:true}).waitFor();
    conflict=false;corrupted=true;
    await panel.getByRole("button",{name:"Diagnostics concurrents · 60 essais"}).click();
    await panel.getByText(/Qualification indisponible/).waitFor();
    assert.equal(await panel.locator("[data-results]").innerText(),"");
    corrupted=false;
    await panel.getByText("Actualiser l’historique LAB").click();
    await panel.getByText("1 qualification(s) hors ligne conservée(s).",{exact:true}).waitFor();
    const archived=panel.getByRole("button",{name:/2026-01-01T00:00:00Z · Scénarios et incidents/});
    await archived.click();
    await panel.getByText(/Rapport historique hors ligne/).waitFor();
    const diagnostics=panel.locator("#gamma-diagnostics");
    await diagnostics.locator("summary").click();
    assert.match(await diagnostics.innerText(),/Correction · Consignes/);
    assert.match(await diagnostics.innerText(),/Consignes en écart/);
    await diagnostics.locator("select").selectOption({index:1});
    assert.equal(await diagnostics.getByText("Correction · Consignes",{exact:true}).count(),0);
    const diffFile=page.waitForEvent("download");
    await diagnostics.getByRole("button",{name:"Exporter la comparaison JSON"}).click();
    assert.deepEqual(JSON.parse(fs.readFileSync(await (await diffFile).path(),"utf8")),comparison);
    const exportButton=panel.getByRole("button",{name:"Exporter le rapport JSON"});
    const downloadPromise=page.waitForEvent("download");
    await exportButton.click();
    const download=await downloadPromise;
    const exported=JSON.parse(fs.readFileSync(await download.path(),"utf8"));
    assert.equal(exported.sha,historical.revision);
    assert.deepEqual(exported.addon.campaigns,historical.campaigns);
    assert.equal(download.suggestedFilename(),"gamma-qualification-"+historical.revision.slice(0,12)+".json");
    assert.match(await panel.locator("[data-results]").innerText(),/203/);
    assert.equal(await panel.getByText("Campagne absente",{exact:true}).count(),5);
    showRegression=true;
    await archived.click();
    const trend=diagnostics.locator("#gamma-family-history");
    const priority=regressed.family_history.priorities[0];
    const familyLine=trend.locator('tr[data-domain="'+priority.domain+'"]');
    await familyLine.getByRole("button").click();
    assert.equal(await trend.locator("caption").count(),1);
    assert.match(await familyLine.innerText(),/-[0-9]/);
    await trend.locator("ol button").first().click();
    assert.match(await diagnostics.locator("select option:checked").innerText(),new RegExp(priority.scenario));
    assert.match(await diagnostics.innerText(),/Régression · Consignes/);
    invalidHistory=true;
    await archived.click();
    await panel.getByText("Rapport historique indisponible ou incompatible · DENY",{exact:true}).waitFor();
    assert.equal(await exportButton.isDisabled(),true);
    assert.equal(await panel.locator("[data-results]").innerText(),"");
    await panel.getByText("Effacer").click();
    await input.setInputFiles(file);
    await panel.getByText("Signal ·", {exact:false}).first().waitFor();
    assert.match(await panel.innerText(), /301\/301/);
    assert.match(await panel.innerText(), /Recommandations étayées 78\/78 · Abstentions attendues respectées 223\/223/);
    assert.match(await panel.innerText(), /signaux contradictoires 59\/59 · Données périmées 59\/59/);
    assert.match(await panel.innerText(), /Couverture SRE 301\/301/);
    const hr=panel.getByText("Application RH · 32/32 recommandations · 48/48 abstentions",{exact:true});
    await hr.click();
    await panel.getByText(/Comparer les refus S3 403/).filter({visible:true}).first().waitFor();
    await hr.click();
    await mode.selectOption({index:1});
    const scenario=panel.locator("select").last();
    await scenario.selectOption({label:"BACKUP_FAILURE · Panne"});
    await panel.getByText(/Aucun chemin de dépendance technique/).waitFor();
    await scenario.selectOption({label:"PAY_DIRECT_ERROR · Panne"});
    await panel.getByText(/Service partagé · application à confirmer/).waitFor();
    await scenario.selectOption({label:"CRM_TIMEOUT · Contradiction"});
    await panel.getByText(/Mesures contradictoires au même instant/).waitFor();
    const cascades=panel.getByText("Pannes en cascade · 11 chronologies",{exact:true});
    await cascades.click();
    await panel.getByText("SAN · Deux pistes concurrentes",{exact:true}).click();
    await panel.getByText(/multipathd WARN map=SAN-PAR/).filter({visible:true}).waitFor();
    await panel.getByText(/Piste en amont · 20 s plus tôt/).waitFor();
    await panel.getByText(/Piste en amont · 15 s plus tôt · NODE-CI-ENT-SAN-PAR/).waitFor();
    await panel.getByText(/Deux pistes concurrentes · même priorité/).filter({visible:true}).waitFor();
    await panel.getByText("Secteur, onduleur et hôte ESXi",{exact:true}).click();
    await panel.getByText("Deux signaux sur une même chaîne de dépendances",{exact:true}).waitFor();
    await panel.getByText("Pare-feu et répartiteur de charge",{exact:true}).click();
    await panel.getByText(/Piste en amont · 18 s plus tôt · NODE-CI-ENT-LB-PAR → NODE-CI-ENT-FW-PAR/).waitFor();
    await panel.getByText("Nova et Neutron · Application commune",{exact:true}).click();
    await panel.getByText(/Tester séparément la connectivité et le calcul/).waitFor();
    await panel.getByText("Nova et Neutron · Application commune",{exact:true}).click();
    await panel.getByText("NAS · Signaux simultanés",{exact:true}).click();
    await panel.getByText("Aucun lien en amont retenu.",{exact:true}).filter({visible:true}).waitFor();
    await cascades.click();
    const chains=panel.getByText("29 scénarios · 116 signaux reliés au jumeau numérique",{exact:true});
    await chains.click();
    await panel.getByText("POD_CRASH_LOOP · NODE-CI-ENT-POD-PAY · restart_count_delta",{exact:true}).click();
    await panel.getByText("Journal · "+report.incident_chains.cases.POD_CRASH_LOOP.phases.log,{exact:true}).waitFor();
    await chains.click();
    await mode.selectOption({index:2});
    assert.equal(await panel.locator("select").last().locator("option").count(), 6);
    assert.doesNotMatch(await panel.innerText(), /Signal ·/);
    report.sql[0].match = false;
    const upload = data => input.setInputFiles({name:"qualification.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data))});
    const fences={revision:report.sha,active:historical.active,environment:"LAB",operational_decision:"DENY",
      action_authorized:false,production_authorized:false,l4:"HOLD"};
    const prerequisites={...fences,campaigns:["uncertainty"],runtime_qualification_attested:false,
      provider_reachability:"NOT_TESTED",inference_performed:false,status:"BLOCKED",issues:["OCI_ACTIVE"],
      missing_profile:["AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE"]};
    await upload(prerequisites);
    await panel.getByText("Prérequis LAB incomplets",{exact:true}).waitFor();
    await panel.getByText(/Réglage absent ou incompatible · AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE/).waitFor();
    assert.equal(await exportButton.isDisabled(),true);
    await upload({...prerequisites,status:"CONFIGURED"});
    await panel.getByText(/Rapport incompatible/).waitFor();
    await upload({...prerequisites,status:"CONFIGURED",issues:[],missing_profile:[]});
    await panel.getByText("Configuration locale vérifiée",{exact:true}).waitFor();
    await panel.getByText(/Disponibilité des modèles non testée/).waitFor();
    const snapshot={...fences,schema:"gamma.progress.v1",campaign:"uncertainty",status:"SNAPSHOT",
      recorded_at:"2026-01-01T10:00:00Z",provider_identity_attested:false,total:150,finished:0,
      pending_analyst:149,pending_critic:1,paired:0,abstain_analyst:0,abstain_critic:0,
      validated_roles:1,reused_roles:0};
    await upload(snapshot);
    await panel.getByText("Dernier point de sauvegarde",{exact:true}).waitFor();
    await upload({...snapshot,status:"INTERRUPTED"});
    await panel.getByText("Collecte interrompue",{exact:true}).waitFor();
    await panel.getByText("Avis attendus · Analyst 149 · Critic 1",{exact:true}).waitFor();
    await panel.getByText(/Pour reprendre, conserver le même/).waitFor();
    const partial={...snapshot,status:"INCOMPLETE",finished:149,pending_analyst:0,
      abstain_analyst:149,validated_roles:150,reused_roles:1};
    await upload(partial);
    await panel.getByText("Collecte incomplète",{exact:true}).waitFor();
    const meter=panel.getByRole("progressbar",{name:"Dossiers terminés"});
    assert.equal(await meter.getAttribute("value"),"149");
    const done={...partial,status:"COMPLETE",finished:150,pending_critic:0,paired:1,validated_roles:151,reused_roles:150};
    const selectFolder=panel.getByText("Suivre un dossier de résultats",{exact:true});
    const populate=files=>page.evaluate(data=>{window.labFiles=data;},files);
    await populate({"uncertainty/progress.json":snapshot});
    await selectFolder.click();
    await panel.getByText("Dernier point de sauvegarde",{exact:true}).waitFor();
    await populate({"uncertainty/progress.json":{...snapshot,status:"INTERRUPTED"}});
    await panel.getByText("Collecte interrompue",{exact:true}).waitFor({timeout:8000});
    await selectFolder.click();
    await panel.getByText(/Suivi arrêté · sélectionner/).waitFor();
    await populate({"uncertainty/progress.json":partial});
    await selectFolder.click();
    await panel.getByText("Collecte incomplète",{exact:true}).waitFor();
    await panel.getByText("Arrêter le suivi",{exact:true}).click();
    await panel.getByText(/Suivi arrêté · dernier relevé/).waitFor();
    const resumed={...done,resumes:[{at:"2026-01-01T09:00:00Z",roles:1},{at:done.recorded_at,roles:150}]};
    const finalReport=JSON.parse(JSON.stringify(report));
    finalReport.addon={live_requested:true,revision:report.sha,active:historical.active,campaigns:["uncertainty"],incomplete:[]};
    finalReport.campaigns={};finalReport.domain_results={};
    for(const [key,total] of Object.entries(groups.uncertainty)){
      const control=key==="CONTROL";
      finalReport.campaigns[key]={total,assessed:total,correct:control?1:total,chronology:0,
        abstained:control?59:total,idle:0,incomplete:0};
      finalReport.domain_results[key]={storage:control?{CORRECT_SELECTION:1,EXCESS_ABSTENTION:59}:{EXPECTED_ABSTENTION:total}};
    }
    await populate({"uncertainty/progress.json":resumed,"dashboard.json":finalReport});
    await selectFolder.click();
    await panel.getByText("Suivi terminé · tableau de bord chargé.",{exact:true}).waitFor();
    await panel.getByText("2026-01-01T10:00:00Z · 150 réponses",{exact:true}).waitFor();
    await panel.locator("#gamma-domain-summary").getByText("1 sur 60",{exact:true}).waitFor();
    assert.equal(await exportButton.isDisabled(),false);
    for(const invalid of [{...resumed,active:hash("d")},{...resumed,resumes:[{at:done.recorded_at,roles:151}]},
                          {...resumed,paired:2,abstain_analyst:148,validated_roles:152}]){
      await populate({"uncertainty/progress.json":invalid,"dashboard.json":finalReport});
      await selectFolder.click();
      await panel.getByText(/dossier inaccessible ou relevés incompatibles/).waitFor();
      assert.equal(await exportButton.isDisabled(),true);
    }
    for(const bad of [{...partial,status:"COMPLETE"},{...done,validated_roles:150},
                      {...done,reused_roles:152},{...done,production_authorized:true}]){
      await upload(done);
      await panel.getByText(/Collecte terminée · relecture effectuée/).waitFor();
      await panel.getByText(/Réutilisées à la reprise · 150/).waitFor();
      await upload(bad);
      await panel.getByText(/Rapport incompatible/).waitFor();
      assert.equal(await meter.count(),0);
    }
    await upload(report);
    await panel.getByText(/1 écart/).waitFor();
    await mode.selectOption({index:3});
    await panel.getByText("Écart à examiner").waitFor();
    const keys = report.rows.filter(r=>r.expected_checks?.length&&!r.sre_only).map(r=>r.input_sha256);
    const empty = () => Object.fromEntries(keys.map(k=>[k,{status:"NOT_RUN"}]));
    report.campaigns = {
      extended:{total:203,idle:203,assessed:0,correct:0,chronology:0,abstained:0,incomplete:0},
      differential:{total:60,idle:55,assessed:4,correct:3,chronology:2,abstained:1,incomplete:0}
    };
    report.domain_results = {
      extended:{storage:{NOT_RUN:203}},
      differential:{network:{JOINT_MATCH:2,CHRONOLOGY_MISMATCH:1,GUIDE_AND_CHRONOLOGY_MISMATCH:1,
                              ABSTAIN_CRITIC:1,NOT_RUN:55}}
    };
    report.evaluations = {IA:empty(), RAG:empty()};
    await upload(report);
    await panel.getByText("Rapport absent").waitFor();
    await panel.getByText("0/203",{exact:true}).waitFor();
    await panel.getByText("3/4",{exact:true}).waitFor();
    await panel.locator("#gamma-domain-summary").getByText("2 sur 5",{exact:true}).waitFor();
    await panel.getByText("Diagnostics concurrents · détail par domaine",{exact:true}).click();
    await panel.getByText("2/5",{exact:true}).waitFor();
    await panel.getByText(/Chronologie incorrecte × 1/).waitFor();
    const ordered=JSON.parse(JSON.stringify(report));
    for(const key of ["CONTROL","MISSING","CONFLICT","BOTH"]){
      const total=key==="CONTROL"?60:30;
      ordered.campaigns[key]={total,idle:total,assessed:0,correct:0,chronology:0,abstained:0,incomplete:0};
      ordered.domain_results[key]={storage:{NOT_RUN:total}};
    }
    ordered.guide_order={role:"ANALYST",total:75,both_correct:0,both_incorrect:0,split:0,
      unpaired:0,unassessed:75,differences:[]};
    await upload(ordered);
    await panel.getByText("Ordre des guides · 0/75 comparaisons complètes",{exact:true}).click();
    await panel.getByText(/Aucune paire complète/).waitFor();
    Object.assign(ordered.campaigns.MISSING,{idle:28,assessed:2,correct:1,abstained:1});
    ordered.domain_results.MISSING.storage={NOT_RUN:28,EXPECTED_ABSTENTION:1,UNSUPPORTED_SELECTION:1};
    Object.assign(ordered.guide_order,{split:1,unassessed:74,differences:[{
      condition:"MISSING",active:null,pair:["SAN_LATENCY","SAN_CAPACITY"],
      contexts:{["a".repeat(64)]:"EXPECTED_ABSTENTION",["b".repeat(64)]:"UNSUPPORTED_SELECTION"}}]});
    await upload(ordered);
    await panel.getByText("Ordre des guides · 1/75 comparaisons complètes",{exact:true}).click();
    await panel.getByText(/Une seule conforme · 1/).waitFor();
    ordered.guide_order.both_correct=1;
    await upload(ordered);
    await panel.getByText(/Rapport incompatible/).waitFor();
    const hist=panel.locator("#gamma-response-history");
    report.evaluations.RAG[keys[0]]={status:"ALIGNED"};
    await upload(report);
    await hist.locator(":scope > summary").click();
    await hist.getByText("Conserver comme référence",{exact:true}).click();
    await hist.getByText("Référence déjà conservée").waitFor();
    await upload(report);
    await hist.locator(":scope > summary").click();
    await hist.getByText(/1 \/ 20 références/).waitFor();
    assert.equal(await hist.locator("table").count(),0);
    await upload({...report,response_trials:[]});
    await panel.getByText(/Rapport incompatible/).waitFor();
    report.evaluations.RAG[keys[0]]={status:"UNSUPPORTED_CAUSE"};
    report.rag_comparison={scope:"RAG_SRE_REPLAY",total:24,submitted:1,aligned_per_submission:0,
      answers_sha256:"d".repeat(64),inference_performed:false,provider_identity_attested:false,
      production_authorized:false,outcomes:{NOT_RUN:23,UNSUPPORTED_CAUSE:1}};
    await upload(report);
    await panel.getByText(/Cause non étayée × 1/).waitFor();
    await panel.getByText(/Réponses fournies 1\/24/).waitFor();
    await hist.locator(":scope > summary").click();
    const ragLine=hist.locator("tr").filter({hasText:"RAG"});
    assert.deepEqual(await ragLine.locator("td").allTextContents(),["RAG","1/1","0/1","0","1","0"]);
    await hist.getByText("Oublier les références").click();
    await hist.getByText(/0 \/ 20 références/).waitFor();
    report.rag_comparison.submitted=24;
    await upload(report);
    await panel.getByText(/Rapport incompatible/).waitFor();
    delete report.rag_comparison;
    const {domains,ids}=JSON.parse(require("node:child_process").execFileSync("python3",["-c",
      "import json, gamma_dashboard as g, enterprise_catalog_v2 as v, enterprise_datacenter_scenarios as d; print(json.dumps(dict(domains=g.scenario_domains(),ids=sorted(set(v.BY_ID)|set(d.BY_ID)))))"],
      {cwd:__dirname,encoding:"utf8"}));
    report.scenario_domains=domains;
    const cmdbRows={};
    for(let i=0;i<86;i++){
      const n=Math.floor(i/2)+1;
      cmdbRows[i.toString(16).padStart(64,"0")]={run_id:"RUN-"+String(n).padStart(16,"0"),scenario_id:ids[n-1],
        condition:i%2?"MASKED":"FULL",binding_sha256:String(n).padStart(64,"0"),
        outcomes:{ANALYST:"NOT_RUN",CRITIC:"NOT_RUN"}};
    }
    const emptyRate={coverage:0,correct_per_submission:null,submitted:0,correct:0};
    const cmdbScore={scope:"CMDB_OFFLINE_SRE_REPLAY",total:86,paired:0,joint_matches:0,joint_per_pair:null,
      roles:{ANALYST:{NOT_RUN:86},CRITIC:{NOT_RUN:86}},rates:{ANALYST:emptyRate,CRITIC:emptyRate},
      results:cmdbRows,inference_performed:false,provider_identity_attested:false,root_cause:"UNKNOWN",
      operational_decision:"DENY",production_authorized:false};
    const collection={...fences,archive_revision:report.sha,provider_identity_attested:false,
      runtime_qualification_attested:false,mode:"PREPARED",live_requested:false,responses:0};
    report.cmdb_replay={collection,score:cmdbScore};
    const summaryCMDB=panel.locator("#gamma-cmdb-scores");
    await upload(report);
    await summaryCMDB.getByText("Conformité des paires non mesurée").waitFor();
    Object.assign(collection,{mode:"REPLAY",responses:2});
    const first=cmdbRows["0".repeat(64)];
    first.outcomes={ANALYST:"ALIGNED",CRITIC:"UNSUPPORTED_CAUSE"};
    Object.assign(cmdbScore,{paired:1,joint_per_pair:0});
    for(const role of ["ANALYST","CRITIC"]){
      const correct=role==="ANALYST"?1:0;
      cmdbScore.roles[role]={NOT_RUN:85,[first.outcomes[role]]:1};
      cmdbScore.rates[role]={coverage:1/86,submitted:1,correct,correct_per_submission:correct};
    }
    // Generate the OCI fixture with the same Python scorer as the release kit.
    const queuedReport=structuredClone(report),replayOCI=queuedReport.cmdb_replay;
    const secondFull=replayOCI.score.results["2".padStart(64,"0")];
    secondFull.outcomes.CRITIC="UNSUPPORTED_CAUSE";
    replayOCI.collection.responses=3;
    replayOCI.score.roles.CRITIC={NOT_RUN:84,UNSUPPORTED_CAUSE:2};
    replayOCI.score.rates.CRITIC={coverage:2/86,submitted:2,correct:0,correct_per_submission:0};
    replayOCI.campaign=JSON.parse(require("node:child_process").execFileSync("python3",["-c",`
import json,sys,copy
from gamma_rag_score import cmdb_campaign
from gamma_scenario_guides import GUIDES
replay,domains=json.load(sys.stdin)
current=replay["score"]
prior=copy.deepcopy(current)
prior["results"]["0"*64]["outcomes"]["CRITIC"]="ALIGNED"
result=cmdb_campaign(current,prior,{v["run_id"] for v in current["results"].values()},domains)
for row in result["runs"]:
    row["sre_check"]=GUIDES[row["scenario_id"]]
result.update(collection=replay["collection"],selection="ALL",answers_digest="sha256:"+"a"*64,baseline_digest="sha256:"+"b"*64)
print(json.dumps(result))
`],{cwd:__dirname,encoding:"utf8",input:JSON.stringify([replayOCI,domains])}));
    const modelChange=replayOCI.campaign.runs[0].changes.find(x=>x.change==="REGRESSED");
    Object.assign(modelChange,{before_model:"model:1",after_model:"model:2"});
    replayOCI.score.results["0".repeat(64)].models={CRITIC:{model:"model:2"}};
    await upload(queuedReport);
    const queue=panel.locator("#gamma-oci-queue");
    await queue.locator(":scope > summary").click();
    assert.deepEqual(await queue.locator("#gamma-model-pairs td").allTextContents(),
      ["model:1","model:2","Avec signaux","CRITIC","1/1","0/1","0","1"]);
    assert.equal(await queue.locator("article").count(),43);
    await enterpriseToggle.click();
    await enterprise.getByRole("button",{name:"Voir le catalogue OCI"}).click();
    await enterprise.getByText("Écart de version",{exact:true}).waitFor();
    const integrated=await exportEnterprise();
    assert.equal(integrated.schema,"gamma.enterprise.v1");
    assert.equal(integrated.oci_comparison,"MISMATCH");
    assert.equal(integrated.report.queue.regressed,1);
    assert.equal(integrated.report.queue.pending,43);
    assert.equal(integrated.report.cmdb.assessed,2);
    assert.equal(integrated.report.channels.FULL.evaluated,3);
    assert.equal(integrated.report.channels.MASKED.evaluated,0);
    assert.equal(integrated.production_authorized,false);
    await inventory.locator("summary").click();
    await enterprise.getByText("Non comparées",{exact:true}).waitFor();
    await queue.getByRole("button",{name:/Cause non étayée.*\(2\)/}).click();
    assert.equal(await queue.locator("article").count(),2);
    await queue.getByRole("button",{name:"Régressions (1)",exact:true}).click();
    await queue.locator("article summary").click();
    assert.ok((await queue.innerText()).includes(replayOCI.campaign.runs[0].sre_check));
    await queue.getByText(/CRITIC · Contrôle pertinent → Cause non étayée · Régression/).waitFor();
    await queue.getByRole("checkbox").check();
    await queue.getByRole("button",{name:/Avis manquants/}).click();
    assert.equal(await queue.getByRole("checkbox",{checked:true}).count(),1);
    const [selectionDownload]=await Promise.all([page.waitForEvent("download"),
      queue.getByRole("button",{name:/Exporter la sélection OCI/}).click()]);
    const scopeFile=JSON.parse(fs.readFileSync(await selectionDownload.path(),"utf8"));
    assert.equal(scopeFile.schema,"gamma.saved-campaign.v1");
    assert.equal(scopeFile.source_answers_digest,replayOCI.campaign.answers_digest);
    assert.deepEqual(scopeFile.runs,[{run_id:first.run_id,scenario_id:first.scenario_id,binding_sha256:first.binding_sha256}]);
    assert.equal(scopeFile.production_authorized,false);
    for(const tamper of [c=>c.runs[0].changes.find(x=>x.change==="REGRESSED").after_model="different",
        c=>c.replay_queue.reverse(),c=>c.runs[0].priority="CONFORMANT",
        c=>c.runs[0].changes[0].after="INVALID",c=>c.runs[0].binding_sha256="f".repeat(64)]){
      const damaged=structuredClone(queuedReport);
      tamper(damaged.cmdb_replay.campaign);
      await upload(damaged);
      await panel.getByText(/Rapport incompatible/).waitFor();
      assert.equal(await queue.count(),0);
      assert.equal((await exportEnterprise()).report,null);
    }
    await enterpriseToggle.click();
    await upload(report);
    await summaryCMDB.getByText("Deux avis conformes sur 0/1").waitFor();
    await summaryCMDB.getByText(/Cause non étayée × 1/).waitFor();
    const family=panel.locator("#gamma-family-quality");
    await family.locator(":scope > summary").click();
    const line=family.locator('tr[data-channel="FULL"][data-domain="'+domains[ids[0]]+'"]');
    assert.match(await line.innerText(),/1 \/ 2 .*50/);
    await family.getByRole("checkbox").check();
    assert.equal(await family.locator('tr[data-channel="MASKED"]').count(),0);
    const familyFile=page.waitForEvent("download");
    await family.getByRole("button",{name:"Exporter les familles JSON"}).click();
    const familyReport=JSON.parse(fs.readFileSync(await (await familyFile).path(),"utf8"));
    assert.equal(familyReport.revision,report.sha);
    const channelRows=key=>familyReport.results.filter(r=>r.channel===key);
    assert.equal(channelRows("FULL").reduce((n,r)=>n+r.total,0),86);
    assert.equal(channelRows("MASKED").reduce((n,r)=>n+r.total,0),86);
    assert.equal(channelRows("FULL").find(r=>r.errors).unsupported_causes,1);
    assert.equal(channelRows("reference").reduce((n,r)=>n+r.total,0),301);
    assert.equal(channelRows("differential")[0].wrong_checks,1);
    assert.equal(channelRows("differential")[0].evaluated,5);
    assert.equal(channelRows("extended")[0].correctness,null);
    const runReview=page.locator("#gx-run-review");
    const diffRows=page.locator("#gx-reference-delta"),refNote=page.locator("#gx-reference-note");
    const compareWith=data=>page.locator("#gx-reference-file").setInputFiles({
      name:"bilan.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))});
    const exportReview=async()=>{
      if(!await runReview.evaluate(el=>el.open))await runReview.locator("summary").click();
      await page.locator("#gx-run-export").waitFor();
      const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#gx-run-export").click()]);
      return JSON.parse(fs.readFileSync(await file.path(),"utf8"));
    };
    // Exercise the same projection callbacks as the verified Core and Twin views.
    const projectCase=async row=>page.evaluate(r=>{
      selectedDynamicRun=r.run_id;overviewIncident="INC-CMDB";
      $("overview-content").hidden=false;
      $("overview-identity").textContent=selectedDynamicRun+" · "+overviewIncident;
      const phases=["baseline","incident","log","event"].map((phase,i)=>({phase,evidence_id:"EVD-"+i,
        payload_hash:String(i).repeat(64),value:i<2?i:null,occurred_at:"2026-01-01"}));
      const context={root:"NODE-A",evidence:phases,affected:[{node_id:"NODE-A",depth:0}]};
      renderOverviewContextSummary(context,{},{},$("overview-context-summary"));
      $("overview-modeled-values").replaceChildren();
      renderRecordedWindow({...r,phases,root:"NODE-A",incident_id:overviewIncident},context);
    },row);
    await projectCase(first);
    await runReview.locator("summary").click();
    const linked=await exportReview();
    assert.equal(linked.binding_sha256,first.binding_sha256);
    assert.equal(linked.qualification.mode,"REPLAY");
    assert.equal(linked.checks.find(c=>c.name==="Critic · complet").status,"MISMATCH");
    assert.equal(linked.checks.find(c=>c.name==="Analyste · complet").status,"MATCH");
    assert.equal(linked.checks.find(c=>c.name==="Analyste · masqué").status,"NOT_EVALUATED");
    assert.equal(linked.diagnosis.status,"MISMATCH");
    assert.equal(linked.diagnosis.ai.assessed,2);
    assert.equal(linked.diagnosis.ai.correct,1);
    assert.equal(linked.diagnosis.axes.find(a=>a.key==="masked").status,"NOT_EVALUATED");
    await summaryCMDB.getByText(/1 avec écart · 0 incomplets · 42 non évalués/).waitFor();
    const previousReview=structuredClone(linked);
    previousReview.evidence.reverse();
    previousReview.checks.find(c=>c.name==="Critic · complet").status="MATCH";
    previousReview.checks.find(c=>c.name==="Analyste · complet").status="MISMATCH";
    await compareWith(previousReview);
    await diffRows.getByText("Régression",{exact:true}).waitFor();
    assert.equal(await diffRows.getByText("Correction",{exact:true}).count(),1);
    assert.deepEqual(await exportReview(),linked);
    // Saving while an imported baseline is displayed must preserve the active Run only.
    const shelf=page.locator("#gx-saved-runs"),shelfNote=page.locator("#gx-saved-note");
    for(let i=0;i<2;i++){
      await page.locator("#gx-save-run").click();
      await shelfNote.filter({hasText:"1 / 20 bilans"}).waitFor();
      assert.equal(await shelf.locator("li").count(),1);
    }
    const recent=page.locator("#gx-recent"),compareLocal=page.locator("#gx-compare-local");
    const savedOptions=scenarioChoice.locator('optgroup[label="Bilans locaux"] option');
    const savedPreview=page.locator("#gx-saved-preview");
    const reads=[];
    const recordedRead=req=>{if(req.url().includes("/api/v1/"))reads.push([req.method(),req.url()]);};
    page.on("request",recordedRead);
    const campaignPanel=page.locator("#gx-campaign"),campaignOutput=page.locator("#gx-campaign-output");
    await campaignPanel.locator(":scope > summary").click();
    await page.locator("#gx-campaign-start").click();
    await campaignOutput.getByText(/Rapport CMDB chargé · 1\/1 Runs évalués/).waitFor();
    await campaignOutput.getByText(/Cause non étayée · 1 Run/).waitFor();
    const [downloadBatch]=await Promise.all([page.waitForEvent("download"),
      campaignOutput.getByText("Exporter la campagne JSON").click()]);
    const replayBatch=JSON.parse(fs.readFileSync(await downloadBatch.path(),"utf8"));
    assert.equal(replayBatch.families[0].paired,2);
    assert.equal(replayBatch.families[0].full_correct,1);
    assert.equal(replayBatch.families[0].masked,0);
    assert.equal(replayBatch.runs[0].run_id,first.run_id);
    await enterpriseToggle.click();
    const storedView=await exportEnterprise();
    assert.equal(storedView.stored.runs,1);
    assert.equal(storedView.stored.paired,2);
    assert.equal(storedView.current.run_id,first.run_id);
    await enterpriseToggle.click();
    assert.equal(replayBatch.inference_performed,false);
    assert.equal(replayBatch.production_authorized,false);
    await campaignPanel.locator(":scope > summary").click();
    await page.locator('#gx-path [data-step="history"]').click();
    await savedPreview.getByText(/IA · 1\/2 conformes/).waitFor();
    assert.equal(await savedOptions.count(),1);
    assert.equal(await scenarioGo.innerText(),"Relire et comparer dans Core");
    await compareLocal.click();
    await page.locator("#gx-scenario-message").filter({hasText:"Bilan comparé en lecture seule."}).waitFor();
    assert.deepEqual(reads,[]);
    assert.deepEqual(await exportReview(),linked);
    await recent.click();
    assert.equal(await savedOptions.count(),0);
    assert.ok(await savedPreview.isHidden());
    assert.ok(await scenarioGo.isDisabled());
    page.off("request",recordedRead);
    await page.locator("#gx-hide-runs").click();
    assert.equal(await shelf.locator("li").count(),0);
    await page.locator("#gx-list-runs").click();
    await shelf.getByText("Comparer",{exact:true}).click();
    await refNote.filter({hasText:"Preuves et liaison identiques"}).waitFor();
    assert.equal(await diffRows.getByText("Régression",{exact:true}).count(),0);
    assert.deepEqual(await exportReview(),linked);
    await compareWith({...linked,run_id:"RUN-FFFFFFFFFFFFFFFF"});
    await refNote.filter({hasText:/descriptive uniquement/}).waitFor();
    for(const change of [{scenario_id:"OTHER"},{binding_sha256:"f".repeat(64)},{action_authorized:true},
      {checks:[linked.checks[0],linked.checks[0]]},{evidence:[]}]){
      await compareWith({...linked,...change});
      await refNote.filter({hasText:/Bilan refusé/}).waitFor();
      assert.equal(await diffRows.locator("tr").count(),0);
    }
    await compareWith({...previousReview,run_id:"RUN-FFFFFFFFFFFFFFFF",evidence:[{evidence_id:"EVD-X",payload_hash:"a".repeat(64)}]});
    await refNote.filter({hasText:/descriptive uniquement/}).waitFor();
    assert.equal(await diffRows.getByText("Régression",{exact:true}).count(),0);
    for(const wrong of [{binding_sha256:"f".repeat(64)},{scenario_id:"OTHER"},{run_id:"RUN-FFFFFFFFFFFFFFFF"}]){
      await projectCase({...first,...wrong});
      if(wrong.run_id)assert.equal(await runReview.evaluate(el=>el.open),false);
      const unrelated=await exportReview();
      await page.locator("#gx-list-runs").click();
      await shelf.locator("li").waitFor();
      assert.equal(await shelf.getByText("Comparer",{exact:true}).isDisabled(),!wrong.run_id);
      assert.equal(unrelated.qualification,null);
      assert.equal(unrelated.diagnosis.ai.status,"NOT_EVALUATED");
    }
    page.on("request",recordedRead);
    await recent.click();
    await savedPreview.waitFor();
    assert.deepEqual(reads,[]);
    await scenarioGo.click();
    await page.locator("#gx-scenario-message").filter({hasText:/Dossier non confirmé/}).waitFor();
    page.off("request",recordedRead);
    assert.deepEqual(reads,[["GET","http://127.0.0.1:7777/api/v1/incident-context/dynamic?run_id="+first.run_id]]);
    assert.equal(await diffRows.locator("tr").count(),0);
    await recent.click();
    await projectCase(first);
    await exportReview();
    await page.locator("#gx-list-runs").click();
    await shelf.getByText("Comparer",{exact:true}).click();
    await shelf.getByText("Supprimer",{exact:true}).click();
    await shelfNote.filter({hasText:"0 / 20 bilans"}).waitFor();
    assert.equal(await campaignOutput.textContent(),"");
    await enterpriseToggle.click();
    assert.equal((await exportEnterprise()).stored,null);
    await enterpriseToggle.click();
    assert.equal(await diffRows.locator("tr").count(),0);
    await recent.click();
    await page.locator("#gx-scenario-message").filter({hasText:"Aucun bilan local lisible"}).waitFor();
    assert.equal(await savedOptions.count(),0);
    await recent.click();
    const wrongDomain=structuredClone(report);
    wrongDomain.scenario_domains[ids[0]]="UNKNOWN";
    await upload(wrongDomain);
    await panel.getByText(/Rapport incompatible/).waitFor();
    assert.equal(await family.count(),0);
    const legacyReport=structuredClone(report);
    delete legacyReport.scenario_domains;
    await upload(legacyReport);
    await summaryCMDB.getByText("Deux avis conformes sur 0/1").waitFor();
    assert.equal(await family.locator('tr[data-channel="FULL"][data-domain="unclassified"]').count(),1);
    cmdbScore.joint_matches=1;
    await upload(report);
    await panel.getByText(/Rapport incompatible/).waitFor();
    assert.equal((await exportReview()).qualification,null);
    await page.evaluate(()=>{
      $("overview-modeled-values").replaceChildren();
      $("overview-content").hidden=true;selectedDynamicRun=null;overviewIncident=null;
    });
    await runReview.waitFor({state:"hidden"});
    delete report.cmdb_replay;
    report.evaluations.RAG=empty();
    report.evaluations.E25 = empty();
    report.evaluations.E25[keys[0]] = {status:"COMPLETE", chronology_match:false,
      ANALYST:{guide_match:true}, CRITIC:{guide_match:true}};
    report.evaluations.IA[keys[1]] = {status:"MODEL_ABSTAINED"};
    await upload(report);
    await panel.getByText("Rapport absent").waitFor({state:"detached"});
    await mode.selectOption({label:"IA/RAG · Écarts"});
    await panel.getByText("Écarts · COMPLETE").waitFor();
    assert.equal(await panel.locator("select").last().locator("option").count(), 1);
    await mode.selectOption({label:"IA/RAG · Abstentions"});
    await panel.getByText("Abstentions · MODEL_ABSTAINED").waitFor();
    report.domain_results.differential.network.JOINT_MATCH++;
    await upload(report);
    await panel.getByText(/Rapport incompatible/).waitFor();
    report.domain_results.differential.network.JOINT_MATCH--;
    delete report.evaluations.RAG[keys[0]];
    await upload(report);
    await panel.getByText(/Rapport incompatible/).waitFor();
    const inconsistent=JSON.parse(fs.readFileSync(file,"utf8"));
    inconsistent.sre_evidence.groups.withhold.matched++;
    await upload(inconsistent);
    await panel.getByText(/Rapport incompatible/).waitFor();
    assert.equal(await exportButton.isDisabled(),true);
    const mixed=JSON.parse(fs.readFileSync(file,"utf8"));
    mixed.incident_chains.cases.POD_CRASH_LOOP.phases.log=mixed.incident_chains.cases.K8S_CAPACITY.phases.log;
    await upload(mixed);
    await panel.getByText(/Rapport incompatible/).waitFor();
    const invalidCascade=JSON.parse(fs.readFileSync(file,"utf8"));
    invalidCascade.cascades.cases.nas_node.timeline[1].upstream[0].gap=0;
    await upload(invalidCascade);
    await panel.getByText(/Rapport incompatible/).waitFor();
    for(const mutate of [
      cases=>{cases.power_chain.timeline[2].structure="COMPETING_PATHS";},
      cases=>{cases.network.timeline[1].upstream[0].source_sha256="0".repeat(64);},
      cases=>{cases.shared_app=cases.independent;}
    ]){
      const bad=JSON.parse(fs.readFileSync(file,"utf8"));
      mutate(bad.cascades.cases);
      await upload(bad);
      await panel.getByText(/Rapport incompatible/).waitFor();
      assert.equal(await exportButton.isDisabled(),true);
    }
    await upload({});
    await panel.getByText(/Rapport incompatible/).waitFor();
    assert.equal(await panel.locator("select").count(), 0);
    await panel.getByText("Effacer").click();
    assert.equal(await panel.getByRole("status").innerText(), "");
    assert.equal(await exportButton.isDisabled(),true);
    // Exercise the real renderer with a persisted observation and a local recovery file.
    const archive=await page.evaluate(()=>{
      const run="RUN-1111111111111111";
      document.getElementById("overview-identity").textContent=run+" · incident";
      selectedDynamicRun=run;overviewIncident="incident";$("overview-content").hidden=false;
      const root=$("overview-context-summary");
      const capabilities=["IMAGES","TEXTS","VIDEOS"].map(id=>({node_id:"NODE-CI-NOVASHOP-"+id,relation_type:"supports"}));
      const binding={scenario_id:"NOVASHOP_S3_DOWN",unit:"boolean",threshold:1,comparison:"lt",
        evidence_id:"EVD-"+"1".repeat(16),payload_hash:"a".repeat(64)};
      const phases=[1,0,1].map((value,i)=>({value,observed_at:1700000000+i*30,oldest_sample_at:1699999999+i*30}));
      renderOverviewContextSummary({root:"NODE-CI-NOVASHOP-S3",evidence:[binding],affected:[{node_id:"NODE-CI-NOVASHOP-S3",depth:0},...capabilities.map(({node_id})=>({node_id,depth:1}))],
        novashop_observation:{...binding,...phases[1],classification:"PROMETHEUS_LAB_OBSERVATION",
          production_authorized:false,action_authorized:false,causality_established:false,
          operational_decision:"DENY",triggered:true,potential_capabilities:capabilities}},{},{},root);
      return {schema:"novashop.recovery.v1",active:"sha256:"+"c".repeat(64),source_sha:"b".repeat(40),worker_executions:0,
        production_authorized:false,operational_decision:"DENY",
        runs:["S3_DOWN","REDIS_DOWN","POSTGRES_DOWN","GATEWAY_DOWN","API_LOSS","S3_LATENCY","HIGH_LOAD"]
        .map((id,i)=>({...binding,scenario_id:"NOVASHOP_"+id,run_id:i?"RUN-"+String(i+1).repeat(16):run,
          evidence_id:"EVD-"+String(i+1).repeat(16),archive_sha256:String(i+1).repeat(64),
          ...(i<4?{phases}:{
            unit:["replicas","seconds","requests/s"][i-4],threshold:[2,0.5,40][i-4],comparison:i===4?"lt":"gt",
            phases:phases.map((p,j)=>({...p,value:[[2,1,2],[0.2,0.7,0.2],[15,45,20]][i-4][j]}))
          }),order_after_http:200}))};
    });
    const importRecovery=data=>page.locator("#gx-novashop-recovery-file").setInputFiles({
      name:"novashop-recovery.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))});
    const replay=page.locator("#gx-novashop-replay");
    const requests=[];
    page.on("request",request=>requests.push(request.url()));
    await importRecovery(archive);
    await replay.getByText(/preuve EVD-1{16} .*Images/).waitFor();
    assert.equal(await replay.locator('[aria-pressed="true"]').getAttribute("data-recovery-phase"),"1");
    for(const [index,text] of [[0,"Mesure initiale"],[2,"après rétablissement"],[1,"Impact non confirmé"]]){
      await replay.locator('[data-recovery-phase="'+index+'"]').click();
      assert.ok((await replay.innerText()).includes(text));
      assert.equal(await replay.locator('[aria-pressed="true"]').count(),1);
    }
    assert.deepEqual(requests,[]);
    assert.match(await replay.innerText(),/Smoke pendant l’incident · non enregistré/);
    await replay.getByText("Comparer ce rejeu avec un bilan").click();
    assert.ok(await runReview.evaluate(el=>el.open));
    assert.equal((await exportReview()).checks.filter(c=>c.name.startsWith("Smoke")&&c.status==="NOT_EVALUATED").length,2);
    archive.runs[0].incident_smoke={catalog:200,order_replay:200};
    archive.runs[2].incident_smoke={catalog:503,order_replay:503};
    archive.runs[3].incident_smoke={catalog:"TIMEOUT",order_replay:502};
    await importRecovery(archive);
    await replay.getByText(/Catalogue HTTP 200 · Relecture de commande HTTP 200/).waitFor();
    const recovered=await exportReview();
    assert.equal(recovered.checks.filter(c=>c.name.startsWith("Smoke")&&c.status==="MATCH").length,2);
    assert.equal(recovered.recovery.archive_sha256,archive.runs[0].archive_sha256);
    assert.equal(recovered.root_cause,"UNKNOWN");
    const axes=Object.fromEntries(recovered.diagnosis.axes.map(a=>[a.key,a.status]));
    assert.deepEqual(axes,{scenario:"MATCH",symptoms:"MATCH",twin:"MATCH",smoke:"MATCH",
      sre:"NOT_EVALUATED",masked:"NOT_EVALUATED",recovery:"MATCH"});
    assert.equal(recovered.diagnosis.status,"INCOMPLETE");
    assert.equal(recovered.diagnosis.ai.assessed,0);
    await enterpriseToggle.click();
    await enterprise.getByText("Dépendances Twin",{exact:true}).waitFor();
    const measuredRun=(await exportEnterprise()).current;
    assert.equal(measuredRun.axes.twin,"MATCH");
    assert.equal(measuredRun.axes.smoke,"MATCH");
    assert.equal(measuredRun.probes.length,2);
    assert.equal(measuredRun.recovery_archive,recovered.recovery.archive_sha256);
    await enterpriseToggle.click();
    const pathPanel=page.locator("#gx-path");
    await pathPanel.locator('[data-step="diagnosis"]').click();
    assert.equal(await page.evaluate(()=>document.activeElement.id),"gx-diagnosis");
    assert.match(await page.locator("#gx-diagnosis").innerText(),/justesse non mesurée/);
    await pathPanel.getByText("2 / 2 conformes",{exact:true}).waitFor();
    await pathPanel.locator('[data-step="smoke"]').click();
    assert.equal(await page.evaluate(()=>document.activeElement.id),"gx-novashop-replay");
    await compareWith(recovered);
    await diffRows.getByText("Smoke · Catalogue",{exact:true}).waitFor();
    assert.equal(await diffRows.getByText("Reprise",{exact:true}).count(),1);
    await page.locator("#gx-reference-clear").click();
    assert.equal(await diffRows.locator("tr").count(),0);
    assert.equal(recovered.production_authorized,false);
    assert.match(await replay.innerText(),/Contrôle SRE proposé/);
    await replay.locator('[data-recovery-phase="2"]').click();
    assert.doesNotMatch(await replay.innerText(),/Smoke pendant l’incident/);
    const citations=await page.evaluate(row=>{
      const root=document.createElement("section"),previous=selectedDynamicRun;
      const content=document.getElementById("overview-content"),hidden=content.hidden;
      try{
        selectedDynamicRun=row.run_id;content.hidden=false;
        const render=(run,evidence)=>{
          renderOverviewAIcards({run_ids:[run],assessment:{state:"UNKNOWN",invocations:[],
            analyst:{verdict:"ABSTAIN",evidence_ids:[evidence],reference_ids:[]},
            reference_reviews:{ANALYST:{}}}},root);
          return [...root.querySelectorAll("button")].find(b=>b.textContent.includes("Revoir la preuve"));
        };
        const wrongRun=render("RUN-9999999999999999",row.evidence_id);
        const wrongProof=render(row.run_id,"EVD-9999999999999999");
        const match=render(row.run_id,row.evidence_id);
        match?.click();
        return [!!wrongRun,!!wrongProof,!!match];
      }finally{selectedDynamicRun=previous;content.hidden=hidden;}
    },archive.runs[0]);
    assert.deepEqual(citations,[false,false,true]);
    assert.match(await replay.innerText(),/Smoke pendant l’incident/);
    for(const corrupt of [d=>d.runs[2].incident_smoke.catalog=200,d=>d.runs[3].incident_smoke.order_replay="OK",
      d=>d.runs[0].payload_hash="wrong",d=>d.runs[0].order_after_http=503,
      d=>d.runs[0].phases[2].observed_at=1,d=>d.production_authorized=true,d=>d.runs[0].run_id=d.runs[1].run_id]){
      const copy=structuredClone(archive);corrupt(copy);
      await importRecovery(copy);
      await page.getByText(/Rapport incompatible avec ce dossier/).waitFor();
      assert.equal(await replay.count(),0);
    }
    assert.equal((await exportReview()).recovery,null);
    await runReview.locator("summary").click();
    const library=page.locator("#gx-played");
    await library.locator(":scope > summary").click();
    const loadFiles=(...reports)=>library.locator("input").setInputFiles(reports.map((data,i)=>({
      name:"archive-"+i+".json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))})));
    const second=structuredClone(archive);
    second.source_sha="d".repeat(40);
    for(const [i,row] of second.runs.entries()){
      const key=(i+8).toString(16);
      row.run_id="RUN-"+key.toUpperCase().repeat(16);
      row.evidence_id="EVD-"+key.toUpperCase().repeat(16);
      row.archive_sha256=key.repeat(64);
    }
    second.runs.reverse();
    await loadFiles(archive,second);
    await library.getByText(/14 exécutions déclarées/).waitFor();
    const novaChoices=scenarioChoice.locator('optgroup[label="Archives NovaShop"] option');
    assert.equal(await novaChoices.count(),14);
    await scenarioChoice.selectOption(second.runs[1].run_id);
    assert.equal(await scenarioGo.innerText(),"Relire dans Core");
    assert.deepEqual(requests,[]);
    assert.equal(await library.locator("option").count(),7);
    await library.locator("select").selectOption("NOVASHOP_GATEWAY_DOWN");
    assert.match(await library.locator("article").first().innerText(),/Catalogue délai dépassé · Relecture de commande HTTP 502/);
    await library.locator("select").selectOption("NOVASHOP_POSTGRES_DOWN");
    assert.match(await library.locator("article").first().innerText(),/Catalogue HTTP 503 · Relecture de commande HTTP 503/);
    await library.locator("select").selectOption("NOVASHOP_S3_LATENCY");
    const cards=library.locator("article");
    assert.equal(await cards.count(),2);
    assert.match(await cards.nth(0).innerText(),/RUN-6{16}/);
    assert.match(await cards.nth(1).innerText(),/RUN-D{16}/);
    await library.getByText("Effacer les rapports").click();
    assert.equal(await cards.count(),0);
    assert.equal(await novaChoices.count(),0);
    assert.ok(await scenarioGo.isDisabled());
    await loadFiles(archive,archive);
    await library.getByText(/Rapport incompatible ou exécutions communes/).waitFor();
    assert.equal(await cards.count(),0);
    const invalid=structuredClone(archive);
    invalid.runs[6].threshold=400;
    await loadFiles(invalid);
    await library.getByText(/Rapport incompatible ou exécutions communes/).waitFor();
    assert.equal(await cards.count(),0);
    await loadFiles(archive);
    await library.getByText(/7 exécutions déclarées/).waitFor();
    assert.deepEqual(requests,[]);
    await scenarioChoice.selectOption(archive.runs[0].run_id);
    await scenarioGo.click();
    await page.locator("#gx-scenario-message").filter({hasText:/Dossier non confirmé/}).waitFor();
    await library.getByText(/dossier non vérifié/).waitFor();
    assert.deepEqual(requests,["http://127.0.0.1:7777/api/v1/incident-context/dynamic?run_id="+archive.runs[0].run_id]);
    // Use real browser directory handles inside isolated origin storage. No host files.
    await page.evaluate(async ([first,second,invalid])=>{
      const root=await navigator.storage.getDirectory();
      const write=async (folder,data)=>{
        const file=await folder.getFileHandle("novashop-recovery.json",{create:true});
        const writer=await file.createWritable();
        await writer.write(JSON.stringify(data));await writer.close();
      };
      for(const row of second.runs)for(const p of row.phases){p.observed_at+=120;p.oldest_sample_at+=120;}
      await write(root,first);
      await write(await root.getDirectoryHandle("duplicate",{create:true}),first);
      await write(await root.getDirectoryHandle("later",{create:true}),second);
      await write(await root.getDirectoryHandle("bad",{create:true}),invalid);
      const deep=await root.getDirectoryHandle("nested",{create:true});
      await write(await deep.getDirectoryHandle("ignored",{create:true}),first);
      window.showDirectoryPicker=async options=>{
        if(options.mode!=="read")throw Error();
        return root;
      };
    },[archive,second,invalid]);
    const indexed=library.getByText(/Campagnes disponibles 2 · Rapports incompatibles 1 · Doublons ou campagnes partagées 1/);
    await library.getByText("Indexer un dossier").click();
    await indexed.waitFor();
    assert.match(await cards.first().innerText(),/RUN-8{16}/);
    await library.locator("li").nth(1).getByText("Comparer").click();
    assert.equal(await cards.count(),2);
    assert.deepEqual(requests,["http://127.0.0.1:7777/api/v1/incident-context/dynamic?run_id="+archive.runs[0].run_id]);
    await page.reload();
    await library.locator(":scope > summary").click();
    await indexed.waitFor();
    await library.getByText("Oublier le dossier").click();
    await library.getByText(/Dossier oublié/).waitFor();
    assert.equal(await cards.count(),0);
    await page.reload();
    await library.locator(":scope > summary").click();
    assert.equal(await library.locator("li").count(),0);
    assert.equal(await page.evaluate(async()=>!!await (await navigator.storage.getDirectory()).getFileHandle("novashop-recovery.json")),true);
    // Real Chromium encoder over an in-page canvas. No user desktop access or OS permission.
    await page.addInitScript(()=>{
      window.pickerCalls=0;
      navigator.mediaDevices.setCaptureHandleConfig=cfg=>window.handle=cfg.handle;
      navigator.mediaDevices.getDisplayMedia=async opts=>{
        window.pickerCalls++;
        if(opts.audio!==false||opts.video.displaySurface!=="browser")throw Error("unexpected capture options");
        if(window.captureMode==="deny")throw new DOMException("refused","NotAllowedError");
        const canvas=document.createElement("canvas");canvas.width=320;canvas.height=180;
        const ctx=canvas.getContext("2d"),stream=canvas.captureStream(12),track=stream.getVideoTracks()[0];
        window.captureTrack=track;
        track.getSettings=()=>({displaySurface:window.captureMode==="monitor"?"monitor":"browser"});
        track.getCaptureHandle=()=>({handle:window.captureMode==="foreign"?"another-tab":window.handle});
        const draw=()=>{
          if(track.readyState!=="live")return;
          ctx.fillStyle="#135ea7";ctx.fillRect(0,0,320,180);ctx.fillStyle="white";
          ctx.fillText(String(performance.now()),30,40);requestAnimationFrame(draw);
        };
        draw();
        if(window.captureMode==="pending")await new Promise(resolve=>window.releasePicker=resolve);
        return stream;
      };
    });
    // Install into a fresh store, then drive the actual OCI-backed LAB adapter.
    addonRoot=fs.mkdtempSync(require("node:path").join(require("node:os").tmpdir(),"gamma-addon-"));
    const kit="../kit/release-lab/",layout=addonRoot+"/layout",store=addonRoot+"/store";
    const runKit=(script,...args)=>JSON.parse(require("node:child_process").execFileSync(
      "python3",[kit+script,...args],{encoding:"utf8",timeout:60000}));
    runKit("demo_addon.py","build",layout);
    const activation=runKit("demo_addon_install.py","install",layout,store,"--environment","LAB","--expected","NONE");
    assert.equal(activation.readback,"PASS");
    fs.rmSync(layout,{recursive:true});
    lab=require("node:child_process").spawn("python3",["-u","-c",
      "import http_demo; s=http_demo.server(); assert s.noc_snapshot; print(s.server_port); s.serve_forever()"],
      {stdio:["ignore","pipe","inherit"],env:{...process.env,GAMMA_OCI_NOC:"1",GAMMA_OCI_UI:"LAB_OFFLINE",
        GAMMA_OCI_STORE:store,GAMMA_OCI_ACTIVE:activation.active}});
    const {value:port}=await require("node:readline").createInterface({input:lab.stdout})[Symbol.asyncIterator]().next();
    assert.match(port,/^\d+$/);
    const origin="http://127.0.0.1:"+port;
    await page.route(origin+"/**",route=>{
      const path=new URL(route.request().url()).pathname;
      return /^\/(?:operator-guide\.js|operator\.css|copilot\/copilot\.js|demo-shots\/[a-z0-9-]+\.png)?$/.test(path)?
        route.continue():route.fallback();
    });
    await page.setViewportSize({width:1920,height:1080});
    await page.goto(origin+"/");
    await page.locator("#wall-open").waitFor();
    assert.equal(await page.locator("#gamma-assistant").count(),1);
    const studio=page.locator("#gx-studio"),start=studio.locator("#record-start"),consent=studio.locator("#recording-consent");
    const setMode=mode=>page.evaluate(m=>window.captureMode=m,mode);
    await studio.locator('[data-to="gx-cmdb-history"]').click();
    assert.ok(await page.locator("#gx-cmdb-history").evaluate(e=>e.open));
    await studio.locator('[data-to="gamma-qualification"]').click();
    assert.ok(await panel.evaluate(e=>e.open));
    await studio.locator('[data-to="gx-capture"]').click();
    assert.ok(await start.isDisabled()&&await consent.isDisabled());
    await page.evaluate(()=>{
      selectedDynamicRun="RUN-AAAAAAAAAAAAAAAA";overviewIncident="INC-A";
      document.getElementById("overview-identity").textContent=selectedDynamicRun+" · "+overviewIncident;
      document.getElementById("overview-content").hidden=false;
      renderOverviewContextSummary({evidence:[{evidence_id:"EVD-A",payload_hash:"a".repeat(64)}],
        root:"NODE-A",affected:[{node_id:"NODE-A",depth:0}]},{},{},$("overview-context-summary"));
    });
    assert.ok(await start.isDisabled());
    assert.equal(await page.evaluate(()=>window.pickerCalls),0);
    const beforeCapture=requests.length;
    for(const mode of ["deny","monitor","foreign","pending","ok"]){
      await setMode(mode);await consent.check();await start.click();
      if(mode==="pending"){
        await page.waitForFunction(()=>!!window.releasePicker);
        await studio.locator("#record-clear").click();
        await page.evaluate(()=>window.releasePicker());
        await page.waitForFunction(()=>window.captureTrack.readyState==="ended");
      }else if(mode!=="ok"){
        await page.waitForFunction(()=>!document.getElementById("recording-consent").checked);
        assert.ok(await studio.locator("#record-download").isHidden());
      }
    }
    await studio.locator("#record-stop").waitFor();
    await page.waitForTimeout(200);
    const nocClick=id=>page.locator("#"+id).click();
    const screen=async name=>{
      const img=page.locator("#link-image");
      assert.equal(await img.getAttribute("src"),"/demo-shots/"+name+".png");
      await img.evaluate(el=>el.decode());
    };
    await page.evaluate(()=>{
      window.nocClicks=0;
      document.addEventListener("click",event=>{
        if(event.target.closest("#wall button"))window.nocClicks++;
      });
    });
    await nocClick("wall-open");await nocClick("wall-s0");await nocClick("wall-grafana");
    for(const id of [2,3,4]){
      if(id!==2)await nocClick("shot-"+(id+1));
      await page.locator("#wall-image").evaluate(el=>el.decode());
      assert.equal(await page.locator("#wall-image").getAttribute("src"),"/demo-shots/gamma-s3-"+id+".png");
      const url=await page.locator("#shot-export a").getAttribute("href");
      assert.equal(url,"/noc/gamma-s3-"+id+".json");
      const board=await (await page.request.get(origin+url)).json();
      assert.equal(board.uid,"gamma-s3-"+id);
      assert.equal(board.panels.length,8);
    }
    const verifyRedis=async()=>{
      const img=page.locator("#wall-image");
      await img.evaluate(el=>el.decode());
      assert.equal(await img.getAttribute("src"),"/demo-shots/gamma-redis.png");
      assert.equal(await img.getAttribute("data-ticket"),"");
      assert.ok(await page.locator("#shot-ticket").isHidden());
      assert.equal(await page.locator("#shot-export a").getAttribute("href"),"/noc/gamma-redis.json");
    };
    await nocClick("shot-6");await verifyRedis();
    const redisBoard=await (await page.request.get(origin+"/noc/gamma-redis.json")).json();
    assert.equal(redisBoard.uid,"gamma-redis");
    assert.equal(redisBoard.panels.length,8);
    await nocClick("shot-3");await nocClick("shot-ticket");
    await screen("glpi-s3-2");
    await nocClick("wall-mm");await screen("mattermost");
    await nocClick("link-relay");await screen("relay-glpi");
    await nocClick("link-next");await screen("relay-mattermost");
    await nocClick("link-next");await screen("relay-return");
    for(const [tab,id] of [["link-3",3],["link-1",4]]){
      await nocClick(tab);await screen("glpi-s3-"+id);
      await nocClick("link-relay");await screen("review-"+id);
      await nocClick("link-next");await screen("decision-"+id);
    }
    await nocClick("link-redis");await verifyRedis();
    await nocClick("wall-switch");await nocClick("vc-start");await nocClick("vc-step-4");
    assert.equal(await page.locator("#vc-reading").innerText(),"0 / 5");
    await nocClick("vc-branch-2");
    assert.equal(await page.locator("#vc-reading").innerText(),"5 / 5");
    assert.match(await page.locator("#vc-crop").getAttribute("href"),/dossier-recovered/);
    await nocClick("wall-guide");await nocClick("gd-twin");await nocClick("gd-zone-0");
    assert.equal(await page.locator("#gd-crop").getAttribute("href"),await page.locator("#gd-image").getAttribute("src"));
    await nocClick("wall-close");
    const recordedClicks=await page.evaluate(()=>window.nocClicks);
    assert.ok(recordedClicks>0);
    const afterNoc=requests.length;
    for(const url of requests.slice(beforeCapture,afterNoc)){
      if(url.startsWith("blob:"))continue;
      assert.equal(new URL(url).origin,origin);
      assert.match(new URL(url).pathname,/^\/demo-shots\/[a-z0-9-]+\.png$/);
    }
    await page.waitForTimeout(300);
    await studio.locator('[data-to="gx-relations"]').click();
    await page.waitForTimeout(1250);
    await studio.locator("#record-stop").click();
    const clip=studio.locator("#record-download");
    await clip.waitFor();
    assert.match(await clip.getAttribute("download"),/^GAMMA-RUN-A{16}-.*\.(webm|mp4)$/);
    assert.ok(await page.evaluate(()=>window.captureTrack.readyState==="ended"));
    assert.ok(await studio.locator("#record-preview").evaluate(v=>v.src.startsWith("blob:")));
    await page.waitForFunction(()=>document.getElementById("record-preview").videoWidth===320);
    await studio.locator("#gx-clip-marks").getByText(/ · Twin$/).waitFor();
    assert.deepEqual(requests.slice(afterNoc).filter(url=>!url.startsWith("blob:")),[]);
    const clipIndex=await page.evaluate(async()=>await (await fetch(document.getElementById("gx-marks-download").href)).json());
    assert.equal(clipIndex.run_id,"RUN-AAAAAAAAAAAAAAAA");
    assert.equal(clipIndex.incident_id,"INC-A");
    assert.equal(clipIndex.markers.at(-1).label,"Twin");
    assert.deepEqual(clipIndex.markers[0],{offset_ms:0,label:"Dossier ouvert"});
    assert.deepEqual(clipIndex.markers.slice(1,-1).map(m=>m.label),
      ["NOC","NOC · Grafana S3 nº 2","NOC · Grafana S3 nº 3","NOC · Grafana S3 nº 4","NOC · Grafana Redis",
       "NOC · Grafana S3 nº 2","NOC · GLPI","NOC · Mattermost","NOC · Relais HITL","NOC · Reprise Mattermost",
       "NOC · Décision GLPI","NOC · Revue GLPI nº 3","NOC · Refus GLPI nº 3",
       "NOC · Revue GLPI nº 4","NOC · Validation GLPI nº 4","NOC · Grafana Redis",
       "vCenter · Cas A · Étape 1","vCenter · Cas A · Étape 5","vCenter · Cas B · Étape 5","Référence · Twin · Étape 1 · Zone 1","Retour du NOC"]);
    assert.match(clipIndex.video_sha256,/^[0-9a-f]{64}$/);
    const clipBytes=Buffer.from(await clip.evaluate(async a=>Array.from(new Uint8Array(await (await fetch(a.href)).arrayBuffer()))));
    await runReview.locator("summary").click();
    const recordedReview=await exportReview();
    assert.equal(recordedReview.video.video_sha256,clipIndex.video_sha256);
    await consent.uncheck();
    assert.equal((await exportReview()).video,null);
    await runReview.locator("summary").click();
    assert.equal(await clip.getAttribute("href"),null);
    const reopen=async(record,buffer=clipBytes)=>studio.locator("#gx-archive").setInputFiles([
      {name:clipIndex.video,mimeType:"video/webm",buffer},
      {name:"repères.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(record))}
    ]);
    const clipStatus=studio.locator("#recording-status");
    for(const bad of [{incident_id:"INC-B"},{run_id:"RUN-BBBBBBBBBBBBBBBB"},{production_authorized:true},
      {markers:[{offset_ms:20,label:"Twin"},{offset_ms:5,label:"IA"}]},{markers:[{offset_ms:300001,label:"Hors limite"}]}]){
      await reopen({...clipIndex,...bad});
      await clipStatus.filter({hasText:/Archive refusée/}).waitFor();
      assert.ok(await studio.locator("#record-preview").isHidden());
    }
    await reopen(clipIndex,clipBytes.subarray(1));
    await clipStatus.filter({hasText:/Archive refusée/}).waitFor();
    await reopen(clipIndex);
    await clipStatus.filter({hasText:/empreinte vidéo concordante/}).waitFor();
    assert.ok(await start.isDisabled());
    await compareWith(recordedReview);
    await page.waitForFunction(()=>document.getElementById("gx-reference-note").textContent.includes("Vidéo du bilan reconnue"));
    await studio.locator("#gx-clip-marks").getByText(/Relais HITL/).click();
    assert.equal(await page.evaluate(()=>window.nocClicks),recordedClicks);
    await studio.locator("#gx-clip-marks").getByText(/ · Twin$/).click();
    await studio.locator('#gx-clip-marks [aria-current="time"]').filter({hasText:/ · Twin$/}).waitFor();
    await studio.locator("#record-preview").evaluate(v=>v.currentTime=0);
    await studio.locator("#gx-position").filter({hasText:/Dossier ouvert/}).waitFor();
    await studio.locator("#record-clear").click();
    await reopen({...clipIndex,video_sha256:undefined});
    await clipStatus.filter({hasText:/ancienne archive sans empreinte/}).waitFor();
    assert.deepEqual(requests.slice(afterNoc).filter(url=>!url.startsWith("blob:")),[]);
    await page.evaluate(()=>document.getElementById("overview-identity").textContent="");
    await page.waitForFunction(()=>!document.getElementById("record-preview").hasAttribute("src"));
    assert.ok(await pathPanel.isHidden());
    assert.equal(await studio.locator("#gx-clip-marks button").count(),0);
    assert.equal(await diffRows.locator("tr").count(),0);
    await page.evaluate(()=>document.getElementById("overview-identity").textContent=selectedDynamicRun+" · "+overviewIncident);
    await consent.check();await start.click();
    await studio.locator("#record-stop").waitFor();
    await page.evaluate(()=>selectDynamicRun("RUN-BBBBBBBBBBBBBBBB"));
    await page.waitForFunction(()=>window.captureTrack.readyState==="ended");
    assert.ok(await clip.isHidden()&&await start.isDisabled());
    // Simulate an unavailable active pointer in this private, disposable store.
    fs.renameSync(store+"/state.json",store+"/saved-state.json");
    for(const path of ["/","/copilot/copilot.js","/noc/gamma-redis.json"]){
      assert.equal((await page.request.get(origin+path)).status(),503);
    }
  } finally {
    lab?.kill();
    if(addonRoot)fs.rmSync(addonRoot,{recursive:true,force:true});
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
