"""Read-only, SHA-pinned OCI Learn retrieval against a new canonical live Run.
The prior case is a historical reference, never current Evidence or permission.
"""
from datetime import datetime,timezone
from copy import deepcopy
import hashlib
import sqlite3
from types import SimpleNamespace
from autonomous_resolution_memory import load
from learned_rag_references import references,NOVASHOP
from novashop_retained_learn_audit import audit,OCI_PINS,OCI_CASE,OCI_RUN,OCI_IMAGE
from novashop_s3_admission import require
from policy.lab_autonomy import digest

class RetainedRag:
    def __init__(self,root):
        self.root=root.resolve()
        self.proof=audit(self.root,oci=True)
        require(self.proof["result"]=="PASS" and self.proof["archive_run_id"]==OCI_RUN)
        self._check()
    def _check(self):
        for name,expected in OCI_PINS.items():
            raw=(self.root/name).read_bytes()
            require(len(raw)<=1048576 and hashlib.sha256(raw).hexdigest()==expected)
    def connect(self):
        return sqlite3.connect((self.root/"e34.sqlite3").as_uri()+"?mode=ro&immutable=1",uri=True)
    def lookup(self,snapshot,read_exact):
        self._check()
        require(callable(read_exact) and read_exact()==snapshot)
        run=snapshot["run"];rid=run["run_id"];obs=snapshot["observations"]
        require(run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
                and set(obs)=={"BASELINE","FAULT","REFRESH"}
                and all(o["target"]["image"]==OCI_IMAGE for o in obs.values()))
        refs=snapshot["evidence"]
        require(len(refs)==3 and {e["observation_role"] for e in refs}==set(obs)
                and all(e["run_id"]==rid and e["incident_id"]==run["incident_id"]
                        and e["payload_hash"]==digest({"run_id":rid,"incident_id":run["incident_id"],
                          "observation_role":e["observation_role"],"observation":obs[e["observation_role"]]}) for e in refs))
        clock=SimpleNamespace(connect=self.connect)
        prior=load(clock,OCI_CASE)
        old={e["evidence_id"] for e in prior["original_evidence"]+prior["comparison_evidence"]}
        current={e["evidence_id"] for e in refs}
        require(len(current)==3 and not old&current and rid not in (prior["source_run_id"],prior["comparison_run_id"]))
        cutoff=[{"occurred_at":datetime.fromtimestamp(o["s3"]["observed_at"],timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")} for o in obs.values()]
        found=references(clock,NOVASHOP,[rid],cutoff)
        require(len(found)==1 and found[0]["reference_id"]==OCI_CASE and found[0]["sha256"]==digest(prior)
                and found[0]["observed_evidence"] is False)
        require(prior["outcome"]=="RECOVERED" and prior["measurements"]["s3"]["value"]==1)
        self._check()
        return {"classification":"NOVASHOP_LIVE_RAG_HISTORICAL_REFERENCE","archive_run_id":OCI_RUN,
                "current_run_id":rid,"snapshot_sha256":digest(snapshot),"current_evidence_ids":sorted(current),
                "reference":deepcopy(found[0]),"historical_measurements":{"outcome":"RECOVERED","s3_up_after":1},
                "observed_evidence":False,"action_authorized":False,"production_authorized":False}
