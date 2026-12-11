"""Check native same-Run Core/PostgreSQL readback on an isolated signed LAB base.
Fixture setup is not diagnosis or remediation. No Policy, Worker or Temporal calls.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from common_oci_cold_receiver import COLD, E32_READBACK_BRANCH, IDENTITY, base_identity, require_disposable
from e17_base_lifecycle import operate
from e17_lab_status import docker, status
from e32_native_receiver_reconcile import read_core_view, bounded_failure_readback
from runtime_payload import read_regular, require

PROJECT="v3-lab-e32-readback-1b71a834"
RID="RUN-1B71A83400002201"
INC="INC-E32-READBACK-FIXTURE-ONLY"
COUNTS="""SELECT json_build_array((SELECT count(*) FROM aiops.runs),
           (SELECT count(*) FROM aiops.execution_receipts),
           (SELECT count(*) FROM aiops.gates),
           (SELECT count(*) FROM aiops.run_events));"""
SEED="""BEGIN;
INSERT INTO aiops.incidents(incident_id,title,severity,state,opened_at,source,synthetic,payload)
 VALUES ('INC-E32-READBACK-FIXTURE-ONLY','Readback fixture, no remediation','P1','OPEN',now(),
         'v3-synthetic-ingestion',true,'{"fixture":"E32_READBACK_ONLY"}');
INSERT INTO aiops.runs(run_id,incident_id,mode,scenario_id,status,version,idempotency_key)
 VALUES ('RUN-1B71A83400002201','INC-E32-READBACK-FIXTURE-ONLY','DEMO','CI-INGEST','CREATED',1,
         'e32-readback-only-1b71a834');
COMMIT;"""
SELECT="""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object('readonly',current_setting('transaction_read_only'),
        'source_status',status,'version',version,'incident_id',incident_id)
 FROM aiops.runs WHERE run_id='RUN-1B71A83400002201';
COMMIT;"""

def run(pins,digest):
    require_disposable(E32_READBACK_BRANCH)
    source,p=base_identity(pins,digest)
    root=COLD.ROOT
    require(os.getenv("V3_ROOT")==str(root),"unexpected receiver root")
    cold=json.loads(read_regular(root/"full-receiver-proof"/"receipt.json",65536))
    daemon=docker("info","--format","{{.ID}}")
    require(cold["source_sha"]==source and cold["producer_run"]==IDENTITY[1]
            and cold["receiver_daemon"]==daemon!=p.producer_daemon
            and cold["archive_sha256"]==p.archive_sha and cold["bom_sha256"]==p.bom_sha
            and cold["result"]=="PASS" and cold["application_containers_started"]==0
            and cold["images"]==cold["restored_manifests"]==24 and cold["signature_verified"] is True
            and cold["sbom_verified"] is True and cold["production_authorized"] is False
            and docker("info","--format","{{.DockerRootDir}}")==str(root/"docker-data"),
            "foreign cold restore")
    opts=(pins,digest)
    def base():
        r=status(root,PROJECT,common_pins=opts)
        require(r["base_ready"] is True and r["source_sha"]==source and len(r["services"])==9,"signed base not ready")
        return {name:x["id"] for name,x in r["services"].items()}
    operate(SimpleNamespace(operation="install",receiver=root,project=PROJECT),common_pins=opts)
    ids=base()
    identity=SimpleNamespace(containers=(("core",ids["core"]),))
    def sql(text):
        result=subprocess.run(["docker","exec","-i",ids["postgres"],"psql","-X","-qAt",
                               "-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops"],
                               input=text.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=True)
        require(len(result.stdout)<=4096,"unexpected SQL output")
        return result.stdout
    require(json.loads(sql(COUNTS))==[0,0,0,0],"not a fresh LAB")
    sql(SEED)    # One explicit setup row in a disposable database; never claim it was ingested or remediated.
    before=json.loads(sql(COUNTS))
    require(before==[1,0,0,0],"unexpected fixture state")
    actual=bounded_failure_readback(read_core_view(identity,RID),RID,INC)
    pg=json.loads(sql(SELECT))
    require(actual=={"result":"OBSERVED","core_status":"CREATED","version":1,"reconciled_events":0}
            and pg=={"readonly":"on","source_status":"CREATED","version":1,"incident_id":INC},
            "native API / PostgreSQL disagree")
    try:
        # The existing helper must not accept a projection from another Run.
        bounded_failure_readback(read_core_view(identity,RID),"RUN-1B71A83400002202",INC)
    except ValueError:
        pass
    else:
        raise ValueError("foreign Run accepted")
    after=json.loads(sql(COUNTS))
    require(before==after and ids==base() and docker("info","--format","{{.ID}}")==daemon,
            "readback changed state or runtime")
    receipt={"classification":"V3_COMMON_E32_NATIVE_READBACK_FIXTURE_ONLY","result":"PASS",
             "source_sha":source,"producer_run":IDENTITY[1],"receiver_daemon":daemon,
             "archive_sha256":p.archive_sha,"bom_sha256":p.bom_sha,"run_id":RID,
             "fixture_seeded_in_disposable_database":True,"api_readback":actual,
             "postgres_read_only":True,"counts_before":before,"counts_after":after,
             "foreign_run_rejected":True,"policy_grants":0,"worker_submissions":0,
             "terminal_core_qualification":False,"temporal_execution_verified":False,
             "production_authorized":False}
    with (root/"e32-native-readback-fixture-receipt.json").open("x") as f:
        json.dump(receipt,f,sort_keys=True,indent=2);f.write("\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("digest")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    run(a.pins,a.digest)
