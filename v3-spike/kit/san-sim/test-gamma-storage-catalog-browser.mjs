// Execute the actual inline viewer script in an isolated Node VM, no browser/network.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
import {simulate} from './storage-playback.mjs';
import {execFileSync} from 'node:child_process';
import {ARRAY_PROFILES, ARRAY_CASES} from './array-model.mjs';
import {NAS_PROFILES, NAS_CASES, nasBaseline, nasTransition, nasView} from './nas-model.mjs';
const html=fs.readFileSync(new URL('./gamma-storage-catalog.html',import.meta.url),'utf8');
const match=html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match,'inline browser controller missing');
const source=JSON.parse(execFileSync('python3',['multivendor_catalog.py'],{cwd:new URL('.',import.meta.url)}).toString());
const view=JSON.parse(execFileSync('python3',['-c','import json,sys; from gamma_storage_catalog import view; print(json.dumps(view(json.load(sys.stdin))))'],{cwd:new URL('.',import.meta.url),input:JSON.stringify(source)}).toString());
// Match every public catalog selection to the actual model's create-run parameters.
const expectedBindings=[
 ...ARRAY_PROFILES.flatMap(profile=>ARRAY_CASES.map(scenario=>profile+':'+scenario)),
 ...NAS_PROFILES.flatMap(profile=>NAS_CASES.map(scenario=>profile+':'+scenario))
].sort();
assert.deepEqual(source.scenarios.map(r=>r.profile+':'+r.simulator_scenario).sort(),expectedBindings);
assert.deepEqual(view.scenarios.map(r=>r.profile+':'+r.simulator_scenario).sort(),expectedBindings);
const aliases=source.scenarios.filter(r=>r.scenario!==r.simulator_scenario);
assert.equal(aliases.length,3);
for(const r of aliases){
 assert.equal(r.id,'storage.nas.'+r.profile+'.quota-saturated');
 assert.equal(r.simulator_scenario,'quota-exhaustion');
 const fault=nasTransition(nasBaseline(),r.simulator_scenario,'fault');
 assert.equal(fault.phase,'DEGRADED');
 assert.equal(nasView(fault.data).quota_free_bytes,0);
 const restored=nasTransition(fault.data,r.simulator_scenario,'restore');
 assert.equal(restored.phase,'RESTORED');
 assert.ok(nasView(restored.data).quota_free_bytes>0);
}
console.log('PASS: 42/42 bindings to existing model keys; 3/3 legacy quota IDs retain valid fault/restore transitions');
function node(){
 return {value:'',textContent:'',children:[],style:{},listeners:{},dataset:{},attrs:{},
  setAttribute(name,value){this.attrs[name]=value;},
  get lastElementChild(){return this.children.at(-1)??null},
  addEventListener(event,fn){this.listeners[event]=fn},replaceChildren(){this.children=[]},appendChild(x){this.children.push(x)}};
}
async function run(payload,timelineAvailable=true){
 const ids=Array.from(html.matchAll(/ id="([\w-]+)"/g), m=>m[1]);
 const elements=Object.fromEntries(ids.map(id=>[id,node()]));
 const document={body:node(),addEventListener(){},getElementById(id){assert.ok(elements[id]);return elements[id]},createElement(){return node()}};
 const sandbox={document,location:{pathname:'/'},crypto:webcrypto,atob,btoa,TextDecoder,Uint8Array,fetch:async url=>{
  if(url==='./observed_source_timeline.html')return {ok:timelineAvailable};
  if(url==='./gamma-storage-view.json')return {ok:true,json:async()=>payload};
  throw Error('Unexpected catalog request');
 },Object,Set,Error};
 vm.runInNewContext(match[1],sandbox,{timeout:1000});
 sandbox.enablePlayback(simulate);
 await new Promise(resolve=>setImmediate(resolve));
 await new Promise(resolve=>setImmediate(resolve));
 return elements;
}
const good=await run(view);
assert.equal(good.total.textContent,42);
assert.equal(good.block.textContent,24);
assert.equal(good.nas.textContent,18);
assert.equal(good.rows.children.length,42);
// Select every row through the actual UI. Only ONTAP block path loss offers the receipt reader.
assert.match(html, /id="timeline"[^>]+href="\.\/observed_source_timeline\.html"/);
const withoutTimeline=await run(view,false);
assert.equal(withoutTimeline.rows.children.length,42);
assert.equal(withoutTimeline.timeline.hidden,true);
const visited=new Set();
let convergenceCount=0;
for(const row of good.rows.children){
 row.lastElementChild.children[0].listeners.click();
 const id=good.identity.textContent;
 assert.equal(good.timeline.hidden,id!=='storage.block.ontap.path-loss');
 const record=view.scenarios.find(r=>r.id===id);
 assert.ok(record);
 visited.add(id);
 const frames=simulate(record);
 const catchesUp=['replication-link','replication-lag','snapshot-copy-lag'].includes(record.scenario);
 const expected=['BASELINE','DEGRADED',...(catchesUp?['CATCHING_UP']:[]),'RESTORED'];
 assert.deepEqual(frames.map(f=>f.phase),expected);
 assert.notDeepEqual(frames[0].metrics,frames[1].metrics);
 assert.equal(good.session.hidden,false);
 good.focus.listeners.click();
 assert.equal(good.history.hidden,false);
 for(const frame of frames){
  const cards=good.history.children;
  assert.equal(cards.length,expected.indexOf(frame.phase)+1);
  assert.equal(cards.at(-1).dataset.phase,frame.phase);
  assert.equal(cards.at(-1).children[2].textContent,frame.indicator.display);
  assert.ok(Object.values(frame.metrics).includes(frame.indicator.display));
  assert.ok(Number.isFinite(frame.indicator.value) && frame.indicator.value>=0);
  const width=parseFloat(cards.at(-1).children[3].children[0].style.width);
  assert.ok(width>=0 && width<=100);
  const current=good.steps.children.filter(n=>n.attrs['aria-current']==='step');
  assert.equal(current.length,1);
  assert.equal(current[0].dataset.phase,frame.phase);
  assert.deepEqual(good.metrics.children.map(tr=>tr.lastElementChild.textContent),Object.values(frame.metrics));
  if(frame.phase==='CATCHING_UP'){
   convergenceCount++;
   assert.equal(frame.metrics['Objectif respecté'] ?? frame.metrics['Copie synchronisée'],'Non');
  }
  good.next.listeners.click();
 }
 assert.equal(good.reset.disabled,true);
 assert.equal(good.history.children.length,1);
 good.focus.listeners.click();
 assert.equal(good.history.hidden,true);
}
assert.equal(visited.size,42);
assert.equal(convergenceCount,18);
good.search.value='ontap path-loss';good.search.listeners.input();
assert.equal(good.rows.children.length,1);
assert.equal(good.timeline.hidden,false);
good.next.listeners.click();
assert.equal(good.metrics.children[0].lastElementChild.textContent,'1 / 2');
good.reset.listeners.click();
assert.equal(good.metrics.children[0].lastElementChild.textContent,'2 / 2');
good.search.value='aucun résultat';good.search.listeners.input();
assert.equal(good.session.hidden,true);
assert.equal(good.timeline.hidden,true);
good.clear.listeners.click();
assert.equal(good.rows.children.length,42);
console.log('PASS: 42 scenarios, 18 catch-up phases, reset, filters and optional timeline');
good.family.value='nas';good.family.listeners.change();
assert.equal(good.rows.children.length,18);
good.search.value='ontap-nas quota';good.search.listeners.input();
assert.equal(good.rows.children.length,1);
assert.equal(good.rows.children[0].children[1].textContent,'ONTAP NAS');
assert.equal(good.rows.children[0].children[2].children[0].textContent,'quota-exhaustion');
good.search.value='ontap-nas quota-exhaustion';good.search.listeners.input();
assert.equal(good.rows.children.length,1);
good.family.value='';good.family.listeners.change();
assert.equal(good.rows.children.length,1);
const invalid=structuredClone(view);
invalid.scenarios[0]=structuredClone(invalid.scenarios[1]);
const bad=await run(invalid);
assert.match(bad.status.textContent,/Catalogue indisponible/);
assert.equal(bad.rows.children.length,0);
const forged=structuredClone(view);
forged.source_blob_sha='0'.repeat(40);
const rejected=await run(forged);
assert.match(rejected.status.textContent,/Catalogue indisponible/);
assert.equal(rejected.rows.children.length,0);
const badMapping=structuredClone(view);
badMapping.scenarios.find(r=>r.scenario==='quota-saturated').simulator_scenario='quota-saturated';
const badBinding=await run(badMapping);
assert.match(badBinding.status.textContent,/Catalogue indisponible/);
assert.equal(badBinding.rows.children.length,0);
const legacy=structuredClone(view);
for(const row of legacy.scenarios)delete row.simulator_scenario;
const historical=await run(legacy);
assert.equal(historical.rows.children.length,42);
console.log('GAMMA Demo Storage browser controller: PASS (42 rows, NAS/search filters, fail-closed duplicate)');

