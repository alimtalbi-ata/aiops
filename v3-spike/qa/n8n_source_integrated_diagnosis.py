"""Source-only real model review, canonical gateway/Core, no action or product qualification."""
import importlib.util,json,os,re,sys
from pathlib import Path
from contextlib import contextmanager,ExitStack
import select,socket,socketserver,threading
from n8n_measured_handoff import read_admission,open_owned_proxy
from lab_enterprise_component_proxies import digest,require,count
from worker.v3_e17_activity import read_json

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

import tempfile,sqlite3,secrets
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

def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("AIOPS_N8N_REAL_MODEL_LAB")=="1" and os.getuid()!=0,"disposable CI only")
    sha=os.environ["V3_CLIENT_SOURCE_SHA"];token=os.environ["V3_LAB_TOKEN"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha) and re.fullmatch(r"[a-f0-9]{64}",token),"CI identity")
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
        existing_run=os.environ.get("V3_N8N_EXISTING_RUN")
        if existing_run is not None:
            require(re.fullmatch(r"RUN-[A-F0-9]{16}",existing_run),"invalid existing Run identity")
            # Read the canonical existing Run; never create or retry intake in this mode.
            with local_relays():
                existing=read_admission(18110,token,existing_run)
            require(existing["family"]=="VCENTER_API_DOWN"
                    and existing["incident_id"]=="INC-N8N-LAB-VCENTER_API_DOWN-DEMO1",
                    "unexpected native n8n scenario")
            rid=existing_run;iid=existing["incident_id"]
            report["intake_mode"]="EXISTING_CANONICAL_NATIVE_SCENARIO"
            report["existing_admission"]=existing
        else:
            raw=json.dumps({"event_id":"INTEGRATED1","family":"VCENTER_API_DOWN","synthetic":True,"tenant":"synthetic-demo"}).encode()
            receipt=gateway.admit(raw,lambda *args:gateway.core_call(token,*args))
            rid=receipt["run_id"];iid=receipt["incident_id"];report["gateway_receipt"]=receipt
            report["intake_mode"]="DIRECT_GATEWAY_SOURCE_RECIPE"
        with tempfile.TemporaryDirectory(prefix="n8n-integrated-") as directory,local_relays(real_models=True),ExitStack() as stack:
            root=Path(directory);report["phase"]="ADMISSION_TWIN"
            admission=read_admission(18110,token,rid);report["canonical_admission"]=admission
            if existing_run is not None:require(admission==existing,"existing admission changed")
            graph=Graph(get_json(18111,token,"/api/twin/graph"))
            resource=ROOTS[admission["family"]]
            report["twin"]={"resource":resource,"node_count":len(graph.nodes),"edge_count":len(graph.edges),
                            "potential_exposure":graph.synthetic_exposure(resource),"graph_sha256":digest({"nodes":graph.nodes,"edges":sorted(graph.edges)})}
            scope=("synthetic-demo",resource,"COLLECTOR-n8n-proxy")
            key=secrets.token_hex(32)
            authority_path=root/"authority.db";witness_path=root/"witness.db"
            authority=stack.enter_context(closing(sqlite3.connect(authority_path)))
            witness=stack.enter_context(closing(sqlite3.connect(witness_path)))
            initialize(authority);provision(authority,scope,key);provision_witness(authority,witness)
            guard=GuardedEnterpriseProxyPublisher(authority,witness,scope,key,0,graph)
            ledger=InvocationLedger(root)
            report["phase"]="REVIEW_AND_EVIDENCE"
            try:
                owned=stack.enter_context(open_owned_proxy(18110,token,rid))
                owner,observation,_=owned
                joined=ledger.execute_n8n_review_with_evidence(18110,token,rid,*providers,guard=guard,evidence_port=18112,owned=owned)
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
            report["phase"]="OWNER_CONTINUITY"
            # This is a new physical reading, not an extension of the diagnostic lease.
            # No action, no restored state, and no new authority is produced.
            target=owner._target
            require(target.state=="FAULT" and target.target_id==observation["observation"]["target_id"]
                    ==snap["review"]["observation"]["observation"]["target_id"],"foreign or closed target")
            current=target.probe()
            require(count(current,"UNAVAILABLE")==0 and target.state=="FAULT","target no longer faulty")
            report["owner_continuity"]={"classification":"SAME_LOCAL_PROXY_READ_ONLY",
                "target_id":target.target_id,"run_id":rid,"measurement":current,
                "successes":0,"lease_renewed":False,"action_authorized":False,
                "production_authorized":False}
            report["phase"]="SQL_READBACK"
            report["sql"]=sql_readback(rid,iid,dossier["evidence_references"])
            require(read_admission(18110,token,rid)==admission,"canonical state changed")
            report["witness_state"]=witness.execute("select state from guard").fetchone()[0]
            require(report["witness_state"]=="READY","publication not committed")
            report["result"]="PASS_INTEGRATED_REAL_MODEL_PAIR" if len(calls)==2 and all(c["status"]=="VALIDATED" for c in calls) else "INCOMPLETE_MODEL_PAIR"
            report["phase"]="COMPLETE"
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0 if report["result"]=="PASS_INTEGRATED_REAL_MODEL_PAIR" else 1
    except Exception as exc:
        report["result"]="FAIL";report["error_type"]=type(exc).__name__
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

if __name__=="__main__":sys.exit(main())
