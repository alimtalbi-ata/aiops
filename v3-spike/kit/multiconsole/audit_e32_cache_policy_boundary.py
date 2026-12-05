"""Read-only E32 historical tuple check; requires the original private ZIP and pinned contracts."""
import copy,hashlib,json,sys,zipfile
from pathlib import Path

def need(ok,message):
    if not ok: raise ValueError(message)

def read_exact(path,blob):
    raw=Path(path).read_bytes()
    need(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==blob,"unexpected source blob")
    return raw

def load_contract(raw,name):
    ns={}
    exec(compile(raw,name,"exec"),ns)
    return ns

def check(archive,old_contract_path,current_contract_path,policy_path):
    original=Path(archive).read_bytes()
    need(hashlib.sha256(original).hexdigest()=="d48094ce9771fbe7490e87794e19da326632d958998064acef60e8a12dc7bce4","wrong historical ZIP")
    old=read_exact(old_contract_path,"1112cd329ff86b983449fcf2046a2a28ac789488")
    cur=read_exact(current_contract_path,"c09a13b7941c2a3a03b7e317b7cbe62ba350e88d")
    p=read_exact(policy_path,"db429c9930a12d90935c4c137dc5469e61f42dd9")
    ns0=load_contract(old,"<historical contract>")
    ns1=load_contract(cur,"<current contract>")
    policy=load_contract(p,"<policy evaluators>")
    d=policy["digest"]
    with zipfile.ZipFile(archive) as z:
        need(z.testzip() is None,"archive CRC")
        report=json.loads(z.read("e32-worker-report.json"))
    need(report["source_sha"]=="5c8541497de3da5adf5c34b598050d1195954957","foreign run source")
    c,= [c for c in report["cases"] if c["incident_type"]=="CACHE_CONNECTION_FAILURE" and c["expected"]=="RECOVERED"]
    h=c["historical_proof"]; r=h["review"]; a=h["admission"]; action=h["action_receipt"]; b=a["record"]["binding"]
    run,= [x["run"] for x in h["snapshots"] if x["phase"]=="original"]
    ev,= [x["evidence"] for x in h["snapshots"] if x["phase"]=="original"]
    expected={(x["evidence_id"],x["payload_hash"]) for x in r["binding"]["bindings"].values()}
    need(len(ev)==len(expected)==3 and d(h)==c["historical_proof_sha256"],"wrong proof identity")
    need({(x["evidence_id"],x["payload_hash"]) for x in ev}==expected,"foreign Evidence binding")
    for e in ev:
        entry=e["payload"]
        need(d(entry)==e["payload_hash"] and entry["run_id"]==run["run_id"] and
             entry["incident_id"]==run["incident_id"] and entry["resource"]=="NODE-CI-ENT-CACHE-PAY","wrong evidence provenance")
    prepared={"classification":"E32_PRIVATE_ADMISSION_INPUT_ONLY","review_id":r["review_id"],
              "run_id":run["run_id"],"incident_id":run["incident_id"],"target_id":r["binding"]["target_id"],
              "binding_sha256":r["binding"]["binding_sha256"],"receipt_sha256":r["receipt_sha256"],
              "observation_sha256":r["binding"]["observation_sha256"],"deadline_monotonic_ns":b["deadline_monotonic_ns"],
              "max_attempts":0,"action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
    args={k:action[k] for k in ns0["FIELDS"]}
    used={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":a["record"]["admission_id"],
          "admission_sha256":a["admission_sha256"],"binding":b,"consumed_at":a["consumed_at"],
          "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
    need(d(a["record"])==a["admission_sha256"] and d(prepared)==b["plan_sha256"] and d(used)==action["policy_readback_sha256"],"admission or plan changed")
    need(d(action)==c["action_sha256"]==c["temporal_history"]["receipt_sha256"]==c["comparison"]["action_receipt_sha256"]
         and c["temporal_history"]["workflow_id"]==run["run_id"] and c["temporal_history"]["activity_attempt"]==1,"Temporal/Verify action binding")
    for ns in (ns0,ns1):
        ns["validate_dependency_result"](action,run,args,used,prepared,c["incident_type"])
        for attr,key,val in ((1,"incident_id","INC-CI-INGEST-"+"d"*32),(4,"target_id","d"*32),(2,"plan_sha256","d"*64)):
            values=[action,run,args,used,prepared,c["incident_type"]]; values[attr]=copy.deepcopy(values[attr]); values[attr][key]=val
            try: ns["validate_dependency_result"](*values)
            except ValueError: pass
            else: raise ValueError("foreign receipt accepted")
        values=copy.deepcopy(used);values["binding"]["lab_action"]["resource"]="NODE-CI-ENT-QUEUE-CRM"
        try: ns["validate_dependency_result"](action,run,args,values,prepared,c["incident_type"])
        except ValueError: pass
        else: raise ValueError("foreign asset accepted")
    def require_independent_loader(_):
        raise ValueError("E32 does not supply an E17 or Capacity trusted loader")
    other={}
    for name in ("evaluate_lab_admission","evaluate_capacity_admission"):
        result=policy[name](r["review_id"],require_independent_loader,enabled=True)
        need(result["decision"]=="ESCALATE" and result["max_attempts"]==0 and result["action_authorized"] is False,"wrong Policy privilege boundary")
        other[name]=result["decision"]
    return {"result":"PASS_HISTORICAL_BINDING_ONLY","run_id":run["run_id"],"incident_id":run["incident_id"],
            "resource":"NODE-CI-ENT-CACHE-PAY","evidence":len(ev),"negative_substitutions":8,
            "other_policy_families":other,"verdict":c["comparison"]["component_verdict"],
            "independent_policy_admission_proved":False,"production_authorized":False}

if __name__=="__main__":
    if len(sys.argv)!=5: raise SystemExit("usage: audit.py archive historical_contract current_contract policy")
    print(json.dumps(check(*sys.argv[1:]),sort_keys=True))
