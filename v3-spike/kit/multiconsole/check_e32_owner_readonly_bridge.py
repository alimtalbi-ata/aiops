"""Loopback E32 fixture check. Core, Evidence, ledger and guard are local test doubles."""
import ast,copy,hashlib,http.client,json,os,sys,types,uuid,zipfile
from pathlib import Path
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from lab_service_dependency_fixtures import DependencyFixture
from policy.lab_autonomy import digest,matches
def need(ok,msg):
    if not ok: raise ValueError(msg)
if len(sys.argv)!=3:
    raise SystemExit("usage: check.py exact_historical_zip combined_authority_py")
archive=Path(sys.argv[1])
need(hashlib.sha256(archive.read_bytes()).hexdigest()=="d48094ce9771fbe7490e87794e19da326632d958998064acef60e8a12dc7bce4","foreign history")
with zipfile.ZipFile(archive) as z:
    cases=json.loads(z.read("e32-worker-report.json"))["cases"]
template,= [c["historical_proof"]["review"] for c in cases if c["incident_type"]=="CACHE_CONNECTION_FAILURE" and c["expected"]=="RECOVERED"]
class Guard:
    def verify_committed(self,r,read):
        need(read(r["binding"]["run_id"])["run"]["incident_id"]==r["binding"]["incident_id"],"local guard mismatch")
guard_module=types.ModuleType("dependency_guarded_publication")
guard_module.GuardedReviewPublisher=Guard
sys.modules[guard_module.__name__]=guard_module
from dependency_policy_preflight import guarded_readback_bundle
journal=types.ModuleType("dependency_admission_journal")
journal.DependencyAdmissionJournal=type("UnusedJournal",(),{})
worker=types.ModuleType("worker")
wire=types.ModuleType("worker.v3_dependency_transport")
def no_action(*args,**kwargs): raise AssertionError("action called in read-only test")
wire.validate_dependency_args=no_action
sys.modules.update({"dependency_admission_journal":journal,"worker":worker,"worker.v3_dependency_transport":wire})
from owner_bridge import dependency_owner_server

tree=ast.parse(Path(sys.argv[2]).read_bytes())
funcs=[v for v in tree.body if getattr(v,"name",None) in ("checked_dependency_context","request_json","e32_owner_preflight_reader","observed_dependency_readback")]
ns=dict(__name__="policy.lab_authority",__package__="policy",digest=digest,matches=matches,http=http,json=json,os=os)
exec(compile(ast.Module(body=funcs,type_ignores=[]),"<candidate>","exec"),ns)
check=ns["observed_dependency_readback"]
from contextlib import contextmanager
@contextmanager
def http_connection(port):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
    try:yield c
    finally:c.close()
