"""Deployment-private E34 publisher, using existing Core and Evidence APIs.
No new endpoint, policy grant, Docker action or retry. Hosted disposable LAB only.
"""
from contextlib import closing
from copy import deepcopy
import os
import threading
from core_ingest import create_run
from core_read import read_run
from bounded_http_transport import post_legacy_evidence_json,get_ingestion_evidence
from evidence_retrieval import validated_reference
from novashop_lab import records
from novashop_s3_admission import LiveS3Owner,require
from policy.lab_autonomy import digest

SOURCE="novashop-s3-live-preaction"
ROLES=("BASELINE","FAULT","REFRESH")

class EvidencePublisher:
    def __init__(self,owner,baseline,connect,core_port,token,evidence_port):
        require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted")
        require(type(owner) is LiveS3Owner and callable(connect) and core_port!=evidence_port)
        self.owner=owner;self.baseline=deepcopy(baseline);self.connect=connect
        self.cp=core_port;self.ep=evidence_port;self.token=token
        self.lock=threading.RLock();self.snapshot=None
        with closing(connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS novashop_e34_publication (episode_sha256 TEXT PRIMARY KEY, run_id TEXT UNIQUE, state TEXT NOT NULL, snapshot_sha256 TEXT)")
    def __call__(self,original,fresh):
        with self.lock:
            require(self.snapshot is None and original==self.owner.original() and fresh["target"]==original["target"])
            self.owner.check_confirmation(fresh)
            episode=original["observation_sha256"]
            require(digest(self.baseline["target"])==original["baseline_sha256"])
            # Reserve before the first server write. An interruption is not retried.
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("SELECT 1 FROM novashop_e34_publication WHERE episode_sha256=?",(episode,)).fetchone() is None)
                db.execute("INSERT INTO novashop_e34_publication VALUES(?,NULL,'PENDING',NULL)",(episode,))
            batch=records(original["s3"])
            batch[0]["id"]="novashop-e34-"+episode[:32]
            created=create_run(batch,self.cp,self.token)
            incident,=created["correlation"]["incidents"]
            rid=created["core"]["run"]["run_id"]
            core=read_run(self.cp,self.token,rid,include_ingestion_scenario=True)
            run=core["run"];iid=run["incident_id"]
            require(core["production_authorized"] is False and core["policy"]=="DENY" and run["status"]=="CREATED"
                    and iid=="INC-CI-INGEST-"+digest(incident)[:32])
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("UPDATE novashop_e34_publication SET run_id=? WHERE episode_sha256=? AND state='PENDING' AND run_id IS NULL",(rid,episode)).rowcount==1)
            require(get_ingestion_evidence(self.ep,rid)["items"]==[])
            observations={"BASELINE":deepcopy(self.baseline),"FAULT":deepcopy(original),"REFRESH":deepcopy(fresh)}
            refs=[]
            for role in ROLES:
                self.owner.deadline()
                doc={"run_id":rid,"incident_id":iid,"observation_role":role,"observation":observations[role]}
                external="e34-"+episode[:32]+"-"+role.lower()
                receipt=validated_reference(post_legacy_evidence_json(self.ep,{"source":SOURCE,"external_id":external,
                    "claim":"Synthetic NovaShop S3 preaction measurement","confidence":0.0,
                    "provenance":{"synthetic":True,"run_id":rid},"payload":doc}))
                require(receipt["payload_hash"]==digest(doc))
                refs.append({**receipt,"run_id":rid,"incident_id":iid,"observation_role":role})
            require(len({x["evidence_id"] for x in refs})==3)
            snapshot={"run":run,"evidence":refs,"observations":observations}
            self._read_server(snapshot)
            self.owner.deadline()
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                require(db.execute("UPDATE novashop_e34_publication SET state='COMMITTED',snapshot_sha256=? WHERE episode_sha256=? AND state='PENDING' AND run_id=?",(digest(snapshot),episode,rid)).rowcount==1)
            self.snapshot=deepcopy(snapshot)
            return self.read_exact()
    def _read_server(self,snapshot):
        run=snapshot["run"];rid=run["run_id"];iid=run["incident_id"]
        core=read_run(self.cp,self.token,rid,include_ingestion_scenario=True)
        require(core["run"]==run and core["policy"]=="DENY" and core["production_authorized"] is False)
        rows=get_ingestion_evidence(self.ep,rid)["items"]
        require(type(rows) is list and len(rows)==3 and len({r["evidence_id"] for r in rows})==3)
        by={r["evidence_id"]:r for r in rows}
        for e in snapshot["evidence"]:
            role=e["observation_role"];r=by[e["evidence_id"]]
            expected={"run_id":rid,"incident_id":iid,"observation_role":role,"observation":snapshot["observations"][role]}
            require(r["source"]==SOURCE and r["external_id"]=="e34-"+snapshot["observations"]["FAULT"]["observation_sha256"][:32]+"-"+role.lower()
                    and r["provenance"]=={"synthetic":True,"run_id":rid}
                    and r["payload"]==expected and r["payload_hash"]==e["payload_hash"]==digest(expected))
        return deepcopy(snapshot)
    def read_exact(self):
        with self.lock:
            require(self.snapshot is not None)
            snapshot=deepcopy(self.snapshot)
            with closing(self.connect()) as db:
                row=db.execute("SELECT run_id,state,snapshot_sha256 FROM novashop_e34_publication WHERE episode_sha256=?",
                    (snapshot["observations"]["FAULT"]["observation_sha256"],)).fetchone()
            require(row==(snapshot["run"]["run_id"],"COMMITTED",digest(snapshot)))
            return self._read_server(snapshot)
