"""Verify the exact durable synthetic E17 change on every restore snapshot."""
import hashlib
import json
import re


def verify(query,expected):
    cid=expected["change_id"]
    assert re.fullmatch(r"CHG-[a-f0-9]{32}",cid)
    rows=json.loads(query("SELECT coalesce(jsonb_agg(to_jsonb(c)),'[]')::text FROM aiops.changes c WHERE change_id='"+cid+"';"))
    if len(rows)!=1:
        raise ValueError("missing exact simulated change")
    row=rows[0]
    payload={k:v for k,v in expected.items() if k!="change_id"}
    if (row["payload"]!=payload or row["external_id"]!=payload["worker"]["action_receipt"]["receipt_id"]
            or row["state"]!="COMPLETED" or row["synthetic"] is not True or row["started_at"] is not None
            or row["actor"]!="internal-e17-simulation" or row["affected_nodes"]!=["NODE-CI-ROOT"]
            or payload["production_authorized"] is not False or payload["executed_on_host"] is not False):
        raise ValueError("synthetic change restore mismatch")
    return {"result":"PASS","change_id":cid,"record_sha256":payload["record_sha256"],
            "row_sha256":hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
            "production_authorized":False}
