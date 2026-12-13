"""NovaShop private Verify journal: measured recovery, not a causal verdict.
Deployment-owned readers only; a historical receipt does not renew authority.
No action, retry, Learn or public API. This module does not publish Evidence.
"""
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
import json
import time
from policy.lab_autonomy import digest,matches
from novashop_s3_admission import NovaShopAdmissionJournal,require
from novashop_s3_effect import read_effect
from worker.v3_novashop_transport import validate_state,validate_target

KEYS={"products/1/image.png","products/1/description.txt","products/1/demo.mp4"}
EVENTS={"workflow_execution_started","activity_task_scheduled","activity_task_started",
        "activity_task_completed","workflow_execution_completed"}

def media_index(rows):
    require(type(rows) is list and len(rows)==3 and {m["key"] for m in rows}==KEYS)
    require(all(type(m["status"]) is int and matches(m["sha256"],r"[a-f0-9]{64}")
                and type(m["bytes"]) is int and m["bytes"]>=0 for m in rows))
    return {m["key"]:m for m in rows}

def baseline_valid(b,*,expected_oci_image=None):
    require(type(b) is dict and set(b)=={"target","media","persistent_witness","order","observed_at_ns"})
    validate_target(b["target"],1,expected_oci_image=expected_oci_image)
    require(all(m["status"]==200 and m["bytes"]>0 for m in media_index(b["media"]).values()))
    w=b["persistent_witness"];o=b["order"]
    require(matches(w["key"],r"products/1/e34-[a-f0-9]{32}\.txt") and w["status"]==200
            and matches(w["sha256"],r"[a-f0-9]{64}") and type(w["bytes"]) is int and w["bytes"]>0)
    require(isinstance(o["id"],str) and bool(o["id"]) and type(o["total_cents"]) is int and o["total_cents"]>0 and o["replayed"] is False)
    require(type(b["observed_at_ns"]) is int and b["observed_at_ns"]>0)
    return b

def history_valid(h,rid,receipt):
    require(type(h) is dict and set(h)=={"classification","workflow_id","activity_attempt","maximum_attempts",
            "history_event_count","history_sha256","event_ids","result","production_authorized"}
            and h["classification"]=="NOVASHOP_TEMPORAL_SERVER_HISTORY" and h["workflow_id"]==rid
            and type(h["activity_attempt"]) is int and type(h["maximum_attempts"]) is int
            and h["activity_attempt"]==h["maximum_attempts"]==1 and h["production_authorized"] is False
            and matches(h["history_sha256"],r"[a-f0-9]{64}") and type(h["history_event_count"]) is int
            and 5<=h["history_event_count"]<=100 and h["result"]==receipt)
    ids=h["event_ids"]
    require(type(ids) is dict and set(ids)==EVENTS and all(type(i) is int and i>0 for i in ids.values())
            and list(ids[n] for n in ("workflow_execution_started","activity_task_scheduled","activity_task_started",
                "activity_task_completed","workflow_execution_completed"))==sorted(set(ids.values())))