def once(mode):
    with DependencyFixture("CACHE_CONNECTION_FAILURE") as target:
        owner=PreactionOwner(target)
        target.inject()
        receipt=owner.observe()
        body=receipt["observation"]; live=owner.read_for_review(receipt)
        need(body["baseline"]["successes"]==5 and body["incident"]["successes"]==0,"unexpected local fault")
        rid="RUN-"+uuid.uuid4().hex[:16].upper()
        inc="INC-CI-INGEST-"+uuid.uuid4().hex
        resource=body["resource"]; r=copy.deepcopy(template); a=r["assessment"]; b=r["binding"]
        a.update(resource=resource,target_id=target.target_id,observation_sha256=receipt["observation_sha256"])
        ev=[]; refs={}
        for i,(tag,samples) in enumerate((("baseline",body["baseline"]),("incident",body["incident"]),("fresh",live["fresh_probe"])),1):
            evidence_id="EVD-"+uuid.uuid4().hex[:16].upper()
            sig={"source":"event:lab-dependency-preaction-review" if tag=="fresh" else "event:lab-dependency-preaction",
                 "enterprise":{"asset_id":resource,"message":json.dumps({"phase":tag,"measured_successes":samples["successes"]})}}
            payload=dict(run_id=rid,incident_id=inc,resource=resource,signal=sig)
            ev.append(dict(evidence_id=evidence_id,source="v3-synthetic-ingestion",provenance={"synthetic":True,"run_id":rid},
                           payload_hash=digest(payload),payload=payload))
            refs[f"O00{i}"]={"evidence_id":evidence_id,"payload_hash":ev[-1]["payload_hash"]}
        a["review_sha256"]=digest({k:v for k,v in a.items() if k!="review_sha256"})
        rid_review="PAI-"+digest([rid,a["review_sha256"]])[:32]
        b.update(run_id=rid,incident_id=inc,target_id=target.target_id,observation_sha256=receipt["observation_sha256"],
            review_sha256=a["review_sha256"],bindings=refs)
        b["binding_sha256"]=digest({k:v for k,v in b.items() if k!="binding_sha256"})
        r["review_id"]=rid_review
        r["receipt_sha256"]=digest([rid,b["binding_sha256"]])
        run=dict(run_id=rid,incident_id=inc,mode="DEMO",scenario_id="CI-INGEST",status="CREATED")
        calls=[]
        class Ledger:
            def read_preaction(self,review_key,read_context,run_key):
                need((review_key,run_key)==(rid_review,rid),"foreign local lookup")
                return copy.deepcopy(r)
        def read_run(key):
            need(key==rid,"foreign local Core Run")
            calls.append("core"); return {"run":dict(run)}
        def read_ev(key):
            need(key==rid,"foreign local Evidence Run")
            calls.append("evidence")
            if mode=="fault_disappeared":
                with target.server.state_lock:
                    target.server.failed=False  # harness perturbation, never restore()
                need(target.probe()["successes"]==5,"disappearance not measured")
            if mode=="expired":
                owner._fault_ns-=MAX_AGE_NS+1 # simulate clock ageing in the test only
            if mode=="target_replaced":
                target.target_id=uuid.uuid4().hex
            return {"items":copy.deepcopy(ev)}
        def load(key):
            calls.append("owner")
            return guarded_readback_bundle(Ledger(),owner,receipt,key,rid,lambda k: {"run":dict(run)},
                                           publication_guard=Guard(),enabled=True)
        key="9"*64
        with dependency_owner_server(None,action_token=None,read_token=key,enabled=lambda:True,
                                     preflight_loader=load,review_id=rid_review) as port:
            def transport(host,requested,path,credential):
                need((host,requested)==("dependency-target",818),"foreign configured owner")
                return ns["request_json"]("127.0.0.1",port,path,credential)
            remote=ns["e32_owner_preflight_reader"](env={"V3_DEPENDENCY_POLICY_READBACK_TOKEN":key,
                "AIOPS_V3_E32_POLICY_READBACK":"1"},transport=transport)
            try:
                proof=check(rid_review,remote,readers=(read_run,read_ev))
            except ValueError:
                if mode=="persistent": raise
                need(calls==["owner","core","evidence","core","owner"],"did not reject at final owner boundary")
            else:
                need(mode=="persistent" and proof["classification"]=="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
                     and proof["action_authorized"] is False and proof["max_attempts"]==0,"improper result")
            with http_connection(port) as conn:
                path="/internal/dependency/preflight/"+rid_review
                for meth,p,auth,status in (
                    ("GET",path,None,401),("GET",path,"7"*64,401),
                    ("GET",path+"?other=true",key,404),("POST","/internal/dependency/restore",key,405),
                    ("GET","/internal/dependency/plan/LAB-"+"a"*32,key,404)):
                    conn.request(meth,p,headers={"Authorization":"Bearer "+auth} if auth else {})
                    resp=conn.getresponse(); resp.read()
                    need(resp.status==status,"route or credential escaped boundary")
        need(target.attempts==0,"unexpected remediation")
        return {"case":mode,"baseline_successes":5,"fault_successes":0,"attempts":target.attempts,
                "after_read_successes":5 if mode=="fault_disappeared" else None,
                "result":"READBACK_ONLY" if mode=="persistent" else "REJECTED"}
if __name__=="__main__":
    print(json.dumps({"result":"PASS","cases":[once(v) for v in
        ("persistent","fault_disappeared","expired","target_replaced")],
        "scope":"REAL_LOOPBACK_OWNER_HTTP_AND_FIXTURE_LOCAL_RECONSTRUCTED_BINDING","models_called":False,
        "installed_runtime_qualified":False},sort_keys=True))
