"""One real Core/Evidence/Twin HTTP + PostgreSQL source receipt, no model replay."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import psycopg
from enterprise_context import Graph,P
from lab_context import get
from storage_p2_twin_context import prepare,graph_digest
from storage_p2_native_loader import storage_loader
from test_storage_historical_twin import graph_fixture

ROOT=Path(__file__).resolve().parents[2]
def require(ok):
    if not ok:raise ValueError("unverified_native_storage_join")

def main(report_path):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
        and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
        and os.getenv("GITHUB_REF_NAME")=="archive/v3-po-storage-native-core-20261212"
        and os.getenv("GITHUB_RUN_ATTEMPT")=="1"
        and os.getenv("DATABASE_URL")=="postgresql:///aiops_storage_native_ci"
        and subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==os.getenv("GITHUB_SHA"))
    # Existing minimal Twin fixture, installed in the disposable QA schema only.
    raw=graph_fixture()
    with psycopg.connect(os.environ["DATABASE_URL"]) as c:
        for table in ("runs","incidents","evidence","twin_nodes","twin_edges","gates","execution_receipts"):
            require(c.execute("select count(*) from aiops."+table).fetchone()==(0,))
        for n in raw["nodes"]:
            c.execute("insert into aiops.twin_nodes(node_id,type,name,site) values(%s,%s,%s,%s)",
                      tuple(n[k] for k in ("node_id","type","name","site")))
        for i,e in enumerate(raw["edges"]):
            c.execute("insert into aiops.twin_edges(edge_id,source_id,target_id,relation_type,confidence) values(%s,%s,%s,%s,1)",
                      ("EDGE-STORAGE-CI-"+str(i),e["source_id"],e["target_id"],e["relation_type"]))
    graph=get(18143,"/api/twin/graph")
    require(graph_digest(Graph(graph))==graph_digest(Graph(raw)))
    native=json.loads(subprocess.check_output(["node",str(ROOT/"v3-spike/kit/san-sim/storage-p2-native-service-ci.mjs")],cwd=ROOT,timeout=20))
    binding={"classification":"RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE",
             "storage_binding":native["selection"],"evidence_ref":native["ref"],
             "reference_root":P+"STORAGE-PAR","topology_sha256":graph_digest(Graph(graph))}
    load=storage_loader(18141,os.environ["AIOPS_INTERNAL_TOKEN"],18142,18143,binding,
                        bridge=ROOT/"v3-spike/kit/san-sim/storage-p2-native-readback.mjs")
    context=prepare(*load(),datetime.now(timezone.utc))
    require(context["exposure"]["potential_exposure"]["applications"]==[P+"APP-PAY"]
         and context["wire"]["candidates"][0]["sample_values"]==[1800]
         and context["wire"]["candidates"][0]["threshold"]==301
         and context["replication_link_up"] is True and context["target_within_rpo"] is False
         and context["action_authorized"] is False and context["production_authorized"] is False)
    with psycopg.connect(os.environ["DATABASE_URL"]) as c:
        c.execute("SET TRANSACTION READ ONLY")
        counts={t:c.execute("select count(*) from aiops."+t).fetchone()[0] for t in
                ("runs","incidents","evidence","run_events","gates","execution_receipts")}
        require(counts=={"runs":1,"incidents":1,"evidence":1,"run_events":1,"gates":0,"execution_receipts":0})
        require(c.execute("select run_id,status,version from aiops.runs").fetchone()==(context["run_id"],"CREATED",1))
        require(c.execute("select evidence_id,payload_hash from aiops.evidence").fetchone()==
                (native["ref"]["evidence_id"],native["ref"]["payload_hash"]))
    report={"classification":"V3_STORAGE_NATIVE_SOURCE_SERVICES_ONLY","result":"PASS",
        "source_sha":os.getenv("GITHUB_SHA"),"run_id":context["run_id"],"incident_id":context["incident_id"],
        "evidence_ref":native["ref"],"topology_sha256":context["topology_sha256"],
        "counts":counts,"replication_lag_seconds":1800,"rpo_seconds":300,
        "potential_exposure":context["exposure"]["potential_exposure"],
        "core_service_exercised":True,"evidence_service_exercised":True,"twin_service_exercised":True,
        "simulator_fixture_only":True,"model_inference_performed":False,"signed_oci_qualified":False,
        "action_authorized":False,"production_authorized":False}
    Path(report_path).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    main(sys.argv[1])
