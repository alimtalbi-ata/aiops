// Disposable signed-kit QA runner. The Python receiver verifies container identity.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync,writeFileSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { fixture,SIM } from './storage-p2b-case.mjs';
import { publishStorageEvidence } from './storage-p2-publish.mjs';

const BRANCH='archive/v3-oci-common-storage-joined-20261212';
const BOOT=`
import json,sys,types
from pathlib import Path
w=json.loads(sys.stdin.buffer.read(262145))
for name,source in w["modules"]:
    m=types.ModuleType(name)
    sys.modules[name]=m
    exec(compile(source,name,"exec"),m.__dict__)
print(json.dumps(sys.modules[w["entry"]].serve(w["envelope"]),allow_nan=False))
`;
const AUDIT=`
import hashlib,json
from shared.db import db
def serve(ref):
    with db() as c:
        c.execute("SET TRANSACTION READ ONLY")
        counts={t:c.execute("select count(*) from aiops."+t).fetchone()[0]
                for t in ("runs","incidents","run_events","evidence","gates","execution_receipts")}
        if not ref:
            return dict(counts=counts)
        rid,eid=ref["run_id"],ref["evidence_id"]
        run=c.execute("select incident_id,status,version from aiops.runs where run_id=%s",(rid,)).fetchone()
        events=c.execute("select event_type from aiops.run_events where run_id=%s order by sequence",(rid,)).fetchall()
        entries=c.execute("select evidence_id,payload,payload_hash from aiops.evidence where provenance->>'run_id'=%s",(rid,)).fetchall()
        sim_count=c.execute("select count(*) from aiops.evidence where provenance->>'run_id'=%s",(ref["sim_run_id"],)).fetchone()[0]
        if len(entries)!=1 or entries[0][0]!=eid or run is None:
            raise ValueError("foreign audit selection")
        _,payload,mark=entries[0]
        calc=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        if mark!=calc or payload["run_id"]!=rid or payload["sim_run_id"]!=ref["sim_run_id"]:
            raise ValueError("invalid audit identity")
        return dict(counts=counts,incident_id=run[0],status=run[1],version=run[2],
                    events=[r[0] for r in events],payload_hash=mark,sim_count=sim_count)
`;
const slurp=name=>readFileSync(new URL(name,import.meta.url),'utf8');
const evidenceMod=['storage_p2b_installed_probe',slurp('./storage_p2b_installed_probe.py')];
const coreModules=[evidenceMod,['core.v3_storage_lab_run_source',slurp('./storage-core-run-source.pinned.py')],
  ['storage_p2b_core_probe',slurp('./storage_p2b_core_probe.py')]];

function invoke(cid,modules,entry,envelope) {
  const input=JSON.stringify({modules,entry,envelope});
  assert.ok(Buffer.byteLength(input)<=262144);
  const c=spawnSync('docker',['exec','-i',cid,'python','-O','-B','-c',BOOT],{
    input,encoding:'utf8',timeout:12000,maxBuffer:160000,
  });
  // Do not write captured container stderr or source/credentials to CI logs.
  if(c.status!==0) throw Error('storage_private_'+entry+'_failed');
  const response=JSON.parse(c.stdout);
  assert.ok(response && typeof response==='object' && !Array.isArray(response));
  return response;
}

export async function runJoined(callCore,callEvidence,audit) {
  const before=await audit({});
  assert.deepEqual(before.counts,{runs:0,incidents:0,run_events:0,evidence:0,gates:0,execution_receipts:0});
  const {x,core}=fixture('replication-link','restore');
  x.evidence_request.observed_at=new Date().toISOString();
  const {scenario_id,sim_run_id,simulator_instance,revision,profile,target,input_sha256}=core;
  const selected=await callCore({op:'admit',nonce:randomBytes(16).toString('hex'),
    binding:{scenario_id,sim_run_id,simulator_instance,revision,profile,target,input_sha256}});
  const rid=selected.run_id;
  assert.notEqual(rid,SIM);
  assert.match(rid,/^RUN-[A-F0-9]{16}$/);
  let appends=0,readbacks=0;
  const ports={
    readCoreSelection:run_id=>callCore({op:'read',run_id}),
    appendEvidence:document=>{appends++;return callEvidence({op:'append',run_id:rid,document});},
    readEvidence:evidence_id=>{readbacks++;return callEvidence({op:'read',run_id:rid,evidence_id});},
  };
  await assert.rejects(publishStorageEvidence(x,rid,ports,()=>Date.parse(x.evidence_request.observed_at)+60001),/stale_or_future/);
  assert.equal(appends,0);
  const first=await publishStorageEvidence(x,rid,ports);
  const again=await publishStorageEvidence(x,rid,ports);
  assert.equal(first.deduplicated,false);
  assert.equal(again.deduplicated,true);
  assert.deepEqual(first.evidence_ref,again.evidence_ref);
  assert.equal(first.model_observations.signals.replication_link_up,true);
  assert.equal(first.model_observations.signals.target_within_rpo,false);
  const after=await audit({...first.evidence_ref,sim_run_id:SIM});
  assert.deepEqual(after.counts,{runs:1,incidents:1,run_events:1,evidence:1,gates:0,execution_receipts:0});
  assert.deepEqual(after.events,['RUN_CREATED']);
  assert.equal(after.status,'CREATED');
  assert.equal(after.version,1);
  assert.equal(after.incident_id,selected.incident_id);
  assert.equal(after.payload_hash,first.evidence_ref.payload_hash);
  assert.equal(after.sim_count,0);
  assert.equal(appends,2);
  assert.equal(readbacks,2);
  return {classification:'V3_COMMON_SIGNED_STORAGE_P2B_LAB_ONLY',evidence:first.evidence_ref,
    incident_id:selected.incident_id,appends,readbacks,after,link_up:true,within_rpo:false,
    remediation_executed:false,historical_run_replayed:false,production_authorized:false};
}

async function main() {
  assert.equal(process.env.GITHUB_ACTIONS,'true');
  assert.equal(process.env.RUNNER_ENVIRONMENT,'github-hosted');
  assert.equal(process.env.GITHUB_REPOSITORY,'alimtalbi-ata/aiops');
  assert.equal(process.env.GITHUB_REF_NAME,BRANCH);
  assert.equal(process.env.GITHUB_RUN_ATTEMPT,'1');
  const [core,evidence,out]=process.argv.slice(2);
  assert.equal(process.argv.length,5);
  assert.match(core,/^[0-9a-f]{64}$/);
  assert.match(evidence,/^[0-9a-f]{64}$/);
  assert.notEqual(core,evidence);
  assert.equal(out,'/tmp/aiops-v3-rootless-ci/storage-p2b-joined-result.json');
  const result=await runJoined(
    env=>invoke(core,coreModules,'storage_p2b_core_probe',env),
    env=>invoke(evidence,[evidenceMod],'storage_p2b_installed_probe',env),
    env=>invoke(core,[['storage_p2b_audit',AUDIT]],'storage_p2b_audit',env));
  writeFileSync(out,JSON.stringify(result)+'\n',{flag:'wx',mode:0o600});
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  main().catch(x=>{console.error(x?.code==='ERR_ASSERTION'?'storage_joined_assertion_failed':(x?.message?.startsWith('storage_private_')?x.message:'storage_joined_failed'));process.exitCode=2;});
