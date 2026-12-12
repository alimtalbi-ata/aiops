"""One installed synthetic Storage incident after private transport admission."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from datetime import datetime,timezone
from runtime_payload import read_regular,require

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
TAR_SHA="f55631210b07ffdc3f0c7f466900d69cdcca1914e4a4a3cf3a2010c9a0349185"
HERE=Path(__file__).resolve().parent
BRANCH="archive/v3-po-storage-persisted-review-20261212"
DONORS={"storage-p2-publish.mjs":"0fd7f05505256427d74380263c53f3bf69ff4f3f","storage-p2b-case.mjs":"4f48fc552056c014843da92bc388bfab0acb93f5"}

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()

def extract_support(root,where):
    raw=read_regular(root/"receiver-inbox/bundle/storage-native-coordinator.tar")
    require(hashlib.sha256(raw).hexdigest()==TAR_SHA,"foreign signed support")
    where.mkdir(mode=0o700,exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        require(all(m.isfile() or m.isdir() for m in t.getmembers()),"unsupported support member")
        t.extractall(where,filter="data")
    js=where/"v3-spike/kit/san-sim"
    for name,pin in DONORS.items():
        data=read_regular(HERE/"storage-incident-donors"/name)
        require(blob(data)==pin,"foreign source donor")
        with (js/name).open("xb") as f:f.write(data)
    with (js/"storage-p2-private-service-ci.mjs").open("xb") as f:
        f.write(read_regular(HERE/"storage-p2-private-service-ci.mjs"))
    return js

def execute(root,state,merged,net,daemon,containers,bom,token,docker,members,trace):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops" and os.getenv("GITHUB_REF_NAME")==BRANCH
            and os.getenv("GITHUB_RUN_ATTEMPT")=="1" and os.getuid()!=0,"disposable LAB only")
    from storage_signed_internal_plan import validate_members
    def confirm():
        require(docker("info","--format","{{.ID}}")==daemon,"foreign daemon")
        validate_members(containers,members())
    confirm()
    trace.phase="STORAGE_SUPPORT"
    support=state/"storage-coordinator"
    js=extract_support(root,support)
    sys.path.insert(0,str(support/"v3-spike/vertical"))
    from test_storage_historical_twin import graph_fixture
    from enterprise_context import Graph,P
    from storage_p2_twin_context import prepare,graph_digest
    from storage_signed_internal_context_loader import private_storage_loader
    raw_graph=graph_fixture()
    expected_graph=graph_digest(Graph(raw_graph))
    # One claim per isolated receiver before any mutation; never retry a partially completed run.
    with (state/"storage-incident-claimed.json").open("x") as f:
        json.dump({"source_sha":SOURCE,"receiver_daemon":daemon,"production_authorized":False},f)
    trace.phase="STORAGE_TWIN_SEED"
    # Exact existing synthetic graph fixture; no caller-provided SQL or graph.
    def literal(s):
        require(type(s) is str and re.fullmatch(r"[A-Za-z0-9-]+",s),"invalid fixture")
        return "'"+s+"'"
    sql=["BEGIN;","DO $$ BEGIN IF EXISTS(SELECT 1 FROM aiops.twin_nodes) OR EXISTS(SELECT 1 FROM aiops.twin_edges) THEN RAISE EXCEPTION 'fixture not empty'; END IF; END $$;"]
    for n in raw_graph["nodes"]:
        sql.append("INSERT INTO aiops.twin_nodes(node_id,type,name,site) VALUES("+",".join(literal(n[k]) for k in ("node_id","type","name","site"))+");")
    for i,e in enumerate(raw_graph["edges"]):
        sql.append("INSERT INTO aiops.twin_edges(edge_id,source_id,target_id,relation_type,confidence) VALUES("+",".join(map(literal,("EDGE-STORAGE-CI-"+str(i),e["source_id"],e["target_id"],e["relation_type"])))+",1);")
    sql.append("COMMIT;")
    subprocess.run(["docker",*merged,"exec","-T","postgres","psql","-X","-q","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops"],input="\n".join(sql),text=True,capture_output=True,timeout=15,check=True)
    confirm()
    image=bom["images"]["enterprise-owner"]["reference"]
    trace.phase="STORAGE_MODELS_READY"
    from storage_signed_review_models import start_models
    model_identity=start_models(docker,net,daemon)
    confirm()
    trace.phase="STORAGE_PUBLICATION"
    out=subprocess.run(["node",str(js/"storage-p2-private-service-ci.mjs"),image,net,str(HERE/"storage_signed_internal_publication_client.py")],
                       input=token,text=True,capture_output=True,timeout=75,check=True)
    require(0<len(out.stdout)<=8192,"invalid publication receipt")
    published=json.loads(out.stdout)
    require(type(published) is dict and set(published)=={"selection","ref"},"foreign publication")
    confirm()
    rid=published["selection"]["run_id"]
    binding={"classification":"RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE",
             "storage_binding":published["selection"],"evidence_ref":published["ref"],
             "reference_root":P+"STORAGE-PAR","topology_sha256":expected_graph}
    trace.phase="STORAGE_CONTEXT"
    client=read_regular(HERE/"storage_signed_internal_context_client.py",65536).decode()
    def read(op,run_id):
        require(run_id==rid,"foreign read Run")
        confirm()
        proc=subprocess.run(["docker","run","--rm","-i","--name","v3-lab-storage-internal-context",
            "--network",net,"--pull","never","--user","1000:1000","--read-only","--cap-drop","ALL",
            "--security-opt","no-new-privileges","--entrypoint","python",image,"-I","-B","-c",client],
            input=json.dumps({"operation":op,"run_id":rid,"token":token}),text=True,capture_output=True,timeout=12,check=True)
        require(0<len(proc.stdout)<=65536,"invalid context response")
        confirm()
        return json.loads(proc.stdout)
    load=private_storage_loader(binding,read,bridge=js/"storage-p2-native-readback.mjs")
    ctx=prepare(*load(),datetime.now(timezone.utc))
    require(ctx["exposure"]["potential_exposure"]["applications"]==[P+"APP-PAY"]
         and ctx["wire"]["candidates"][0]["sample_values"]==[1800]
         and ctx["wire"]["candidates"][0]["threshold"]==301
         and ctx["replication_link_up"] is True and ctx["target_within_rpo"] is False
         and ctx["action_authorized"] is ctx["production_authorized"] is False,"unexpected storage context")
    trace.phase="STORAGE_PG_READBACK"
    tables=("runs","incidents","evidence","run_events","gates","execution_receipts","twin_nodes","twin_edges")
    def query(statement):
        result=docker(*merged,"exec","-T","postgres","psql","-X","-A","-t","-q","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-c","BEGIN READ ONLY; "+statement+"; COMMIT;")
        return result.splitlines()
    counts={table:int(query("SELECT count(*) FROM aiops."+table)[0]) for table in tables}
    require(counts=={"runs":1,"incidents":1,"evidence":1,"run_events":1,"gates":0,"execution_receipts":0,"twin_nodes":len(raw_graph["nodes"]),"twin_edges":len(raw_graph["edges"])},"foreign DB counts")
    require(query("SELECT run_id,status,version FROM aiops.runs")==[rid+"|CREATED|1"],"foreign DB Run")
    ref=published["ref"]
    require(query("SELECT evidence_id,payload_hash FROM aiops.evidence")==[ref["evidence_id"]+"|"+ref["payload_hash"]],"foreign DB Evidence")
    confirm()
    trace.phase="STORAGE_JOIN_RECEIPT"
    report={"classification":"V3_STORAGE_SIGNED_NATIVE_CONTEXT_JOIN_ONLY","result":"PASS","source_sha":SOURCE,
            "receiver_daemon":daemon,"run_id":rid,"incident_id":ctx["incident_id"],"evidence_ref":ref,
            "topology_sha256":ctx["topology_sha256"],"counts":counts,"replication_lag_seconds":1800,
            "rpo_seconds":300,"replication_link_up":True,"target_within_rpo":False,
            "potential_exposure":ctx["exposure"]["potential_exposure"],"root_cause":"UNKNOWN",
            "simulator_fixture_only":True,"model_inference_performed":False,"physical_io_verified":False,
            "action_authorized":False,"production_authorized":False}
    with (root/"storage-native-incident-join-receipt.json").open("x") as f:json.dump(report,f,sort_keys=True)
    trace.phase="STORAGE_PERSISTED_REVIEW"
    from storage_signed_persisted_review import run_review
    from storage_signed_review_models import verify_models
    def confirm_review():
        confirm()
        verify_models(docker,net,daemon,model_identity)
        return True
    result=run_review(state,report,load,daemon,confirm_review)
    with (root/"storage-persisted-review-receipt.json").open("x") as f:json.dump(result,f,sort_keys=True)
    require(result["model_pair_result"]=="PASS","model pair incomplete; journal preserved")