class VerifyJournal:
    def __init__(self,connect,*,expected_oci_image=None):
        require(callable(connect));self.connect=connect
        self._expected_oci_image=expected_oci_image
        with closing(connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS novashop_verify_baseline (baseline_sha256 TEXT PRIMARY KEY,payload TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS novashop_verify_records (admission_id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL)")
    def capture_baseline(self,read_baseline):
        require(callable(read_baseline))
        b=baseline_valid(deepcopy(read_baseline()),expected_oci_image=self._expected_oci_image)
        require(0<=time.time_ns()-b["observed_at_ns"]<=10_000_000_000)
        sha=digest(b)
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO novashop_verify_baseline VALUES(?,?)",(sha,json.dumps(b,sort_keys=True,separators=(",",":"))))
        return sha
    def _baseline(self,sha):
        require(matches(sha,r"[a-f0-9]{64}"))
        with closing(self.connect()) as db:
            row=db.execute("SELECT payload FROM novashop_verify_baseline WHERE baseline_sha256=?",(sha,)).fetchone()
        require(row is not None)
        b=baseline_valid(json.loads(row[0]),expected_oci_image=self._expected_oci_image);require(digest(b)==sha)
        return b
    def verify(self,journal,admission_id,baseline_sha256,*,read_original,read_history,measure,operator_cleanup):
        require(type(journal) is NovaShopAdmissionJournal and operator_cleanup is False
                and all(callable(f) for f in (read_original,read_history,measure)))
        require(journal._owner.expected_oci_image==self._expected_oci_image)
        b=self._baseline(baseline_sha256)
        state=journal.read(admission_id);receipt=read_effect(journal,admission_id)
        original=deepcopy(read_original());run=original["run"];binding=receipt["binding"]
        args={k:receipt[k] for k in ("admission_id","admission_sha256","review_id","plan_sha256")}
        require(validate_state(state,run,args,consumed=True,expected_oci_image=self._expected_oci_image)==binding and binding["observation_sha256"]==original["observations"]["FAULT"]["observation_sha256"]
                and digest(original["evidence"])==binding["context_sha256"]
                and original["observations"]["BASELINE"]["target"]==b["target"]
                and original["observations"]["FAULT"]["baseline_sha256"]==digest(b["target"]))
        done=datetime.fromisoformat(receipt["completed_at"])
        require(done.utcoffset()==timezone.utc.utcoffset(None))
        done_ns=int(done.timestamp()*1e9)
        require(b["observed_at_ns"]<done_ns)
        history=deepcopy(read_history());history_valid(history,run["run_id"],receipt)
        measured_start=time.time_ns()
        require(measured_start>=done_ns)
        after=deepcopy(measure())
        measured_end=time.time_ns()
        require(type(after) is dict and set(after)=={"target","s3","media","persistent_witness","order_replay","catalog","observed_at_ns"}
                and type(after["observed_at_ns"]) is int and measured_start<=after["observed_at_ns"]<=measured_end
                and 0<=after["observed_at_ns"]-done_ns<=180_000_000_000)
        validate_target(after["target"],1,expected_oci_image=self._expected_oci_image)
        require(after["target"]==receipt["after_target"])
        from novashop_lab import SCENARIOS
        s=after["s3"];family,target,_,_,op,threshold,unit,_=SCENARIOS["NOVASHOP_S3_DOWN"]
        require(s["scenario_id"]=="NOVASHOP_S3_DOWN" and s["incident_type"]==family and s["resource"]=="novashop-"+target
                and s["comparison"]==op and s["threshold"]==threshold and s["unit"]==unit
                and s["classification"]=="PROMETHEUS_LAB_OBSERVATION" and s["production_authorized"] is False
                and type(s["value"]) in (int,float) and s["value"] in (0,1)
                and s["triggered"] is (s["value"]==0)
                and type(s["observed_at"]) is int and type(s["oldest_sample_at"]) in (int,float)
                and 0<=after["observed_at_ns"]/1e9-s["observed_at"]<=10
                and 0<=s["observed_at"]-s["oldest_sample_at"]<=20 and s["oldest_sample_at"]>=done.timestamp())
        bm,am=media_index(b["media"]),media_index(after["media"])
        w=after["persistent_witness"];r=after["order_replay"];c=after["catalog"]
        require(w["key"]==b["persistent_witness"]["key"] and type(w["status"]) is int
                and matches(w["sha256"],r"[a-f0-9]{64}") and type(w["bytes"]) is int
                and type(r["status"]) is int and type(c["status"]) is int)
        checks={"s3_available":s["value"]==1,
                "three_media_intact":all(am[k]["status"]==200 and (am[k]["sha256"],am[k]["bytes"])==(bm[k]["sha256"],bm[k]["bytes"]) for k in KEYS),
                "witness_intact":w["status"]==200 and (w["sha256"],w["bytes"])==(b["persistent_witness"]["sha256"],b["persistent_witness"]["bytes"]),
                "order_replayed":r["status"]==200 and r["body"].get("replayed") is True
                    and (r["body"].get("id"),r["body"].get("total_cents"))==(b["order"]["id"],b["order"]["total_cents"]),
                "catalog_available":c["status"]==200 and type(c["body"]) is list and any(x.get("id")==1 for x in c["body"])}
        # No caller-supplied verdict. Refuse observed changes in canonical sources.
        require(journal.read(admission_id)==state and read_effect(journal,admission_id)==receipt
                and read_original()==original and read_history()==history)
        record={"classification":"NOVASHOP_S3_PRIVATE_VERIFY","admission_id":admission_id,
                "run_id":run["run_id"],"incident_id":run["incident_id"],"baseline_sha256":baseline_sha256,
                "action_receipt_sha256":digest(receipt),"history_sha256":history["history_sha256"],
                "original_evidence":original["evidence"],"measurements":after,"checks":checks,
                "status":"RECOVERED" if all(checks.values()) else "NOT_RECOVERED",
                "operator_cleanup_performed":False,"causality_established":False,
                "production_authorized":False,"learn_eligible":False,"operational_decision":"DENY"}
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO novashop_verify_records VALUES(?,?,?)",(admission_id,json.dumps(record,sort_keys=True,separators=(",",":")),digest(record)))
        return self.read(admission_id,journal)
    def read(self,admission_id,journal):
        require(journal._owner.expected_oci_image==self._expected_oci_image)
        with closing(self.connect()) as db:
            row=db.execute("SELECT payload,payload_hash FROM novashop_verify_records WHERE admission_id=?",(admission_id,)).fetchone()
        require(row is not None)
        record=json.loads(row[0]);require(digest(record)==row[1] and record["admission_id"]==admission_id
                    and record["action_receipt_sha256"]==digest(read_effect(journal,admission_id))
                    and record["production_authorized"] is False and record["learn_eligible"] is False)
        self._baseline(record["baseline_sha256"])
        return record
