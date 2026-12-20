// Execute the actual inline viewer script in an isolated Node VM, no browser/network.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';
const html=fs.readFileSync(new URL('./gamma-storage-catalog.html',import.meta.url),'utf8');
const match=html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match,'inline browser controller missing');
const source=JSON.parse(execFileSync('python3',['multivendor_catalog.py'],{cwd:new URL('.',import.meta.url)}).toString());
const view=JSON.parse(execFileSync('python3',['-c','import json,sys; from gamma_storage_catalog import view; print(json.dumps(view(json.load(sys.stdin))))'],{cwd:new URL('.',import.meta.url),input:JSON.stringify(source)}).toString());
function node(){
 return {value:'',textContent:'',children:[],listeners:{},addEventListener(event,fn){this.listeners[event]=fn},replaceChildren(){this.children=[]},appendChild(x){this.children.push(x)}};
}
async function run(payload){
 const ids=['search','family','rows','status','block','nas','total'];
 const elements=Object.fromEntries(ids.map(id=>[id,node()]));
 const document={getElementById(id){assert.ok(elements[id]);return elements[id]},createElement(){return node()}};
 const sandbox={document,fetch:async()=>({ok:true,json:async()=>payload}),Object,Set,Error};
 vm.runInNewContext(match[1],sandbox,{timeout:1000});
 await new Promise(resolve=>setImmediate(resolve));
 await new Promise(resolve=>setImmediate(resolve));
 return elements;
}
const good=await run(view);
assert.equal(good.total.textContent,42);
assert.equal(good.block.textContent,24);
assert.equal(good.nas.textContent,18);
assert.equal(good.rows.children.length,42);
good.family.value='nas';good.family.listeners.change();
assert.equal(good.rows.children.length,18);
good.search.value='ontap-nas quota';good.search.listeners.input();
assert.equal(good.rows.children.length,1);
assert.equal(good.rows.children[0].children[1].textContent,'ontap-nas');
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
console.log('GAMMA Demo Storage browser controller: PASS (42 rows, NAS/search filters, fail-closed duplicate)');
