"""Read-only projection of an independently pinned completed negative receiver ZIP.

No archive import into Core, live assertion, action, model call or notification.
The caller must review the successful GitHub run and pin its original ZIP digest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

SOURCE="107287a5e85be0cc2aaf7cee838cf4a03210333e"
PRODUCER=48081593202
RECEIVER=48086376530
BOM="sha256:aa601574ae1f086481559ec498b63e0b80a73168ee4dcf713a8df98a04521bc8"
ARCHIVE="sha256:f08be54fff9b8f8e78d4117e9e80f60abfc6755fedfd8186601c8f07e5ad5ff4"
NAMES=("receiver-proof/receipt.json","e32-action-claimed/tuple.json",
       "e32-action-proof/joined-cache-receipt.json","e32-action-proof/canonical-cache-receipt.json",
       "e32-action-proof/core-reconciliation-receipt.json","e32-action-proof/core-terminal-readback.json")

def require(ok, msg):
    if not ok: raise ValueError(msg)

def match(value,pattern):
    return type(value) is str and re.fullmatch(pattern,value) is not None

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def unique(rows):
    out={}
    for k,v in rows:
        require(k not in out,"duplicate JSON key")
        out[k]=v
    return out

def project(path, expected_zip_sha256):
    path=Path(path)
    require(match(expected_zip_sha256,r"sha256:[a-f0-9]{64}") and path.is_file()
            and not path.is_symlink() and 0<path.stat().st_size<=32*1024**2,"reviewed bounded ZIP required")
    raw=path.read_bytes()
    require("sha256:"+hashlib.sha256(raw).hexdigest()==expected_zip_sha256,"foreign archive")
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist()
        require(len(rows)<=100 and len({r.filename for r in rows})==len(rows)
                and sum(r.file_size for r in rows)<=64*1024**2
                and all(n in z.namelist() for n in NAMES),"incomplete or ambiguous proof archive")
        def read(name):
            require(z.getinfo(name).file_size<=524288,"oversized proof")
            return json.loads(z.read(name),object_pairs_hook=unique)
        cold,claim,j,c,r,v=map(read,NAMES)
    require(all(x["source_sha"]==SOURCE and x["production_authorized"] is False
                for x in (cold,claim,j,c,r,v)),"foreign source or authority")
    require(cold["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
            and cold["result"]=="PASS" and cold["images"]==17 and cold["containers"]==13
            and cold["producer_run"]==claim["producer_run"]==PRODUCER
            and cold["bom_sha256"]==BOM and cold["archive_sha256"]==ARCHIVE
            and cold["receiver_daemon"]==claim["receiver_daemon"]
            and cold["producer_daemon"]!=cold["receiver_daemon"]
            and claim["classification"]=="E32_SIGNED_CACHE_RECIPE_CLAIMED"
            and claim["expected_verdict"]=="NOT_RECOVERED"
            and all(cold[k] is False for k in ("product_build","product_source_checkout","business_campaign_executed")),
            "foreign cold installation or claim")
    require(j["classification"]=="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
            and c["classification"]=="E32_CACHE_ORIGINAL_SIGNALS_READBACK_ONLY"
            and r["classification"]=="E32_CORE_RECONCILIATION_RECORDED"
            and v["classification"]=="E32_CORE_TERMINAL_API_READBACK_ONLY","foreign proof types")
    keys=("run_id","incident_id","review_id","target_id","resource","plan_sha256",
          "action_sha256","verify_record_sha256","component_verdict")
    require(all(j[k]==c[k] for k in keys)
            and all(j[k]==r[k]==v[k] for k in ("run_id","incident_id","temporal_run_id","component_verdict"))
            and match(j["run_id"],r"RUN-[A-F0-9]{16}")
            and match(j["temporal_run_id"],r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
            and match(r["canonical_batch_sha256"],r"[a-f0-9]{64}")
            and j["incident_id"]=="INC-CI-INGEST-"+r["canonical_batch_sha256"][:32]
            and j["temporal_history_sha256"]==r["temporal_history_sha256"]
            and j["verify_record_sha256"]==r["verify_record_sha256"]
            and digest(j)==c["joined_receipt_sha256"]==r["joined_receipt_sha256"]==v["joined_receipt_sha256"],
            "foreign run or proof digest")
    # The exported read-only canonical receipt precedes the native batch-bound
    # reread. Reconstruct only the latter's additional batch field for digest comparison.
    require("canonical_batch_sha256" not in c
            and digest(dict(c,canonical_batch_sha256=r["canonical_batch_sha256"]))==r["canonical_receipt_sha256"],
            "native canonical receipt mismatch")
    require(j["component_verdict"]=="NOT_RECOVERED" and j["probe_successes"]=={"baseline":5,"incident":0,"after":0}
            and r["status"]==v["status"]==v["reconcile_stage"]=="BLOCKED"
            and type(r["expected_version"]) is int and r["expected_version"]>=1
            and r["final_version"]==r["expected_version"]+3==v["version"]
            and r["idempotent"] is False and r["reconciliation_only"] is True
            and r["action_authorized"] is False
            and all(x["learn_eligible"] is False for x in (j,c,r,v))
            and c["operational_decision"]=="DENY" and c["post_action_evidence_created"] is False,
            "non-recovery not established")
    signals=c["original_signals"]
    require(set(signals)=={"O001","O002","O003"}
            and all(match(s["payload_hash"],r"[a-f0-9]{64}") for s in signals.values())
            and len({s["evidence_id"] for s in signals.values()})==3
            and sorted(s["evidence_id"] for s in signals.values())==r["original_evidence_ids"]==v["original_evidence_ids"],
            "foreign original evidence")
    return {"classification":"V3_E32_NEGATIVE_HISTORICAL_DEMO_PROJECTION_ONLY",
            "source_sha":SOURCE,"producer_run":PRODUCER,"receiver_run":RECEIVER,
            "archive_sha256":expected_zip_sha256,"historical_only":True,"live_runtime_bound":False,
            "native_import_qualified":False,"production_authorized":False,"learn_eligible":False,
            "raw_receipts_exported":False,"root_cause":"UNKNOWN","model_latency_ms":None,
            "case":{**{k:j[k] for k in keys},"incident_type":c["incident_type"],
                    "temporal_run_id":j["temporal_run_id"],"probe_successes":j["probe_successes"],
                    "core_status":v["status"],"core_version":v["version"],"reconcile_stage":v["reconcile_stage"],
                    "original_signals":signals,"temporal_history_sha256":j["temporal_history_sha256"],
                    "policy_readback_sha256":j["policy_readback_sha256"],"admission_id":j["admission_id"],
                    "operational_decision":"DENY"}}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("archive",type=Path);a.add_argument("output",type=Path)
    a.add_argument("--expected-zip-sha256",required=True)
    x=a.parse_args()
    result=project(x.archive,x.expected_zip_sha256)
    with x.output.open("x") as f: json.dump(result,f,sort_keys=True,indent=2);f.write("\n")

if __name__=="__main__":main()
