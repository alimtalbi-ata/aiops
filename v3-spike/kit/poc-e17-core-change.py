"""Disposable Core container: persist one authentic product E17 change."""
import hashlib
import json
import os
import re
import sys
import requests

assert os.environ.get("WORKER_URL")=="http://worker:815"
assert os.environ.get("POLICY_URL")=="http://policy:813"
report=json.load(sys.stdin)
assert report["classification"]=="V3_TEMPORAL_E17_LAB_RUNTIME" and report["result"]=="PASS"
rid=report["workflow_id"]
comparison=report["verification"]["comparison_run_id"]
assert all(re.fullmatch(r"RUN-[A-F0-9]{16}",v) for v in (rid,comparison)) and rid!=comparison
url="http://127.0.0.1:810/api/noc/runs/"+rid+"/e17-change"
s=requests.Session()
s.trust_env=False
auth={"Authorization":"Bearer "+os.environ["AIOPS_INTERNAL_TOKEN"]}
body={"comparison_run_id":comparison}
def post(data,headers):
    return s.post(url,json=data,headers=headers,timeout=60,allow_redirects=False)
assert post(body,{}).status_code==401
assert post({"comparison_run_id":rid},auth).status_code==503
assert post({**body,"receipt":report["action_receipt"]},auth).status_code==503
r=post(body,auth)
r.raise_for_status()
change=r.json()
assert change["classification"]=="V3_CORE_VERIFIED_SYNTHETIC_CHANGE"
assert change["worker"]["action_receipt"]==report["action_receipt"]
assert change["worker"]["action_receipt_sha256"]==report["action_receipt_sha256"]
assert change["original_run_id"]==rid and change["comparison_run_id"]==comparison
assert change["operational_decision"]=="DENY" and change["production_authorized"] is False
assert change["executed_on_host"] is False and change["causality_established"] is False
for key in ("original_evidence","comparison_evidence"):
    assert sorted(change[key],key=lambda x:x["evidence_id"])==sorted(report["verification"][key],key=lambda x:x["evidence_id"])
assert change["measurements"]["status"]==report["verification"]["status"]
for key in ("baseline_ms","incident_ms","recovery_ms"):
    assert float(change["measurements"][key])==report["verification"]["measurements"][key]
record={k:v for k,v in change.items() if k not in ("change_id","record_sha256")}
assert hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest()==change["record_sha256"]
assert post(body,auth).json()==change
print(json.dumps(change,sort_keys=True))
