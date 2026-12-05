"""Loopback E32 fixture check. Core, Evidence, ledger and guard are local test doubles."""
import contextlib
import ast,copy,hashlib,http.client,json,os,subprocess,sys,threading,types,uuid,zipfile
from pathlib import Path
CHILD='"""Local segmented E32 proof child; only loopback endpoint replacements."""\nimport ast\nimport http.client\nimport json\nimport os\nimport sys\nimport types\nfrom pathlib import Path\nfrom policy.lab_autonomy import digest,matches\n\nreal_connection=http.client.HTTPConnection\nports=json.loads(os.environ["E32_TEST_LOOPBACK_PORTS"])\nroute={"core":810,"evidence":812,"dependency-target":818}\n\ndef local_connection(host,port,**kwargs):\n    if host not in route or port!=route[host] or host not in ports:\n        raise ValueError("foreign test destination")\n    return real_connection("127.0.0.1",ports[host],**kwargs)\n\nmodule=types.ModuleType("policy.lab_authority")\nmodule.__package__="policy"\nmodule.__dict__.update(digest=digest,matches=matches,json=json,os=os,\n    http=types.SimpleNamespace(client=types.SimpleNamespace(HTTPConnection=local_connection)))\ntree=ast.parse(Path("authority_bridge.py").read_text())\nnames={"request_json","e32_cache_readers","checked_dependency_context",\n       "e32_owner_preflight_reader","observed_dependency_readback"}\nfuncs=[v for v in tree.body if getattr(v,"name",None) in names]\nif len(funcs)!=len(names): raise ValueError("missing exact readback functions")\nexec(compile(ast.Module(body=funcs,type_ignores=[]),"authority_bridge.py","exec"),module.__dict__)\nsys.modules[module.__name__]=module\nfrom policy.e32_readback_probe import main\nmain()\n'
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
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import forward
from gate import gate,model_specs
SOURCE="7"*40
CORE_TOKEN="8"*64
@contextlib.contextmanager
def local_readers(read_run,read_ev,rid):
    class Service(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            if self.headers.get("Authorization")!="Bearer "+CORE_TOKEN:
                self.send_error(401);return
            if self.path=="/api/noc/runs/"+rid+"?include_ingestion_scenario=true":
                payload=dict(read_run(rid),data_classification="SYNTHETIC_CANONICAL_RUN",
                             live_remediation_authorized=False,tenant_acl_qualified=False,runtime_authenticated=False)
            elif self.path=="/internal/evidence/e32-cache/"+rid:
                payload=read_ev(rid)
            else:
                self.send_error(404);return
            raw=json.dumps(payload).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(raw)))
            self.end_headers();self.wfile.write(raw)
    with ThreadingHTTPServer(("127.0.0.1",0),Service) as s:
        t=threading.Thread(target=s.serve_forever,args=(.01,),daemon=True);t.start()
        try:yield s.server_address[1]
        finally:s.shutdown();t.join(2)
def enc(x): return json.dumps(x,sort_keys=True).encode()


tree=ast.parse(Path(sys.argv[2]).read_bytes())
funcs=[v for v in tree.body if getattr(v,"name",None) in ("checked_dependency_context","request_json","e32_owner_preflight_reader","observed_dependency_readback")]
ns=dict(__name__="policy.lab_authority",__package__="policy",digest=digest,matches=matches,http=http,json=json,os=os)
exec(compile(ast.Module(body=funcs,type_ignores=[]),"<candidate>","exec"),ns)
check=ns["observed_dependency_readback"]
import contextlib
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
            pre=load(rid_review)["prepared"]
            calls.clear()
            ready=dict(classification="E32_CACHE_READBACK_READY_ONLY",source_sha=SOURCE,review_id=rid_review,
                 run_id=rid,incident_id=inc,resource=resource,target_id=pre["target_id"],plan_sha256=digest(pre),
                 window_seconds=owner.review_timeout(receipt,15),action_authorized=False,production_authorized=False)
            def run_probe(args,**kw):
                need(args==["docker","exec","-i","--user","1000:1000","2"*64,
                           "python","-m","policy.e32_readback_probe"],"unexpected test command")
                return subprocess.run([sys.executable,"-c",CHILD],input=kw["input"],stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,timeout=kw["timeout"],check=True,env=env)
            try:
                with local_readers(read_run,read_ev,rid) as proxy:
                    env=dict(os.environ,AIOPS_V3_E32_POLICY_READBACK="1",V3_DEPENDENCY_POLICY_READBACK_TOKEN=key,
                           AIOPS_INTERNAL_TOKEN=CORE_TOKEN,V3_CLIENT_SOURCE_SHA=SOURCE,
                           E32_TEST_LOOPBACK_PORTS=json.dumps({"core":proxy,"evidence":proxy,"dependency-target":port}))
                    try:
                        proof=forward.forward("2"*64,forward.pick_ready([enc(ready)],SOURCE),run_probe)
                    except subprocess.CalledProcessError:
                        if mode=="persistent": raise
                        raise ValueError("readback rejected by independent child") from None
            except ValueError:
                if mode=="persistent": raise
                need(calls==["owner","core","evidence","core","owner"],"did not reject at final owner boundary")
            else:
                need(mode=="persistent" and proof["classification"]=="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
                     and proof["action_authorized"] is False and proof["max_attempts"]==0,"improper result")
                specs=model_specs("model_attestation.py")
                owner_report=dict(source_sha=SOURCE,result="READBACK_WINDOW_CLOSED",scope="OWNER_READY_NOT_POLICY_VERDICT",
                     cases=[],production_authorized=False,worker_executions=0,temporal_executions=0,
                     model_mode="PINNED_REAL_MODELS",real_model_invocations=2,readback_handoff=ready,
                     model_attestations=[dict(model=name,manifest_sha256=h,expected_digest=h,
                         full_digest_preconfigured=True,engine_version="0.11.4") for name,h in specs])
                g=gate(enc(owner_report),enc(proof),SOURCE,"model_attestation.py")
                need(g["result"]=="PASS_E32_READBACK_RECEIPT_EQUALITY_ONLY" and not g["installed_runtime_attested"],
                     "offline gate wrong scope")
                for first,second in ((ready,proof),(owner_report,ready),
                   (owner_report,dict(proof,run_id="RUN-"+"1"*16))):
                    try:gate(enc(first),enc(second),SOURCE,"model_attestation.py")
                    except ValueError:pass
                    else:raise AssertionError("an incomplete or wrong receipt passed")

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
        "scope":"SEPARATE_LOCAL_POLICY_PROCESS_REAL_OWNER_HTTP_SIMULATED_CORE_EVIDENCE_AND_MODELS","models_called":False,
        "installed_runtime_qualified":False},sort_keys=True))