const sample=JSON.parse(execFileSync('python3',['-c',
 'import json; import test_storage_play_binding as t; from storage_play_publication import prepare_observed_evidence_handoff; x=t.BindingTests(); x.setUp(); print(json.dumps(prepare_observed_evidence_handoff(x.receipt,x.scenario if hasattr(x,"scenario") else x.receipt["scenario_id"])))'],
 {cwd:new URL('.',import.meta.url)}).toString());
async function inspectArchive(archive){
 const ui=await run(view);
 await ui['observed-file'].listeners.change({target:{files:[{size:JSON.stringify(archive).length,text:async()=>JSON.stringify(archive)}]}});
 return ui;
}
// A slow earlier file must never overwrite a later successful selection.
const raceUI=await run(view);
let releaseOld;
const oldRead=new Promise(resolve=>{releaseOld=resolve;});
const change=raceUI['observed-file'].listeners.change;
const stale=change({target:{files:[{size:JSON.stringify(sample).length,text:()=>oldRead}]}});
const latest=change({target:{files:[{size:JSON.stringify(sample).length,text:async()=>JSON.stringify(sample)}]}});
await latest;
assert.equal(raceUI['observed-rows'].children.length,3);
releaseOld(JSON.stringify({...sample,observed_drafts_persisted:true}));
await stale;
assert.equal(raceUI['observed-rows'].children.length,3);
assert.match(raceUI['observed-status'].textContent,/3 observations locales/);
const accepted=await inspectArchive(sample);
assert.equal(accepted['observed-rows'].children.length,3);
assert.match(accepted['observed-status'].textContent,/3 observations locales/);
const falselyPublished=structuredClone(sample);
falselyPublished.observed_drafts_persisted=true;
const falselyAccepted=await inspectArchive(falselyPublished);
assert.equal(falselyAccepted['observed-rows'].children.length,0);
assert.match(falselyAccepted['observed-status'].textContent,/incompatible ou invalide/);
const tampered=structuredClone(sample);
tampered.evidence_requests[1].payload.source_packet_base64=tampered.evidence_requests[0].payload.source_packet_base64;
const denied=await inspectArchive(tampered);
assert.equal(denied['observed-rows'].children.length,0);
assert.match(denied['observed-status'].textContent,/incompatible ou invalide/);
const forgedPaths=structuredClone(sample);
const req=forgedPaths.evidence_requests[1];
const decoded=JSON.parse(Buffer.from(req.payload.source_packet_base64,'base64').toString('utf8'));
decoded.data.paths.path_b_available=true;
const encoded=Buffer.from(JSON.stringify(decoded));
const digest=Buffer.from(await webcrypto.subtle.digest('SHA-256',encoded)).toString('hex');
req.payload.source_packet_base64=encoded.toString('base64');
req.payload.input_sha256=digest;
req.provenance.input_sha256=digest;
const inconsistent=await inspectArchive(forgedPaths);
assert.equal(inconsistent['observed-rows'].children.length,0);
assert.match(inconsistent['observed-status'].textContent,/incompatible ou invalide/);
console.log('PASS: observed ONTAP archive browser render and tamper rejection');
