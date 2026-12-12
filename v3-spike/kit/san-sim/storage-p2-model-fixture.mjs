// Disposable model qualification fixture, NOT a Core or Evidence service.
import { spawnSync } from 'node:child_process';
import { fixture,CORE } from './storage-p2b-case.mjs';
import { projectStorageForExistingRun } from './storage-p2-evidence.mjs';
import { readStorageForDiagnosis } from './storage-p2-readback.mjs';
const observed_at=process.argv[2];
if(process.argv.length!==3 || typeof observed_at!=='string' ||
    new Date(observed_at).toISOString()!==observed_at) throw Error('invalid fixture time');
const {x,core}=fixture('replication-link','restore');
core.version=1;
x.evidence_request.observed_at=observed_at;
const doc=projectStorageForExistingRun(x,core,Date.now()).evidence_request;
const hash=spawnSync('python3',['-c',
  "import hashlib,json,sys; print(hashlib.sha256(json.dumps(json.load(sys.stdin),sort_keys=True,separators=(',',':')).encode()).hexdigest())"],
  {input:JSON.stringify(doc.payload),encoding:'utf8',timeout:3000,maxBuffer:1024});
if(hash.status!==0) throw Error('fixture hash unavailable');
const ref={run_id:CORE,evidence_id:'EVD-3333333333333333',payload_hash:hash.stdout.trim()};
const row={...doc,evidence_id:ref.evidence_id,payload_hash:ref.payload_hash};
const out=await readStorageForDiagnosis(CORE,ref,{
  readCoreSelection:async()=>structuredClone(core),readEvidence:async()=>structuredClone(row)});
process.stdout.write(JSON.stringify(out)+'\n');
