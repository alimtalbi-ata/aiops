"""Verify the exact durable synthetic E17 change on every restore snapshot."""
import hashlib
import json
import re
from datetime import datetime


def verify(query,expected):
    cid=expected["change_id"]
    if not isinstance(cid,str) or not re.fullmatch(r"CHG-[a-f0-9]{32}",cid):
        raise ValueError("invalid simulated change identity")
    rows=json.loads(query("SELECT coalesce(jsonb_agg(to_jsonb(c)),'[]')::text FROM aiops.changes c WHERE change_id='"+cid+"';"))
    if len(rows)!=1:
        raise ValueError("missing exact simulated change")
    row=rows[0]
    payload={k:v for k,v in expected.items() if k!="change_id"}
    receipt=payload["worker"]["action_receipt"]
    body={k:v for k,v in payload.items() if k!="record_sha256"}
    def digest(obj):
        return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if (payload["classification"]!="V3_CORE_VERIFIED_SYNTHETIC_CHANGE"
            or payload["record_sha256"]!=digest(body)
            or payload["worker"]["action_receipt_sha256"]!=digest(receipt)
            or not re.fullmatch(r"ACT-[a-f0-9]{32}",receipt["receipt_id"])
            or cid!="CHG-"+hashlib.sha256(("V3-E17:"+receipt["receipt_id"]).encode()).hexdigest()[:32]
            or row["change_id"]!=cid
            or datetime.fromisoformat(row["completed_at"])!=datetime.fromisoformat(receipt["completed_at"].replace("Z","+00:00"))
            or payload["operational_decision"]!="DENY" or payload["causality_established"] is not False):
        raise ValueError("unverified simulated change receipt")
    if (row["payload"]!=payload or row["external_id"]!=payload["worker"]["action_receipt"]["receipt_id"]
            or row["state"]!="COMPLETED" or row["synthetic"] is not True or row["started_at"] is not None
            or row["actor"]!="internal-e17-simulation" or row["affected_nodes"]!=["NODE-CI-ROOT"]
            or payload["production_authorized"] is not False or payload["executed_on_host"] is not False):
        raise ValueError("synthetic change restore mismatch")
    return {"result":"PASS","change_id":cid,"record_sha256":payload["record_sha256"],
            "row_sha256":hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
            "production_authorized":False}
