"""Source-only real model review, canonical gateway/Core, no action or product qualification."""
import importlib.util,json,os,re,sys
from pathlib import Path
from contextlib import contextmanager,ExitStack
import select,socket,socketserver,threading
from n8n_measured_handoff import read_admission
from lab_enterprise_component_proxies import digest,require

@contextmanager
def local_relays(real_models=False):
    # Fixed internal destinations only; no listening on container interface.
    with ExitStack() as stack:
        endpoints=(("core",18110,810),("twin",18111,811),("evidence",18112,812),("policy",18113,813))
        if real_models:
            endpoints+=(("v3-enterprise-a",18114,11434),("v3-enterprise-c",18115,11434))
        # Model calls may be silent during CPU inference; owner and HTTP client
        # still enforce the original freshness and request deadlines.
        for host,local,remote in endpoints:
            def handler(destination,port,idle_timeout):
                class Relay(socketserver.BaseRequestHandler):
                    def handle(self):
                        with socket.create_connection((destination,port),timeout=5) as upstream:
                            self.request.settimeout(5)
                            upstream.settimeout(5)
                            while True:
                                readable,_,_=select.select([self.request,upstream],[],[],idle_timeout)
                                if not readable:return
                                for source in readable:
                                    raw=source.recv(65536)
                                    if not raw:return
                                    (upstream if source is self.request else self.request).sendall(raw)
                return Relay
            server=stack.enter_context(socketserver.ThreadingTCPServer(("127.0.0.1",local),handler(host,remote,55 if host in ("v3-enterprise-a","v3-enterprise-c") else 8)))
            server.daemon_threads=True
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            stack.callback(server.shutdown)
        yield

import tempfile,sqlite3,secrets,stat,hmac
from contextlib import closing
from http.client import HTTPConnection
from ai_invocation_ledger import InvocationLedger
from enterprise_clock import EnterpriseClock
from enterprise_context import Graph
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from n8n_guarded_evidence import N8nEvidenceReadback
from collector_admission_fence import initialize,provision
from authority_restore_guard_candidate import provision_witness
from hitl_demo import DurableApprovalGate
from http_demo import server as gamma_server
from bounded_http_transport import get_json
from enterprise_proxy_archive import ROOTS
import psycopg

def sql_readback(rid,iid,refs):
    # Independent repeatable read of the actual application database.
    with psycopg.connect(host="postgres",dbname="aiops",user="aiops",password=os.environ["V3_DB_PASSWORD"],connect_timeout=5) as db:
        with db.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            cur.execute("select r.run_id,r.incident_id,r.status,r.scenario_id,i.synthetic,i.source from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id where r.run_id=%s",(rid,))
            require(cur.fetchall()==[(rid,iid,"CREATED","N8N-SYNTHETIC-INTAKE",True,"n8n-lab")],"SQL Run")
            cur.execute("select evidence_id,payload_hash,payload,provenance,source from aiops.evidence where provenance->>'run_id'=%s order by evidence_id",(rid,))
            rows=cur.fetchall();expected={v["evidence_id"]:v["payload_hash"] for v in refs.values()}
            require(len(rows)==4 and {r[0]:r[1] for r in rows}==expected,"SQL Evidence references")
            for eid,h,p,prov,source in rows:
                require(digest(p)==h and p["run_id"]==rid and p["incident_id"]==iid
                        and prov=={"run_id":rid,"synthetic":True} and source=="v3-n8n-measured-observation","SQL Evidence scope")
            counts={}
            for name,q in (("execution_receipts","select count(*) from aiops.execution_receipts where run_id=%s"),
                           ("gates","select count(*) from aiops.gates where run_id=%s"),
                           ("nonpending_stages","select count(*) from aiops.run_stage_state where run_id=%s and state<>'PENDING'")):
                cur.execute(q,(rid,));counts[name]=cur.fetchone()[0]
            require(set(counts.values())=={0},"unexpected action state")
    return {"run_id":rid,"incident_id":iid,"core_status":"CREATED","evidence_count":4,
            "evidence_refs":expected,"read_only":True,**counts}

def gamma_read(clock,config,token,rid):
    with gamma_server(core_config=(18110,token,rid),enterprise_clock=clock,n8n_evidence_readback=config) as http:
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        conn=HTTPConnection("127.0.0.1",http.server_port,timeout=10)
        try:
            conn.request("GET","/api/v1/n8n-referral?run_id="+rid)
            response=conn.getresponse();raw=response.read(65537)
            require(response.status==200 and len(raw)<=65536,"GAMMA HTTP dossier unavailable")
            return json.loads(raw)
        finally:
            conn.close();http.shutdown();t.join(2)

