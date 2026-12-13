"""Publish a verified NovaShop recovery comparison without changing the E34 source corpus.
Private disposable LAB only; no action permission, Learn or assertion of causality.
The original three observations remain immutable. A comparison is not a new live fault.
"""
from contextlib import closing
from datetime import datetime,timezone
from copy import deepcopy
import json
import os
from core_ingest import create_run
from core_read import read_run
from ingestion_demo import ingest
from bounded_http_transport import get_ingestion_evidence,post_legacy_evidence_json
from evidence_retrieval import validated_reference
from novashop_s3_verify import VerifyJournal
from novashop_s3_admission import NovaShopAdmissionJournal,require
from policy.lab_autonomy import digest,matches

SOURCE="novashop-s3-verify-comparison"
def comparison_signal(record):
    require(record["classification"]=="NOVASHOP_S3_PRIVATE_VERIFY"
            and record["status"] in ("RECOVERED","NOT_RECOVERED")
            and record["production_authorized"] is False and record["learn_eligible"] is False
            and record["operator_cleanup_performed"] is False)
    sha=digest(record)
    stamp=datetime.fromtimestamp(record["measurements"]["observed_at_ns"]/1e9,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    message=json.dumps({"verify_sha256":sha,"original_run":record["run_id"],"verdict":record["status"]},sort_keys=True,separators=(",",":"))
    require(len(message)<=256)
    return [{"id":"nova-verify-"+sha[:32],"kind":"event","source":SOURCE,"resource":"novashop-s3",
             "tenant":"synthetic-demo","synthetic":True,"severity":"warning",
             "enterprise":{"asset_id":"NODE-CI-ENT-NOVASHOP-S3","occurred_at":stamp,"message":message}}]

class ComparisonPublisher:
    def __init__(self,verify,journal,connect,core_port,token,evidence_port,read_original):
        require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
                and type(verify) is VerifyJournal and type(journal) is NovaShopAdmissionJournal
                and callable(connect) and callable(read_original) and core_port!=evidence_port)
        self.verify=verify;self.journal=journal;self.connect=connect;self.cp=core_port;self.ep=evidence_port
        self.token=token;self.read_original=read_original
        with closing(connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS novashop_verify_publication (admission_id TEXT PRIMARY KEY,verify_sha256 TEXT NOT NULL,comparison_run_id TEXT UNIQUE,payload TEXT,payload_hash TEXT)")
    def _record(self,aid):
        v=self.verify.read(aid,self.journal);original=deepcopy(self.read_original())
        require(original["run"]["run_id"]==v["run_id"] and original["run"]["incident_id"]==v["incident_id"]
                and original["evidence"]==v["original_evidence"])
        return v
    def publish(self,aid):
        v=self._record(aid);sha=digest(v);batch=comparison_signal(v)
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("SELECT 1 FROM novashop_verify_publication WHERE admission_id=?",(aid,)).fetchone() is None)
            db.execute("INSERT INTO novashop_verify_publication VALUES(?,?,NULL,NULL,NULL)",(aid,sha))
        created=create_run(batch,self.cp,self.token)
        rid=created["core"]["run"]["run_id"];incident,=ingest(batch)["incidents"]
        core=read_run(self.cp,self.token,rid,include_ingestion_scenario=True);run=core["run"]
        require(rid!=v["run_id"] and run["incident_id"]!=v["incident_id"]
                and run["incident_id"]=="INC-CI-INGEST-"+digest(incident)[:32]
                and run["status"]=="CREATED" and core["policy"]=="DENY" and core["production_authorized"] is False)
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("UPDATE novashop_verify_publication SET comparison_run_id=? WHERE admission_id=? AND comparison_run_id IS NULL",(rid,aid)).rowcount==1)
        require(get_ingestion_evidence(self.ep,rid)["items"]==[])
        payload={"classification":"NOVASHOP_VERIFY_COMPARISON_ONLY","run_id":rid,"incident_id":run["incident_id"],
                 "original_run_id":v["run_id"],"verify_sha256":sha,"verification":v,"production_authorized":False}
        body={"source":SOURCE,"external_id":"verify-"+sha[:32],"claim":"Measured NovaShop recovery comparison, not live fault",
              "confidence":0.0,"provenance":{"synthetic":True,"run_id":rid},"payload":payload}
        ref=validated_reference(post_legacy_evidence_json(self.ep,body))
        require(matches(ref["evidence_id"],r"EVD-[A-F0-9]{16}") and ref["payload_hash"]==digest(payload)
                and ref["evidence_id"] not in {e["evidence_id"] for e in v["original_evidence"]})
        result={"classification":"NOVASHOP_VERIFY_EVIDENCE_COMPARISON","original_run_id":v["run_id"],
                "comparison_run":run,"evidence":ref,"verify_sha256":sha,"status":v["status"],
                "action_authorized":False,"production_authorized":False,"learn_eligible":False}
        self._check(result,v)
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("UPDATE novashop_verify_publication SET payload=?,payload_hash=? WHERE admission_id=? AND payload IS NULL",
                (json.dumps(result,sort_keys=True,separators=(",",":")),digest(result),aid)).rowcount==1)
        return self.read(aid)
    def _check(self,result,v):
        run=result["comparison_run"];rid=run["run_id"];sha=digest(v)
        require(result["verify_sha256"]==sha and result["original_run_id"]==v["run_id"] and result["status"]==v["status"]
                and rid!=v["run_id"] and run["incident_id"]!=v["incident_id"]
                and all(result[k] is False for k in ("action_authorized","production_authorized","learn_eligible")))
        core=read_run(self.cp,self.token,rid,include_ingestion_scenario=True)
        require(core["run"]==run and core["policy"]=="DENY" and core["production_authorized"] is False)
        rows=get_ingestion_evidence(self.ep,rid)["items"];require(type(rows) is list and len(rows)==1)
        row=rows[0];payload={"classification":"NOVASHOP_VERIFY_COMPARISON_ONLY","run_id":rid,"incident_id":run["incident_id"],
                 "original_run_id":v["run_id"],"verify_sha256":sha,"verification":v,"production_authorized":False}
        require(validated_reference(row)==result["evidence"] and row["payload_hash"]==digest(payload)
                and row["payload"]==payload and row["source"]==SOURCE and row["external_id"]=="verify-"+sha[:32]
                and row["provenance"]=={"synthetic":True,"run_id":rid} and self._record(v["admission_id"])==v)
    def read(self,aid):
        v=self._record(aid)
        with closing(self.connect()) as db:
            row=db.execute("SELECT verify_sha256,comparison_run_id,payload,payload_hash FROM novashop_verify_publication WHERE admission_id=?",(aid,)).fetchone()
        require(row is not None and row[2] is not None and row[0]==digest(v))
        result=json.loads(row[2]);require(digest(result)==row[3] and result["comparison_run"]["run_id"]==row[1])
        self._check(result,v)
        return result
