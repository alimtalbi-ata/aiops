"""Offline equality gate for the owner and Policy E32 read-only receipts.

No network, authorization, action or proof of the OCI installation. Caller
must provide the two original bounded receipts and exact recipe source.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
from policy.e32_readback_probe import read_ready

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def bounded(path, size):
    with open(path,"rb") as f:
        raw=f.read(size+1)
    require(0<len(raw)<=size,"unexpected receipt size")
    return raw

def parse(raw):
    def pairs(xs):
        result={}
        for k,v in xs:
            require(k not in result,"duplicate receipt field")
            result[k]=v
        return result
    x=json.loads(raw,object_pairs_hook=pairs)
    require(type(x) is dict,"invalid receipt shape")
    return x

def model_specs(path):
    raw=bounded(path,16384)
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()=="ddb4975ca1edd9d194044784a8da4f962d8b3393",
            "model attestation source differs from the original pinned blob")
    spec,=[n.value for n in ast.parse(raw).body if isinstance(n,ast.Assign)
           and any(isinstance(t,ast.Name) and t.id=="SPECS" for t in n.targets)]
    return ast.literal_eval(spec)

def gate(owner_raw,policy_raw,source,model_source):
    owner,policy=parse(owner_raw),parse(policy_raw)
    require(owner.get("source_sha")==source and owner.get("result")=="READBACK_WINDOW_CLOSED"
            and owner.get("scope")=="OWNER_READY_NOT_POLICY_VERDICT" and owner.get("cases")==[]
            and owner.get("production_authorized") is False,
            "owner not closed in readback-only scope")
    for field in ("worker_executions","temporal_executions"):
        require(type(owner.get(field)) is int and owner[field]==0,"unexpected owner action")
    require(owner.get("model_mode")=="PINNED_REAL_MODELS"
            and type(owner.get("real_model_invocations")) is int and owner["real_model_invocations"]==2,
            "real model pair not accounted for")
    specs=model_specs(model_source)
    attest=[{"model":name,"manifest_sha256":fingerprint,"expected_digest":fingerprint,
             "full_digest_preconfigured":True,"engine_version":"0.11.4"} for name,fingerprint in specs]
    require(owner.get("model_attestations")==attest and
            all(r["full_digest_preconfigured"] is True for r in owner["model_attestations"]),
            "pinned model identity mismatch")
    ready=read_ready(json.dumps(owner["readback_handoff"],allow_nan=False).encode(),source)
    keys=("run_id","review_id","incident_id","resource","target_id","plan_sha256")
    require(set(policy)==set(keys)|{"classification","evidence_count","max_attempts","action_authorized",
                  "production_authorized","operational_decision","owner_rechecked_after_canonical_read"}
            and all(policy[k]==ready[k] for k in keys)
            and policy["classification"]=="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
            and type(policy["evidence_count"]) is int and policy["evidence_count"]==3
            and type(policy["max_attempts"]) is int and policy["max_attempts"]==0
            and policy["owner_rechecked_after_canonical_read"] is True
            and policy["action_authorized"] is False and policy["production_authorized"] is False
            and policy["operational_decision"]=="DENY","wrong Policy receipt or different run")
    return {"result":"PASS_E32_READBACK_RECEIPT_EQUALITY_ONLY","source_sha":source,
            **{k:ready[k] for k in keys},"owner_report_sha256":sha(owner_raw),
            "policy_report_sha256":sha(policy_raw),"production_authorized":False,
            "action_authorized":False,"installed_runtime_attested":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("owner_report",type=Path)
    parser.add_argument("policy_report",type=Path)
    parser.add_argument("source_sha")
    parser.add_argument("pinned_model_source",type=Path)
    a=parser.parse_args()
    print(json.dumps(gate(bounded(a.owner_report,262144),bounded(a.policy_report,8192),
                          a.source_sha,a.pinned_model_source),sort_keys=True))

if __name__=="__main__":
    main()
