"""Read-only validation of retained NovaShop ledger artifacts using current E33 validator.
Historical archive only: cannot attest live Core, endpoint identity or execution.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vertical"))
from novashop_ai_review import validate_assessment
from enterprise_context import digest
from model_attestation import SPECS

DB="ai-ledger/enterprise-e2/world.sqlite3"
PINS={
"49029561124":{"source":"c5b20b5ca17ddec85e3ae76af60fea009f885e89",
 DB:"175972b33b4e33e1f77a09bba084b96a3909fc3b568a2417fe84f43cf202afaa",
 "ai-review.json":"4571f6426ed1808162b4b496001382822b196c6dcad9cd78ee93679348669f7e",
 "twin-readback.json":"ae69fc6fdf3243654cfaf82583fb1614064ea844b4bcbf0298d41f7795ae680f"},
"49029914993":{"source":"f066965b930665e7564260e21e09f07c4c247121",
 DB:"a9aa8eff2738d2e7b5a33243e2a8d9f653e9c65d399053a65803ade9c07a7fdb",
 "ai-review.json":"d3ac2b30d2e7a6ac485d3bfd492bd2db992921373e7a3e0ef629954326a16b4e",
 "twin-readback.json":"5c53f6ed1d9d94fea4a86da8683e22c16cd2388ea9707dc85a1bd37d8e0e0082"}}
def require(ok):
    if not ok: raise ValueError("archive ledger binding mismatch")
def audit(root,run):
    pins=PINS[run]
    for name in (DB,"ai-review.json","twin-readback.json"):
        raw=(root/name).read_bytes()
        require(len(raw)<=1048576 and hashlib.sha256(raw).hexdigest()==pins[name])
    report=json.loads((root/"ai-review.json").read_bytes())
    canonical=json.loads((root/"twin-readback.json").read_bytes())
    require(report["source_sha"]==canonical["source_sha"]==pins["source"] and report["readback_sha256"]==digest(canonical))
    require(report["production_authorized"] is False and report["action_authorized"] is False and report["model_digests_unchanged"] is True)
    require([(x["model"],x["manifest_sha256"]) for x in report["models"]]==list(SPECS))
    providers=[{"model":m} for m,_ in SPECS]
    cases={c["run"]["run_id"]:c for c in canonical["cases"]}
    receipts={x["review_id"]:x for x in report["ledger_receipts"]}
    require(len(cases)==len(receipts)==len(report["cases"])==3)
    with sqlite3.connect((root/DB).resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)])
        rows=db.execute("SELECT review_id,run_id,payload,payload_hash FROM ai_novashop_reviews ORDER BY run_id").fetchall()
        attempts=dict(db.execute("SELECT run_id,review_key FROM ai_novashop_attempts").fetchall())
    require(len(rows)==len(attempts)==3 and set(attempts)==set(cases))
    verified=[]
    for review_id,rid,raw,sha in rows:
        rec=json.loads(raw);receipt=receipts[review_id];case=cases[rid]
        require(rec["classification"]=="SYNTHETIC_NOVASHOP_ARCHIVE_LEDGER" and rec["review_id"]==review_id and rec["run_id"]==rid)
        require(digest(rec)==sha==receipt["receipt_sha256"] and rec["review_key"]==attempts[rid])
        assessment=validate_assessment(case,rec["assessment"],providers)
        require(assessment==receipt["assessment"] and assessment in report["cases"])
        require(receipt["receipt_persisted"] is True and receipt["action_authorized"] is False and receipt["production_authorized"] is False)
        # Recomputed hashes alone must not make a foreign Run or modified Evidence valid.
        for key in ("run_id","evidence"):
            tampered=json.loads(json.dumps(assessment))
            tampered[key]="RUN-FFFFFFFFFFFFFFFF" if key=="run_id" else []
            tampered["review_sha256"]=digest({k:v for k,v in tampered.items() if k!="review_sha256"})
            try: validate_assessment(case,tampered,providers)
            except ValueError: pass
            else: raise ValueError("tampered assessment accepted")
        verified.append({"run_id":rid,"review_id":review_id,"receipt_sha256":sha,
                         "prompt_version":assessment["invocations"][0]["prompt_version"],
                         "state":assessment["state"],"invocations":len(assessment["invocations"])})
    return {"classification":"NOVASHOP_RETAINED_LEDGER_VALIDATOR_AUDIT","result":"PASS","archive_run":run,
            "archive_source_sha":pins["source"],"records":verified,"sqlite_integrity":"PASS","mutations_rejected":6,
            "model_calls":0,"live_service_readback":False,"original_provider_endpoint_binding_recomputed":False,
            "action_authorized":False,"production_authorized":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("run",choices=PINS)
    a=p.parse_args();print(json.dumps(audit(a.archive,a.run),indent=2,sort_keys=True))
