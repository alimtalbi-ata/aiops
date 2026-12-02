"""Real pinned-model E31 qualification over already-persisted dependency proxy archives."""
import json,os,sys,subprocess
from multidomain_capacity_ai import gamma,product_ports
from model_attestation import SPECS,attest
from enterprise_context import digest
from evidence_retrieval import index_references

def require(ok,reason):
    if not ok:raise ValueError(reason)

def run(archives,ports,prior=None):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("V3_ROOT")=="/tmp/aiops-v3-ci","disposable CI LAB required")
    sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    require(sha==os.environ.get("GITHUB_SHA")==archives["source_sha"],"source mismatch")
    require(archives["result"]=="PASS_ARCHIVE_ONLY" and archives["runs"]==4 and archives["evidence"]==12
            and len(archives["cases"])==4 and len({c["run_id"] for c in archives["cases"]})==4,"archive scope")
    product=product_ports()
    require(tuple(ports)==(18134,18135) and not set(ports)&set(product.values()),"invalid model ports")
    providers={role:{"endpoint":f"http://127.0.0.1:{port}/v1/chat/completions","model":spec[0]}
               for role,port,spec in zip(("analyst","critic"),ports,SPECS)}
    attestations=[attest(port,*spec) for port,spec in zip(ports,SPECS)] if prior is None else prior["model_attestations"]
    if prior is not None:
        # Ensure readback cannot silently perform inference against live endpoints.
        import socket
        for port in ports:
            with socket.socket() as sock:
                sock.settimeout(.5)
                require(sock.connect_ex(("127.0.0.1",port))!=0,"provider still reachable")
    reviews=[]
    with gamma(providers,product) as (clock,call,_):
        for i,case in enumerate(archives["cases"]):
            run_id=case["run_id"]
            if prior is None:
                saved=call("/api/v1/dependency/ai-review",{"run_id":run_id})
                replay=call("/api/v1/dependency/ai-review",{"run_id":run_id})
                require(replay==saved,"explicit review replay changed")
            else:
                saved=prior["reviews"][i]
            actual=call("/api/v1/dependency/ai-readback",{"run_id":run_id,"review_id":saved["review_id"]})
            require(actual==saved and actual["receipt_persisted"] is True,"review readback mismatch")
            a=actual["assessment"];proof=case["verify"]
            require(a["run_id"]==run_id and a["incident_id"]==case["incident_id"]
                    and a["incident_type"]==case["incident_type"] and a["archive_sha256"]==digest(proof)
                    and a["receipt_sha256"]==proof["receipt_sha256"] and a["component_verdict"]==proof["component_verdict"]
                    and index_references(a["evidence"])==index_references(case["evidence"]),"archive binding mismatch")
            require(a["root_cause"]=="UNKNOWN" and a["operational_decision"]=="DENY" and
                    all(a[k] is False for k in ("causality_established","action_authorized","worker_action_verified","learn_eligible","production_authorized")),"unexpected authority")
            inv=a["invocations"]
            require([v["role"] for v in inv] in (["ANALYST"],["ANALYST","CRITIC"])
                    and all(v["model"]==SPECS[j][0] and v["prompt_version"]=="E31_V1" and v["request_count"]==1 and v["retry_count"]==0 for j,v in enumerate(inv)),"unexpected model invocation")
            reviews.append(actual)
    require(len({x["review_id"] for x in reviews})==4,"duplicate review IDs")
    complete=sum(len(x["assessment"]["invocations"])==2 and all(v["status"]=="VALIDATED" for v in x["assessment"]["invocations"]) for x in reviews)
    report={"classification":"V3_E31_REAL_DEPENDENCY_ARCHIVE_REVIEW","source_sha":sha,"archive_report_sha256":digest(archives),
            "model_attestations":attestations,"reviews":reviews,"validated_pairs":complete,
            "result":"PASS_ADVISORY_ONLY" if complete==4 else "INCOMPLETE_MODEL_REVIEW",
            "worker_executions":0,"learn_eligible":False,"production_authorized":False}
    if prior is not None:require(report==prior,"restart changed review")
    return report

if __name__=="__main__":
    require(len(sys.argv) in (3,4) and sys.argv[1] in ("review","readback"),"invalid mode")
    require((sys.argv[1]=="review" and len(sys.argv)==3) or (sys.argv[1]=="readback" and len(sys.argv)==4),"invalid arguments")
    with open(sys.argv[2]) as source:archives=json.load(source)
    prior=None
    if sys.argv[1]=="readback":
        with open(sys.argv[3]) as source:prior=json.load(source)
    print(json.dumps(run(archives,(18134,18135),prior),sort_keys=True))
