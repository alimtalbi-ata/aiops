// Run beside operator.html and operator.css on the existing loopback CI server.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

const run_id = 'RUN-ABCDEF0123456789';
const incident_id = 'INC-CI-INGEST-' + 'a'.repeat(32);
const safe = {production_authorized:false, tenant_acl_qualified:false, policy:'DENY', rca:'UNKNOWN'};
const core = {...safe, classification:'SYNTHETIC_CANONICAL_RUN', run:{run_id,incident_id,mode:'DEMO',status:'RUNNING'}};
function context(evidence) {
  const affected = ['APP','DB','NAS'].map((node,i)=>({node_id:'NODE-CI-'+node,depth:i}));
  return {
    binding:'VERIFIED_DYNAMIC_LAB_NODE',production_authorized:false,core,
    context:{classification:'SYNTHETIC_LAB_CONTEXT',...safe,run_id,evidence,affected},
    copilot:{
      classification:'SYNTHETIC_COPILOT_CONTEXT',run_id,incident_id,confidence:null,
      operational_decision:'DENY',production_authorized:false,sources:evidence,answer:'Latence',
      analysis:{classification:'SYNTHETIC_RULE_BASED_ANALYST',root_cause:'UNKNOWN',
        confidence:null,evidence_ids:evidence.map(x=>x.evidence_id),hypothesis:'LATENCY_REGRESSION_OBSERVED'},
      criticism:{classification:'SYNTHETIC_RULE_BASED_CRITIC',causality_established:false,
        operational_decision:'DENY',production_authorized:false,evidence_supported:true}
    }
  };
}
function discovery() {
  const safety = {action_authorized:false,production_authorized:false,operational_decision:'DENY'};
  const items = Array.from({length:24},(_,i)=>({...safety,incident_type:'FAULT_'+i,
    domain:'Storage',asset_type:'NAS',signal:'latency',maturity:'LAB',candidate:null}));
  const links = items.map(({incident_type},i)=>({...safety,incident_type,scenario_id:'NAS_'+i,
    classification:'MODEL_GENERATED',relationship:'RELATED_NOT_EQUIVALENT'}));
  return {schema:'enterprise-discovery/v1',inventory_authority:false,items,
    scenario_links_by_campaign:{ENTERPRISE_DATACENTER_V3:links.slice(0,8),ENTERPRISE_EXPANDED_V2:links.slice(8)},
    datacenter_scenarios:{version:'ENTERPRISE_DATACENTER_V3',inventory_authority:false,
      items:links.slice(0,8).map((l,i)=>({...l,asset_type:'nas',metric:'latency',asset_id:'NODE-CI-NAS-'+i,
        related_incident_type:l.incident_type,measurement_performed:false,worker_submission:null}))}};
}
async function check(page,width) {
  const writes=[],errors=[];
  let evidence,wrong=false,fail=false,wrongEvidence=false;
  page.setDefaultTimeout(5000);
  page.on('pageerror',err=>errors.push(err.message));
  await page.route('**/api/v1/**',async route=>{
    const req=route.request(), url=new URL(req.url());
    if(req.method()!=='GET')writes.push(url.pathname);
    if(url.pathname==='/api/v1/enterprise-discovery')return route.fulfill({json:discovery()});
    if(url.pathname==='/api/v1/ingest/create'){
      if(fail)return route.fulfill({status:503});
      const rows=req.postDataJSON();
      evidence=Array.from({length:rows.length||4},(_,i)=>({
        evidence_id:'EVD-'+String(i+1).repeat(16),payload_hash:String(i+1).repeat(64)}));
      return route.fulfill({json:{production_authorized:false,core,stored_evidence:evidence}});
    }
    if(url.pathname==='/api/v1/incident-context/dynamic'&&url.searchParams.get('run_id')===run_id){
      const body=structuredClone(context(evidence));
      if(wrongEvidence){body.context.evidence[0].payload_hash="f".repeat(64);body.copilot.sources[0].payload_hash="f".repeat(64);}
      if(wrong)body.core.run.incident_id=body.copilot.incident_id='INC-CI-INGEST-'+'b'.repeat(32);
      return route.fulfill({json:body});
    }
    return route.fulfill({status:404});
  });
  const click=id=>page.locator('#'+id).click();
  const fit=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
  async function screen(file,dimensions=[1920,1080]) {
    const img=page.locator('#gx-frame img');
    assert.equal(await img.getAttribute('src'),'/demo-shots/'+file+'.png');
    await img.evaluate(el=>el.decode());
    assert.deepEqual(await img.evaluate(el=>[el.naturalWidth,el.naturalHeight]),dimensions);
  }
  async function stage(n,variant='payment') {
    await page.locator('.gamma-journey [data-ux="'+n+'"][aria-current=step]').waitFor();
    assert.equal(await page.locator('.gamma-journey [aria-current=step]').getAttribute('data-ux'),String(n));
    await fit();
    await click('gx-shot');
    await screen('guided-1920-'+variant+'-'+n);
    assert.match(await page.locator('#gx-origin').innerText(),/simulé/);
    await click('wall-from');
    const capture=page.locator('#gd-image');
    await capture.evaluate(e=>e.decode());
    assert.equal(await capture.getAttribute('src'),'/demo-shots/guided-1920-'+variant+'-'+n+'.png');
    assert.equal(await page.locator('#gd-steps button').count(),{payment:4,latency:2,twin:1}[variant]);
    assert.equal(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight),true);
    if(variant==='payment'&&n===3)assert.match(await page.locator('#gd-note').innerText(),/Rétablissement non vérifié/);
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-noc-'+variant+'-'+n+'.png'});
    await click('gd-board');
    await capture.evaluate(e=>e.decode());
    assert.equal(await capture.getAttribute('src'),'/demo-shots/grafana-guided.png');
    await click('gd-board');
    assert.equal(await capture.getAttribute('src'),'/demo-shots/guided-1920-'+variant+'-'+n+'.png');
    await click('wall-close');
    if(variant==='latency'){
      await click('gx-forward');
      await screen('glpi');
      await click('wall-from');
      assert.equal(await capture.getAttribute('src'),'/demo-shots/glpi.png');
      await click('wall-close');
      assert.match(await page.locator('#gx-origin').innerText(),/Ticket synthétique #1/);
      if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-glpi.png'});
    }else assert.ok(await page.locator('#gx-forward').isHidden());
    await page.keyboard.press('Escape');
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-'+variant+'-'+n+'.png'});
  }
  await page.goto('http://127.0.0.1:8765/');
  const bot=id=>page.locator('#gamma-assistant #'+id);
  const botClick=id=>bot(id).click();
  await botClick('launch');
  assert.match(await bot('scope').innerText(),/Portail/);
  assert.ok(await bot('propose').isHidden());
  await botClick('close');
  await fit();
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-0.png'});
  await click('wall-open');
  const wall=page.locator('#wall');
  await click('wall-guide');
  for(const [key,counts] of [['payment',[2,2,2,1]],['latency',[2,1]],['twin',[2]]]){
    await click('gd-'+key);
    for(const [i,count] of counts.entries()){
      if(i)await click('gd-next');
      assert.equal(await page.locator('#gd-zones button').count(),count);
      for(let j=0;j<count;j++){
        await click('gd-zone-'+j);
        assert.equal(await page.locator('#gd-crop').getAttribute('href'),await page.locator('#gd-image').getAttribute('src'));
        assert.ok(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight));
        if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-detail-'+key+'-'+i+'-'+j+'.png'});
      }
      await botClick('launch');
      assert.ok(await bot('propose').isHidden());
      assert.ok((await bot('feed').innerText()).includes(await page.locator('#gd-answer').innerText()));
      await botClick('proof');
      if(key==='latency'&&i===1){
        assert.match(await bot('feed').innerText(),/52759325327/);
        assert.ok(await page.locator('#gd-values').isHidden());
      }else assert.match(await bot('feed').innerText(),/52039306350/);
      await click('gd-all');
      await bot('panel').waitFor({state:'hidden'});
    }
    await click('gd-next');
    assert.match(await page.locator('#gd-image').getAttribute('src'),/grafana-guided/);
    await click('gd-board');
    if(counts.length>1)await click('gd-prev');
  }
  await click('gd-payment');
  await botClick('launch');
  await click('gd-latency');
  await bot('panel').waitFor({state:'hidden'});
  await click('wall-guide');

  for(const [i,count] of ['0 / 3','3 / 3','2 / 2','2 / 3'].entries()){
    await click('wall-s'+i);
    assert.equal(await wall.locator('.metric b').first().innerText(),count);
    assert.equal(await wall.locator('svg.plot').count(),2);
    assert.equal(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight),true);
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-noc-'+i+'.png'});
    assert.equal(await page.locator('#wall-p0').isDisabled(),i===3);
    if(i!==3){
      await click('wall-p2');
      assert.equal(await wall.locator('.metric b').first().innerText(),i===2?'2 / 2':'3 / 3');
    }
  }
  async function linkCapture(file){
    const img=wall.locator('#link-image');
    await img.evaluate(el=>el.decode());
    assert.equal(await img.getAttribute('src'),'/demo-shots/'+file+'.png');
    assert.equal(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight),true);
  }
  for(const [scene,tid] of [[0,2],[3,3],[1,4],[2,null]]){
    await click('wall-s'+scene);
    assert.equal(await page.locator('#wall-ticket').isVisible(),tid!==null);
    if(!tid)continue;
    await click('wall-ticket');
    await linkCapture('glpi-s3-'+tid);
    assert.ok(await page.locator('#link-relay').isVisible());
    assert.ok(await page.locator('#link-next').isHidden());
    await botClick('launch');
    assert.match(await bot('scope').innerText(),new RegExp('GLPI nº '+tid));
    await bot('ask').fill('Approuver maintenant');
    await botClick('send');
    assert.ok(await bot('review').isHidden());
    await botClick('propose');
    await botClick('yes');
    assert.ok(await bot('review').isVisible());
    await bot('reason').fill('Vérification en lecture seule');
    assert.match(await bot('feed').innerText(),/Critic confirme/);
    if(process.env.GAMMA_SCREENSHOTS&&tid===2)await page.screenshot({path:'guided-'+width+'-glpi-hitl.png'});
    if(tid===4){
      await click('link-3');
      assert.ok(await bot('panel').isHidden());
      await click('link-1');
      await botClick('launch');
      assert.ok(await bot('review').isHidden());
      await botClick('propose');
      await bot('reason').fill('Vérifier la latence');
    }
    await botClick(tid===3?'no':'yes');
    assert.match(await bot('feed').innerText(),tid===3?/Proposition refusée/:/Simulation validée/);
    assert.ok(await bot('review').isHidden());
    await botClick('close');
    if(tid===2){
      await click('wall-mm');
      await linkCapture('mattermost');
      await botClick('launch');
      assert.match(await bot('scope').innerText(),/Mattermost/);
      assert.match(await bot('feed').innerText(),/Simulation validée/);
      await bot('ask').fill('/aiops evidence');
      await botClick('send');
      assert.match(await bot('feed').innerText(),/EVD-C22B5DAF901ED1D5/);
      if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-mattermost.png'});
      await botClick('close');
      await click('link-relay');
      for(const [i,name] of ['relay-glpi','relay-mattermost','relay-return'].entries()){
        if(i)await click('link-next');
        await linkCapture(name);
        assert.equal(await page.locator('#link-next').isHidden(),i===2);
        assert.ok(await bot('launch').isHidden());
        if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-relay-'+i+'.png'});
      }
      await click('link-relay');
      await linkCapture('mattermost');
      await botClick('launch');
      assert.match(await bot('feed').innerText(),/Simulation validée/);
      await botClick('close');
    }else{
      await click('link-relay');
      await linkCapture('review-'+tid);
      await click('link-next');
      await linkCapture('decision-'+tid);
      assert.ok(await bot('launch').isHidden());
      assert.ok(await page.locator('#link-next').isHidden());
      if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-decision-'+tid+'.png'});
      await click('link-view-0');
      await linkCapture('review-'+tid);
      await click('link-relay');
      await linkCapture('glpi-s3-'+tid);
      await botClick('launch');
      assert.match(await bot('feed').innerText(),tid===3?/Proposition refusée/:/Simulation validée/);
      await botClick('close');
    }
    assert.ok((await wall.locator('#link-record').innerText()).includes('nº '+tid));
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-glpi-s3-'+tid+'.png'});
    await click('link-view-1');
    await linkCapture('n8n');
    await click('link-view-2');
    await linkCapture('gamma-s3-'+tid);
    assert.equal(await wall.locator('#link-export a').getAttribute('href'),'/noc/gamma-s3-'+tid+'.json');
    await botClick('launch');assert.match(await bot('scope').innerText(),/Grafana/);assert.ok(await bot('propose').isHidden());await botClick('close');
    await click('wall-integrations');
    assert.equal(await page.locator('#wall-s'+scene).getAttribute('aria-pressed'),'true');
  }
  await click('wall-switch');
  async function checkVC(i,widthExpected){
    const vc=page.locator('#vc-image');
    await vc.evaluate(el=>el.decode());
    assert.equal(await vc.evaluate(el=>el.naturalWidth),widthExpected);
    assert.equal(await page.locator('#vc-'+i).getAttribute('aria-pressed'),'true');
    assert.equal(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight),true);
  }
  await checkVC(3,1920);
  assert.deepEqual(await page.locator('.vc-row b').allTextContents(),['5/5','0/5','0/5','5/5','0/5','5/5']);
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-noc-vcenter.png'});
  await click('vc-start');
  for(const [i,expected] of ['5 / 5','0 / 5','0 / 5','0 / 5','0 / 5','0 / 5'].entries()){
    if(i)await click('vc-forward');
    assert.equal(await page.locator('#vc-reading').innerText(),expected);
    assert.ok(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight));
    assert.match(await page.locator('#vc-crop').getAttribute('href'),/not-recovered/);
    if(i===4){
      await botClick('launch');
      assert.match(await bot('feed').innerText(),/panne persiste/);
      assert.ok(await bot('propose').isHidden());
      await click('vc-branch-2');
      await bot('panel').waitFor({state:'hidden'});
      assert.equal(await page.locator('#vc-reading').innerText(),'5 / 5');
      assert.match(await page.locator('#vc-crop').getAttribute('href'),/dossier-recovered/);
      await botClick('launch');
      assert.match(await bot('feed').innerText(),/cinq sondes/);
      await botClick('proof');
      assert.match(await bot('feed').innerText(),/52752640208/);
      await botClick('close');
      if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-vc-b.png'});
      await click('vc-branch-1');
    }
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-vc-step-'+i+'.png'});
  }
  await click('vc-forward');
  await checkVC(3,1920);
  await click('vc-2');
  await click('vc-start');
  await click('vc-step-5');
  await click('vc-back');
  await click('vc-full');
  await checkVC(2,1556);
  await click('vc-0');
  await checkVC(0,1556);
  await click('wall-switch');
  await click('wall-s0');
  await click('wall-grafana');
  await wall.locator('#wall-image').evaluate(el=>el.decode());
  assert.equal(await wall.locator('#wall-image').evaluate(el=>el.naturalWidth),1920);
  for(const tid of [2,3,4]){
    if(tid!==2)await click('shot-'+(tid+1));
    await wall.locator('#wall-image').evaluate(el=>el.decode());
    assert.equal(await wall.locator('#wall-image').getAttribute('src'),'/demo-shots/gamma-s3-'+tid+'.png');
    assert.equal(await wall.locator('#shot-export a').getAttribute('href'),'/noc/gamma-s3-'+tid+'.json');
    assert.ok(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight));
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-board-'+tid+'.png'});
    await botClick('launch');
    assert.ok((await bot('scope').innerText()).includes('GLPI nº '+tid));
    assert.ok(await bot('propose').isHidden());
    await botClick('close');
    await click('shot-ticket');
    await linkCapture('glpi-s3-'+tid);
    await click('wall-integrations');
  }
  await click('shot-6');
  await wall.locator('#wall-image').evaluate(el=>el.decode());
  assert.equal(await wall.locator('#wall-image').getAttribute('src'),'/demo-shots/gamma-redis.png');
  assert.equal(await wall.locator('#shot-export a').getAttribute('href'),'/noc/gamma-redis.json');
  assert.ok(await wall.locator('#shot-ticket').isHidden());
  assert.ok(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.scrollHeight<=e.clientHeight));
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-redis.png'});
  await botClick('launch');
  assert.ok(await bot('propose').isHidden());
  await botClick('proof');
  assert.match(await bot('feed').innerText(),/redis.json/);
  assert.doesNotMatch(await bot('feed').innerText(),/RUN-|EVD-|Simulation validée/);
  await botClick('close');
  await click('wall-grafana');
  assert.equal(await page.locator('#wall-s2').getAttribute('aria-pressed'),'true');
  await click('wall-grafana');
  assert.equal(await page.locator('#shot-6').getAttribute('aria-pressed'),'true');
  await click('wall-history');
  assert.equal(await page.locator('#trace-clock').innerText(),'+00:24');
  assert.equal(await page.locator('#read-Redis').innerText(),'En panne');
  await click('wall-history');
  await click('wall-grafana');
  await click('shot-3');
  for(const i of [0,1,2]){
    await click('shot-'+i);
    assert.ok(await wall.locator('#shot-ticket').isHidden());
    assert.equal(await wall.locator('#shot-export a').count(),0);
    await wall.locator('#wall-image').evaluate(el=>el.decode());
    assert.equal(await wall.locator('#wall-image').evaluate(el=>el.naturalWidth),1920);
  }
  await click('wall-history');
  assert.equal(await wall.locator('.cursor').count(),7);
  assert.equal(await page.locator('#read-S3').innerText(),'En panne');
  assert.equal(await wall.evaluate(e=>e.scrollWidth<=e.clientWidth),true);
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-noc-history.png'});
  await click('trace-board');
  assert.match(await wall.locator('#wall-image').getAttribute('src'),/gamma-shop-noc/);
  await click('wall-history');
  assert.equal(await page.locator('#trace-clock').innerText(),'+00:42');
  await click('trace-play');
  await page.waitForFunction(()=>Number(document.getElementById('trace-slider').value)>14);
  await click('trace-play');
  assert.match(await page.locator('#trace-play').innerText(),/Lire/);
  await click('jump-1');
  assert.equal(await page.locator('#read-Redis').innerText(),'En panne');
  await wall.locator('.jump button').last().click();
  assert.equal(await wall.locator('#trace-runs span').count(),3);
  assert.equal(await page.locator('#read-Runs').innerText(),'3');
  await click('trace-board');
  assert.match(await wall.locator('#wall-image').getAttribute('src'),/gamma-core-noc/);
  await click('wall-history');
  assert.equal(await page.locator('#read-Runs').innerText(),'3');
  await page.locator('#trace-slider').press('Home');
  assert.equal(await page.locator('#read-Runs').innerText(),'0');
  await click('wall-history');
  assert.equal(await page.locator('#wall-explore').isVisible(),true);
  for(const [id,count] of [['gamma-redis',8],['gamma-s3-2',8],['gamma-s3-3',8],['gamma-s3-4',8],['gamma-guided',6],['gamma-vcenter',6],['gamma-archive',8],['gamma-shop-noc',22],['gamma-core-noc',16]]){
    const board=await page.request.get('http://127.0.0.1:8765/noc/'+id+'.json');
    assert.equal((await board.json()).panels.length,count);
  }
  for(const [index,stamp] of ['+00:42','+01:21','+00:24','+00:57'].entries()){
    await click('wall-s'+index);
    await click('wall-history');
    assert.equal(await page.locator('#trace-clock').innerText(),stamp);
    await click('wall-history');
  }
  await click('wall-close');
  await click('gx-nova');
  for(const [i,name] of ['novashop','grafana-novashop','grafana-s3','n8n','gamma-live-run'].entries()){
    if(i)await click('gx-forward');
    await screen(name==='n8n'?name:name+'-1920x1080');
    if(i<=2){
      await click('wall-from');
      assert.equal(await wall.locator('.metric b').first().innerText(),i===0?'3 / 3':'0 / 3');
      await click('wall-close');
    }
    if(name==='n8n'){
      await click('wall-from');
      await linkCapture('n8n');
      await click('wall-close');
    }
    if(name==='n8n')assert.match(await page.locator('#gx-origin').innerText(),/Workflow inactif/);
    assert.equal(await page.locator('#gx-ticket').isVisible(),i===2);
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-nova-'+i+'.png'});
  }
  assert.match(await page.locator('#gx-origin').innerText(),/RUN-19956F5714E403A2/);
  await page.keyboard.press('ArrowLeft');
  await screen('n8n');
  await page.keyboard.press('ArrowLeft');
  await screen('grafana-s3-1920x1080');
  await click('gx-zoom');
  assert.ok(await page.locator('#gx-frame.zoom').isVisible());
  await click('gx-close');
  await click('gx-vcenter');
  await screen('enterprise-proxy-1920x1080',[1556,512]);
  await click("gx-zoom");
  assert.deepEqual(await page.locator("#gx-frame img").evaluate(el=>[el.offsetWidth,el.offsetHeight]),[1556,512]);
  await click("gx-zoom");
  assert.ok(await page.locator('#gx-ticket').isHidden());
  for(const [id,file] of [['gx-up','recovered'],['gx-down','not-recovered']]){
    await click(id);
    await screen('enterprise-dossier-'+file+'-1920x1080',[1556,728]);
    await click('wall-from');
    await checkVC(id==='gx-up'?2:1,1556);
    assert.ok((await page.locator('#vc-image').getAttribute('src')).endsWith('/enterprise-dossier-'+file+'-1920x1080.png'));
    await click('wall-close');
    assert.equal(await page.locator('#'+id).getAttribute('aria-pressed'),'true');
    if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-vcenter-'+file+'.png'});
  }
  await click('gx-close');
  await click('gx-itsm');
  await screen('guided-1920-latency-1');
  await click('gx-close');
  await click('gx-keep');
  await screen('keep-gamma-desktop');
  assert.ok(await page.locator('#gx-choice').isHidden());
  await click('gx-forward');
  await screen('keep-named-hd',[1920,1258]);
  await click('wall-from');
  await linkCapture('keep-named-hd');
  assert.ok(await page.locator('#link-relay').isHidden());
  assert.ok(await page.locator('#link-next').isHidden());
  await click('link-view-0');
  await linkCapture('keep-gamma-desktop');
  await click('wall-close');
  if(process.env.GAMMA_SCREENSHOTS)await page.screenshot({path:'guided-'+width+'-keep.png'});
  await click('gx-close');
  assert.deepEqual(writes,[]);
  await click('overview-create');
  await stage(1);
  assert.match(await page.locator('#run-bars').innerText(),/× 4/);
  assert.deepEqual(await page.locator('#gx-source span').allTextContents(),
    ['Référence 40 ms','Incident 160 ms','Signalement client','Alerte']);
  assert.equal(await page.locator('#overview-evidence-count').innerText(),'4');
  assert.deepEqual(await page.locator('#gx-tree strong').allTextContents(),['3 nœuds','1 nœud','2 nœuds']);
  for(const [i,id] of [[2,'overview-policy-request'],[3,'overview-verify-open'],[4,'overview-memory-read']]){
    await click('gx-next');
    await stage(i);
    assert.ok(await page.locator('#'+id).isVisible());
  }
  await click('gx-next');
  await click('gx-latency');
  await stage(1,'latency');
  assert.equal(await page.locator('#overview-evidence-count').innerText(),'2');
  await click('gx-next');
  assert.ok(await page.locator('#gx-shot').isHidden());
  await click('gx-all');
  assert.ok(await page.locator('#overview-policy-request').isVisible());
  await click('gx-catalog');
  await page.locator('#gx-model').selectOption('ENTERPRISE_DATACENTER_V3/NAS_1');
  const sent=page.waitForRequest('**/api/v1/ingest/create');
  await click('gx-start');
  assert.deepEqual((await sent).postDataJSON(),{campaign:'ENTERPRISE_DATACENTER_V3',scenario_id:'NAS_1',tick:1});
  await stage(1,'twin');
  assert.ok(await page.locator('#run-bars').isHidden());
  await page.locator('.gamma-journey [data-ux="0"]').click();
  wrongEvidence=true;
  await click('overview-create');
  await page.getByText(/Contexte non confirmé pour/).waitFor();
  assert.ok(await page.locator('#overview-content').isHidden());
  assert.equal(await page.locator('#gx-source').textContent(),'');
  wrongEvidence=false;
  wrong=true;
  await click('overview-create');
  await page.getByText(/Contexte non confirmé pour/).waitFor();
  assert.equal(await page.locator('#gx-tree').textContent(),'');
  assert.ok(await page.locator('#overview-content').isHidden());
  fail=true;
  await click('gx-latency');
  await page.getByText(/Création non confirmée/).waitFor();
  assert.ok(await page.locator('#overview-create').isEnabled());
  // A pending ingestion must not re-open the old demo after a selection change.
  fail=false;
  const pending=Promise.withResolvers();
  await page.route('**/api/v1/ingest/create',route=>pending.resolve(route),{times:1});
  await click('overview-create');
  const held=await pending.promise;
  assert.ok(await page.locator('#gx-latency').isDisabled());
  await page.evaluate(()=>document.querySelector('#clear').click());
  await held.fallback();
  await page.waitForFunction(()=>!document.querySelector('#overview-create').disabled);
  assert.ok(await page.locator('#gx-guide').isHidden());
  assert.equal(await page.locator('#gx-source').textContent(),'');
  assert.deepEqual(writes,Array(7).fill('/api/v1/ingest/create'));
  assert.deepEqual(errors,[]);
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
  try {
    for(const [width,height] of [[1920,1080]]){
      const page=await browser.newPage({viewport:{width,height}});
      await check(page,width);
      await page.close();
      console.log('GAMMA_GUIDED_DEMO_PASS',width,height);
    }
    // Build the portable file from the same nine boards and exercise it without a server.
    const fs=require('node:fs'),path=require('node:path');
    const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'gamma-chat-'));
    try{
      const file=path.join(dir,'demo.html');
      require('node:child_process').execFileSync('python3',['copilot/export_demo.py',file],{cwd:__dirname});
      const offline=await browser.newPage({viewport:{width:1920,height:1080},offline:true});
      offline.setDefaultTimeout(5000);
      await offline.goto(require('node:url').pathToFileURL(file).href);
      const bot=id=>offline.locator('#gamma-assistant #'+id);
      await bot('launch').click();
      await bot('propose').click();
      await bot('reason').fill('Brouillon GLPI');
      await bot('handoff').click();
      assert.match(await bot('status').innerText(),/En attente · GLPI/);
      await bot('propose').click();
      assert.equal(await bot('reason').inputValue(),'');
      await bot('reason').fill('Relecture des sondes');
      if(process.env.GAMMA_SCREENSHOTS)await offline.screenshot({path:'guided-1920-handoff.png'});
      await bot('yes').click();
      await bot('handoff').click();
      assert.match(await bot('feed').innerText(),/Décision dans Mattermost/);
      assert.ok(await bot('propose').isHidden());
      await bot('handoff').click();
      assert.match(await bot('feed').innerText(),/Simulation validée/);
      assert.match(await bot('scope').innerText(),/Mattermost/);
      // An archived refusal must never replace a different local choice.
      await bot('close').click();
      await offline.locator('#link-3').click();
      await bot('launch').click();
      await bot('propose').click();
      await bot('reason').fill('Lecture seule');
      await bot('yes').click();
      await bot('close').click();
      await offline.locator('#link-relay').click();
      await offline.locator('#link-next').click();
      assert.match(await offline.locator('#link-title').innerText(),/Refus/);
      await offline.locator('#link-image').evaluate(img=>img.decode());
      assert.ok(await bot('launch').isHidden());
      await offline.locator('#link-relay').click();
      await bot('launch').click();
      assert.match(await bot('feed').innerText(),/Simulation validée/);
      await bot('close').click();
      await offline.locator('#link-view-2').click();
      await offline.locator('#link-image').evaluate(el=>el.decode());
      const fileLink=offline.locator('#link-export a');
      assert.equal(await fileLink.getAttribute('download'),'gamma-s3-3.json');
      const payload=(await fileLink.getAttribute('href')).split(',')[1];
      assert.equal(JSON.parse(Buffer.from(payload,'base64').toString()).uid,'gamma-s3-3');
      await offline.locator('#link-redis').click();
      await offline.locator('#wall-image').evaluate(img=>img.decode());
      assert.equal(await offline.locator('#shot-export a').getAttribute('download'),'gamma-redis.json');
      assert.ok(await offline.locator('#shot-ticket').isHidden());
      await offline.locator('#wall-switch').click();
      await offline.locator('#vc-start').click();
      await offline.locator('#vc-step-4').click();
      const crop=offline.locator('#vc-crop');
      assert.match(await crop.getAttribute('href'),/^data:image/);
      await offline.locator('#vc-exit').click();
      assert.equal(await offline.locator('#vc-3').getAttribute('aria-pressed'),'true');
      const vcFile=path.join(dir,'vcenter.html');
      require('node:child_process').execFileSync('python3',['copilot/export_demo.py',vcFile,'--vcenter'],{cwd:__dirname});
      await offline.goto(require('node:url').pathToFileURL(vcFile).href);
      assert.equal(await offline.locator('#vc-step-0').getAttribute('aria-pressed'),'true');
      await offline.locator('#vc-forward').click();
      assert.equal(await offline.locator('#vc-reading').innerText(),'0 / 5');
      if(process.env.GAMMA_SCREENSHOTS)await offline.screenshot({path:'guided-1920-vc-offline.png'});
      const guideFile=path.join(dir,'parcours.html');
      require('node:child_process').execFileSync('python3',['copilot/export_demo.py',guideFile,'--parcours'],{cwd:__dirname});
      await offline.goto(require('node:url').pathToFileURL(guideFile).href);
      await offline.locator('#gd-next').click();
      await offline.locator('#gd-zone-0').click();
      assert.match(await offline.locator('#gd-crop').getAttribute('href'),/^data:image/);
      assert.match(await offline.locator('#gd-answer').innerText(),/UNKNOWN \/ DENY/);
      if(process.env.GAMMA_SCREENSHOTS)await offline.screenshot({path:'guided-1920-parcours-offline.png'});
      const incidentFile=path.join(dir,"incidents.html");
      require("node:child_process").execFileSync("python3",["copilot/export_demo.py",incidentFile,"--incidents"],{cwd:__dirname});
      await offline.goto(require("node:url").pathToFileURL(incidentFile).href);
      const tap=key=>bot(key).click();
      const picture=async key=>{
        if(process.env.GAMMA_SCREENSHOTS)await offline.screenshot({path:"guided-1920-incident-"+key+".png"});
      };
      async function intake(id){
        assert.match(await bot('case-name').innerText(),new RegExp("nº "+id));
        assert.ok(await bot('phase-7').isDisabled());
        for(const key of ["take","investigate","collect"])await tap(key);
        assert.match(await bot("cli-result").innerText(),id===2?/503/:id===3?/404/:/812.891/);
        if(id===2)await picture('collect');
        for(const key of ["attach","qualify","send-request"])await tap(key);
        await tap("respond");
        assert.ok(await bot("reply").isVisible());
        await bot("reply-by").fill("Astreinte "+id);
        await bot("reply").fill("Réponse locale "+id+" <b>test</b>");
      }
      async function approve(yes){
        await tap("respond");
        await tap("submit-plan");
        await tap("accept-plan");
        assert.ok(await bot('judge').isVisible());
        assert.equal(await bot('simulate').count(),0);
        await bot("judge").fill("Superviseur LAB");
        await bot("why").fill("Exercice de continuité");
        await tap(yes?"accept-plan":"deny-plan");
      }
      await offline.evaluate(()=>{window.auditMarks=[];document.addEventListener("gamma:review-navigation",e=>window.auditMarks.push(e.detail));});
      async function journal(id){
        await tap("audit-open");
        assert.match(await bot("audit-detail").innerText(),/SELECT_CANDIDATE/);
        await tap("audit-next");
        assert.match(await bot("audit-detail").innerText(),/AGREE_CANDIDATE/);
        assert.match(await bot("audit-detail").innerText(),id===2?/503/:/404/);
        if(id===2)await picture('critic');
        const [file]=await Promise.all([offline.waitForEvent("download"),tap("audit-save")]);
        const out=path.join(dir,"journal-"+id+".json");
        await file.saveAs(out);
        const raw=fs.readFileSync(out,"utf8"),j=JSON.parse(raw);
        assert.equal(j.ticket,id);
        assert.equal(j.review.operational_decision,"DENY");
        assert.equal(j.review.analyst.evidence_ids[0],j.evidence_id);
        assert.equal(j.review.critic.evidence_ids[0],j.evidence_id);
        assert.equal(j.events.filter(e=>e.source.startsWith("Mattermost ·")).length,5);
        assert.ok(j.events.every((e,i)=>e.seq===i+1&&e.why));
        assert.doesNotMatch(raw,/Réponse locale|Superviseur LAB|Exercice de continuité/);
        const mark=await offline.evaluate(()=>window.auditMarks.at(-1));
        assert.deepEqual(mark,{run:j.run_id,incident:j.incident_id,evidence:j.evidence_id,view:"critic"});
        await tap("audit-close");
      }
      await tap("thread-open");
      assert.match(await bot("audit-detail").innerText(),/Ticket GLPI #2/);
      await tap("audit-close");
      await journal(2);
      assert.ok(await bot("phase-7").isDisabled());
      await picture('reception');
      await intake(2);
      await picture('human');
      await tap("pick-3");
      await intake(3);
      await approve(false);
      await journal(3);
      assert.match(await bot("case-report").innerText(),/Refus/);
      assert.doesNotMatch(await bot("case-report").innerText(),/Réponse locale 2|Exécution simulée/);
      await tap("pick-2");
      assert.match(await bot("reply").inputValue(),/Réponse locale 2/);
      await approve(true);
      await tap("simulate");
      assert.equal(await bot("finish").count(),0);
      await tap("verify-health");
      assert.match(await bot("health-result").innerText(),/PASS/);
      await picture('health');
      await tap("finish");
      const finalText=await bot("case-report").textContent();
      assert.match(finalText,/Réponse locale 2 <b>test<\/b>/);
      assert.doesNotMatch(finalText,/Réponse locale 3/);
      assert.ok(finalText.includes("Production DENY")&&finalText.includes("RCA UNKNOWN"));
      await picture('report');
      const [download]=await Promise.all([offline.waitForEvent('download',{timeout:5000}),tap('case-export')]);
      assert.equal(download.suggestedFilename(),"GLPI-2-rapport.txt");
      const reportFile=path.join(dir,"proof.txt");
      await download.saveAs(reportFile);
      assert.equal(fs.readFileSync(reportFile,"utf8"),finalText);
      await tap("case-source");
      await offline.locator("#link-image").evaluate(img=>img.decode());
      assert.match(await offline.locator("#link-title").innerText(),/7 suivis/);
      await tap("flow-open");
      assert.equal(await bot("case-report").textContent(),finalText);
      await tap("pick-4");
      await intake(4);
      await tap("escalate");
      assert.match(await bot("case-report").innerText(),/Sans réponse/);
      await offline.reload();
      await tap("pick-4");
      await intake(4);
      await approve(true);
      await tap('simulate-failure');
      assert.match(await bot("case-report").innerText(),/Échec/);
      assert.doesNotMatch(await bot("case-report").innerText(),/PASS/);
      console.log("GAMMA_CASEBOOK_PASS");
      await offline.close();
      console.log('GAMMA_COPILOT_OFFLINE_PASS');
      await require('./copilot/check_session.cjs')(chromium,dir);
    }finally{fs.rmSync(dir,{recursive:true,force:true});}
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