@contextmanager
def state_paths(core_token):
    """Default disposable recipe, or explicitly owned empty retained LAB stores.

    Retention is not product installation qualification. Never reopen a failed
    or completed owner store for publication. The deployment holds the original
    guard credential separately; it must not enter the artifact.
    """
    retained=os.getenv("V3_N8N_RETAIN_STATE","0")
    require(retained in ("0","1"),"invalid retention profile")
    if retained=="0":
        with tempfile.TemporaryDirectory(prefix="n8n-integrated-") as directory:
            root=Path(directory)
            yield root,root,secrets.token_hex(32),"INTEGRATED1",False
        return
    require(os.getuid()==1000,"retained LAB owner UID")
    key=os.environ.get("V3_GAMMA_N8N_GUARD_TOKEN","")
    event=os.environ.get("V3_N8N_RETAINED_EVENT_ID","")
    require(re.fullmatch(r"[a-f0-9]{64}",key) and not hmac.compare_digest(key,core_token)
            and re.fullmatch(r"[A-Z0-9]{1,32}",event) and event!="INTEGRATED1",
            "explicit retained LAB identity")
    journal=Path("/state/n8n-journal")
    guard=Path("/state/n8n-guard")
    for root in (journal,guard):
        info=root.lstat()
        require(root.resolve(strict=True)==root and stat.S_ISDIR(info.st_mode)
                and info.st_uid==os.getuid() and not info.st_mode&0o077
                and not any(root.iterdir()),"empty private retained volume required")
    require(not journal.samefile(guard),"separate retained volumes required")
    # Permanent exclusive first-use reservations in both volumes. Partial
    # startup remains quarantined, even when no business Run was admitted.
    for root in (journal,guard):
        fd=os.open(root/"owner.reserved",os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
    for name in ("authority.db","witness.db"):
        fd=os.open(guard/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
    yield journal,guard,key,event,True


def seal_retained_dossier(root,report):
    """Completion marker written only after verified SQL, GAMMA and READY."""
    value={"classification":"V3_N8N_RETAINED_DOSSIER_READY",
           "source_sha":report["source_sha"],"run_id":report["gamma"]["run_id"],
           "dossier_sha256":digest(report["gamma"])}
    path=root/"dossier.ready.json"
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    # If the directory fsync fails, fail closed; operator must inspect original.
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)


def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("AIOPS_N8N_REAL_MODEL_LAB")=="1" and os.getuid()!=0,"disposable CI only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and re.fullmatch(r"[a-f0-9]{64}",token),"CI identity")
    existing_run=os.getenv("V3_N8N_RETAINED_RUN_ID","")
    if existing_run:
        require(os.getenv("V3_N8N_RETAIN_STATE")=="1"
                and re.fullmatch(r"RUN-[A-F0-9]{16}",existing_run),"explicit retained installed Run required")
    else:
        spec=importlib.util.spec_from_file_location("n8n_gateway","/src/integration/n8n/v3/gateway.py")
        gateway=importlib.util.module_from_spec(spec);spec.loader.exec_module(gateway)
    model_names=("qwen2.5:0.5b-instruct","qwen2.5:7b-instruct")
    providers=tuple({"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":model}
                    for port,model in zip((18114,18115),model_names))
    report={"classification":"SOURCE_N8N_INTEGRATED_DIAGNOSIS_REFERRAL_ONLY","source_sha":sha,"result":"INCOMPLETE",
            "installed_distribution_qualified":False,"n8n_cli_executed":False,"chromium_capture":False,
            "independent_restore_domain_attested":False,"production_authorized":False,"action_authorized":False,
            "worker_executions":0,"phase":"GATEWAY"}
    try:
        with state_paths(token) as (root,guard_root,key,event_id,retained),local_relays(real_models=True),ExitStack() as stack:
            report["retained_owner_state"]=retained
            report["phase"]="ADMISSION_TWIN"
            if existing_run:
                # The installed n8n CLI owns admission; never recreate its Run.
                rid=existing_run
                admission=read_admission(18110,token,rid)
                iid=admission["incident_id"]
                require(iid=="INC-N8N-LAB-VCENTER_API_DOWN-"+event_id
                        and admission["family"]=="VCENTER_API_DOWN","foreign retained event")
                report["gateway_receipt"]=None
                report["admission_source"]="EXISTING_CANONICAL_N8N_RUN"
            else:
                raw=json.dumps({"event_id":event_id,"family":"VCENTER_API_DOWN","synthetic":True,"tenant":"synthetic-demo"}).encode()
                receipt=gateway.admit(raw,lambda *args:gateway.core_call(token,*args))
                rid=receipt["run_id"];iid=receipt["incident_id"];report["gateway_receipt"]=receipt
                admission=read_admission(18110,token,rid)
                report["admission_source"]="DIRECT_SOURCE_GATEWAY"
            report["canonical_admission"]=admission
            graph=Graph(get_json(18111,token,"/api/twin/graph"))
            resource=ROOTS[admission["family"]]
            report["twin"]={"resource":resource,"node_count":len(graph.nodes),"edge_count":len(graph.edges),
                            "potential_exposure":graph.synthetic_exposure(resource),"graph_sha256":digest({"nodes":graph.nodes,"edges":sorted(graph.edges)})}
            scope=("synthetic-demo",resource,"COLLECTOR-n8n-proxy")
            authority_path=guard_root/"authority.db";witness_path=guard_root/"witness.db"
            authority=stack.enter_context(closing(sqlite3.connect(authority_path)))
            witness=stack.enter_context(closing(sqlite3.connect(witness_path)))
            initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
            guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,key,0,graph)
            ledger=InvocationLedger(root)
            report["phase"]="REVIEW_AND_EVIDENCE"
            try:
                joined=ledger.execute_n8n_review_with_evidence(18110,token,rid,*providers,guard=guard,evidence_port=18112)
            except Exception:
                try:report["review_journal"]=InvocationLedger.n8n_review_snapshot(ledger.clock,rid)
                except Exception:pass
                report["publication_state"]=InvocationLedger.n8n_evidence_attempt_state(ledger.clock,rid)
                report["witness_state"]=witness.execute("select state from guard").fetchone()[0]
                raise
            report["evidence_journal"]=joined
            report["phase"]="HITL"
            snap=InvocationLedger.n8n_review_snapshot(ledger.clock,rid);report["review_journal"]=snap
            calls=snap["review"]["review_bundle"]["review"]["invocations"]
            require(all(c["model"]==model_names[i] and c["prompt_version"]=="E33_V2" and c["retry_count"]==0 for i,c in enumerate(calls)),"model receipt mismatch")
            referral=DurableApprovalGate(ledger.clock).refer_n8n_review(rid,18110,token,18113,guard=guard,evidence_port=18112)
            report["referral"]=referral
            report["phase"]="GAMMA_READBACK"
            config=N8nEvidenceReadback(authority_path,witness_path,scope,key,0,graph,18112)
            historical=EnterpriseClock.open_historical(root)
            dossier=gamma_read(historical,config,token,rid);report["gamma"]=dossier
            require(dossier["run_id"]==rid and dossier["incident_id"]==iid
                    and dossier["review_state"]==snap["review"]["state"]
                    and dossier["persisted_evidence_count"]==4 and dossier["action_eligible_evidence_count"]==0
                    and dossier["policy_decision"]=="HUMAN_APPROVAL" and dossier["action_authorized"] is False
                    and dossier["referral_sha256"]==referral["referral_sha256"],"GAMMA binding")
            report["phase"]="SQL_READBACK"
            report["sql"]=sql_readback(rid,iid,dossier["evidence_references"])
            require(read_admission(18110,token,rid)==admission,"canonical state changed")
            report["witness_state"]=witness.execute("select state from guard").fetchone()[0]
            require(report["witness_state"]=="READY","publication not committed")
            report["result"]="PASS_INTEGRATED_REAL_MODEL_PAIR" if len(calls)==2 and all(c["status"]=="VALIDATED" for c in calls) else "INCOMPLETE_MODEL_PAIR"
            if retained and report["result"]=="PASS_INTEGRATED_REAL_MODEL_PAIR":
                seal_retained_dossier(root,report)
            report["phase"]="COMPLETE"
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0 if report["result"]=="PASS_INTEGRATED_REAL_MODEL_PAIR" else 1
    except Exception as exc:
        report["result"]="FAIL";report["error_type"]=type(exc).__name__
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

if __name__=="__main__":sys.exit(main())
