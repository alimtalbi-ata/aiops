"""Isolated synthetic Core creation; no execution command."""
import hashlib
import json
import re
from bounded_http_transport import post_core_json
from ingestion_demo import ingest
from core_read import read_run

def create_run(records,port,token):
    result=ingest(records)
    if len(result["incidents"])!=1:
        raise ValueError("One correlated incident required")
    if type(port) is not int or not 1024<=port<=65535 or port in (7770,7777,7790):
        raise ValueError("Invalid lab port")
    if not isinstance(token,str) or not 32<=len(token)<=256 or any(not 33<=ord(c)<=126 for c in token):
        raise ValueError("Invalid token")
    incident=result["incidents"][0]
    digest=hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    external="CI-INGEST-"+digest[:32]
    def post(path,body):
        return post_core_json(port,token,path,body)
    created=post("/api/incidents",{"external_id":external,"title":"Synthetic correlated incident","severity":"P1" if incident["severity"]=="critical" else "P3","source":"v3-synthetic-ingestion","synthetic":True,"payload":{"classification":"SYNTHETIC_INGESTION","batch_sha256":digest}})
    if created.get("incident_id")!="INC-"+external or created.get("synthetic") is not True:
        raise ValueError("Unverified incident")
    run=post("/api/runs",{"incident_id":created["incident_id"],"mode":"DEMO","scenario_id":"CI-INGEST","idempotency_key":"v3-ingest-"+digest})
    verified=read_run(port,token,run.get("run_id"))
    if verified["run"]["incident_id"]!=created["incident_id"] or verified["run"]["mode"]!="DEMO":
        raise ValueError("Unverified run binding")
    return {"core":verified,"correlation":result,"production_authorized":False}

def create_and_persist(records,core_port,token,evidence_port):
    # Match the existing Policy and dynamic context bound before any writes.
    checked=ingest(records)
    if len(checked["incidents"])!=1 or not 1<=len(checked["incidents"][0]["evidence"])<=20:
        raise ValueError("One bounded correlated incident required")
    result=create_run(records,core_port,token)
    return _persist_publication(records,core_port,token,evidence_port,result)


def _persist_publication(records,core_port,token,evidence_port,result):
    """Common publication tail; caller must resolve the canonical Run first."""
    from ingestion_store import persist
    run=result["core"]["run"]
    stored=persist(records,evidence_port,run["run_id"],core_config=(core_port,token))
    result["stored_evidence"]=stored["stored_evidence"]
    observed=read_ingestion_evidence(evidence_port,run,result["correlation"]["incidents"][0],result["stored_evidence"])
    record_ingestion_policy(core_port,token,run,result["stored_evidence"],observed)
    # Keep the existing publication receipt shape stable for collector archives.
    return result


def read_ingestion_evidence(port,run,incident,refs,*,reader=None):
    """Independently read the bounded legacy LAB Evidence corpus; no tenant ACL claim."""
    from bounded_http_transport import get_ingestion_evidence
    from evidence_retrieval import index_references
    rid,iid=run["run_id"],run["incident_id"]
    expected=index_references(refs)
    documents={event["event_id"]:{"run_id":rid,"incident_id":iid,"signal":event,
                                  "correlation_id":incident["id"],"resource":incident["resource"]}
               for event in incident["evidence"]}
    snapshot=(get_ingestion_evidence(port,rid) if reader is None else reader(rid))
    rows=snapshot.get("items")
    if type(rows) is not list or not 1<=len(rows)==len(documents)==len(expected)<=20:
        raise ValueError("Evidence readback count mismatch")
    indexed=index_references(rows)
    if indexed!=expected:
        raise ValueError("Evidence readback reference mismatch")
    seen=set()
    for row in rows:
        doc,prov=row.get("payload"),row.get("provenance")
        if (row.get("source")!="v3-synthetic-ingestion" or type(prov) is not dict
                or prov.get("run_id")!=rid or prov.get("synthetic") is not True or type(doc) is not dict
                or type(doc.get("signal")) is not dict):
            raise ValueError("Evidence readback scope mismatch")
        event_id=doc["signal"].get("event_id")
        if (not isinstance(event_id,str) or event_id in seen or doc!=documents.get(event_id)
                or hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=row["payload_hash"]):
            raise ValueError("Evidence readback content mismatch")
        seen.add(event_id)
    if seen!=set(documents):
        raise ValueError("Evidence readback incomplete")
    return list(indexed.values())


def record_ingestion_policy(port, token, run, refs, observed_refs):
    """Verify independent Evidence readback before requesting a server-owned Policy gate."""
    from bounded_http_transport import post_ingestion_policy
    from evidence_retrieval import index_references
    rid, iid = run["run_id"], run["incident_id"]
    if (run.get("mode") != "DEMO" or not isinstance(iid, str)
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", iid)
            or read_run(port, token, rid)["run"] != run):
        raise ValueError("unverified Policy run")
    indexed = index_references(refs)
    if not indexed or indexed != index_references(observed_refs):
        raise ValueError("Policy Evidence readback mismatch")
    hashes = {eid: ref["payload_hash"] for eid, ref in indexed.items()}
    receipt = post_ingestion_policy(port, token, rid, sorted(hashes))
    record = {k:v for k,v in receipt.items() if k not in ("audit_id","record_sha256")}
    decision = record.get("policy_response")
    request = record.get("policy_request")
    if (set(receipt) != {"classification","run_id","incident_id","gate_id","audit_id",
                         "evidence_sha256","policy_request","policy_response",
                         "hitl_approval_verified","production_authorized","record_sha256"}
            or record.get("classification") != "V3_SYNTHETIC_INGESTION_POLICY_AUDIT"
            or record.get("run_id") != rid or record.get("incident_id") != iid
            or record.get("evidence_sha256") != hashes
            or not all(isinstance(receipt.get(k),str) and re.fullmatch(prefix+r"-[A-F0-9]{16}",receipt[k])
                       for k,prefix in (("gate_id","GATE"),("audit_id","AUD")))
            or type(decision) is not dict or set(decision) != {"state","decision","reason"}
            or decision["state"] != "PASS" or decision["decision"] != "SIMULATE"
            or not isinstance(decision["reason"],str) or not 1 <= len(decision["reason"]) <= 512
            or type(request) is not dict or set(request) != {"mode","command","severity","confidence",
                                                             "evidence_count","critic_validated","redundancy_ok"}
            or request["mode"] != "DEMO" or request["command"] != "OBSERVE"
            or type(request["evidence_count"]) is not int or request["evidence_count"] != len(hashes)
            or type(request["confidence"]) not in (int,float) or request["confidence"] != 0.0
            or request["critic_validated"] is not False or request["redundancy_ok"] is not False
            or record.get("production_authorized") is not False
            or record.get("hitl_approval_verified") is not False
            or hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest()
                != receipt["record_sha256"]):
        raise ValueError("unverified synthetic Policy receipt")
    return receipt
