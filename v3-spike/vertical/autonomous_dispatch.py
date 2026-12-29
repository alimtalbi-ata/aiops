"""Durable admission to the autonomous incident processing pipeline.

A trusted local owner must supply canonical Core/Evidence readers and the
bound disposable target. No execution privilege, no polling of arbitrary
CREATED runs, no retry after an ambiguous interruption.
"""
import json
import re
import math
from contextlib import closing
from datetime import datetime
from statistics import median
from enterprise_context import digest
from evidence_retrieval import index_references
from hitl_demo import DurableApprovalGate
from rca_preview import measured_recovery_comparison

# Read-only projection contract; GAMMA need not import product Worker.
CAPACITY_HISTORY_SCOPES={
    "CPU_SATURATION":("STOP_LAB_CPU_LOAD","NODE-CI-ENT-LINUX-PAR","LAB_BOUNDED_PROCESS_PROXY"),
    "DISK_CAPACITY":("REMOVE_LAB_FIXTURE_FILES","NODE-CI-ENT-STORAGE-PAR","LAB_LOGICAL_QUOTA"),
    "DB_CONNECTION_SATURATION":("RELEASE_LAB_CONNECTIONS","NODE-CI-ENT-DB-PAY","LAB_SIMULATED_POOL"),
}

def require(ok):
    if not ok:raise ValueError("unverified autonomous dispatch")

def snapshot(read_context,rid,resource):
    require(isinstance(rid,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
    core,c=read_context(rid)
    run=core["run"]
    require(core["production_authorized"] is False and run["mode"]=="DEMO" and run["status"]=="CREATED"
        and run["run_id"]==rid and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])
        and c["classification"]=="SYNTHETIC_LAB_CONTEXT" and c["run_id"]==rid and c["root"]==resource
        and c["production_authorized"] is False and c["policy"]=="DENY")
    rows=c["verified_signals"]
    refs=index_references(c["evidence"])
    require(0<len(refs)<20 and len(rows)==len(refs) and index_references(rows)==refs)
    measurements={}
    times=[]
    for row in rows:
        signal=row["signal"]
        ent=signal["enterprise"]
        at=datetime.strptime(ent["occurred_at"],"%Y-%m-%dT%H:%M:%SZ")
        times.append(at)
        if "observation" not in signal:continue
        obs=signal["observation"]
        m=ent["measurement"]
        require(obs["metric"]=="latency_ms" and obs["phase"] not in measurements
            and ent["asset_id"]=="NODE-CI-ENT-ASSET-PAR" and ent["application_id"]=="NODE-CI-ENT-APP-PAY"
            and m["classification"]=="MEASURED_SYNTHETIC_LAB" and m["method"]=="HTTP_MONOTONIC_MEDIAN_5"
            and len(m["samples_ms"])==5 and all(type(x) in (float,int) and math.isfinite(x) and 0<x<=2000 for x in m["samples_ms"])
            and obs["value"]==round(median(m["samples_ms"]),3))
        measurements[obs["phase"]]=(obs["value"],at)
    return run,refs,measurements,times

class Dispatch:
    def __init__(self,clock):
        self.clock=clock
    def claim(self,read_context,service_run,app_run,target):
        require(service_run!=app_run)
        a,ar,am,at=snapshot(read_context,service_run,"NODE-CI-ROOT")
        b,br,bm,bt=snapshot(read_context,app_run,"NODE-CI-ENT-APP-PAY")
        require(a["incident_id"]!=b["incident_id"] and not set(ar)&set(br)
            and set(am)=={"baseline","incident"} and set(bm)=={"incident"}
            and len(ar)==4 and len(br)==1)
        baseline,before=am["baseline"]
        fault,during=am["incident"]
        app,after=bm["incident"]
        require(0<baseline<=40 and fault>2*baseline and app>2*baseline
            and before<during and max(at)<after and 0<(after-during).total_seconds()<=240)
        scope=DurableApprovalGate.action_scope(target["lab_action"])
        require(target["run_id"]==service_run and target["incident_id"]==a["incident_id"] and target["mode"]=="DEMO"
            and scope["resource"]=="NODE-CI-ROOT" and index_references(target["evidence"])==ar)
        data={"classification":"SYNTHETIC_MEASURED_AUTONOMY_TRIGGER","run_id":service_run,"application_run_id":app_run,
              "incident_id":a["incident_id"],"target":scope,"context_sha256":DurableApprovalGate.binding(a["incident_id"],service_run,list(ar.values())),
              "evidence":[ar[k] for k in sorted(ar)]+[br[k] for k in sorted(br)],
              "measurement":{"baseline_ms":baseline,"incident_ms":fault,"application_ms":app},
              "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS autonomous_dispatch (run_id TEXT PRIMARY KEY, application_run_id TEXT UNIQUE NOT NULL, target_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
            if db.execute("SELECT COUNT(*) FROM autonomous_dispatch").fetchone()[0]>=10000:raise ValueError("dispatch capacity")
            record={"trigger":data,"state":"REVIEWING","review_id":None,"plan_sha256":None,"receipt_sha256":None,"verification_sha256":None}
            db.execute("INSERT INTO autonomous_dispatch VALUES(?,?,?,?,?)",(service_run,app_run,scope["target_id"],json.dumps(record,sort_keys=True),digest(record)))
        return record

    @staticmethod
    def _read(db,rid):
        row=db.execute("SELECT application_run_id,target_id,payload,payload_hash FROM autonomous_dispatch WHERE run_id=?",(rid,)).fetchone()
        if row is None:raise KeyError("unknown dispatch")
        r=json.loads(row[2])
        t=r["trigger"]
        require(digest(r)==row[3] and t["run_id"]==rid and t["application_run_id"]==row[0] and t["target"]["target_id"]==row[1])
        return r
    def read(self,rid):
        with closing(self.clock.connect()) as db:return self._read(db,rid)

    def advance(self,rid,prior,update,*,verification=None):
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            record=self._read(db,rid)
            require(record["state"]==prior and set(update)<=set(record)-{"trigger"})
            next_state=update["state"]
            require((prior,next_state) in {("REVIEWING","PROPOSED"),("REVIEWING","ESCALATED"),("PROPOSED","SUBMITTING"),
                ("SUBMITTING","RECOVERED"),("SUBMITTING","NOT_RECOVERED")})
            record.update(update)
            if verification is not None:
                check_verification(rid, record, verification)
                record["verification_schema_version"] = 1
                db.execute("CREATE TABLE IF NOT EXISTS autonomous_verification (run_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                db.execute("INSERT INTO autonomous_verification VALUES(?,?)", (rid,json.dumps(verification,sort_keys=True)))
            db.execute("UPDATE autonomous_dispatch SET payload=?,payload_hash=? WHERE run_id=?",(json.dumps(record,sort_keys=True),digest(record),rid))
        return record
    def reviewed(self,rid,proof):
        r=self.read(rid)
        p=proof["plan"]
        t=r["trigger"]
        require(proof["classification"]=="SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW" and proof["action_authorized"] is False
            and proof["production_authorized"] is False and proof["operational_decision"]=="DENY"
            and p["run_id"]==rid and p["incident_id"]==t["incident_id"] and p["target_context_sha256"]==t["context_sha256"]
            and p["review_id"]==proof["review_id"] and digest(p)==proof["plan_sha256"]
            and p["state"] in ("PROPOSED","ESCALATE"))
        if p["state"]=="PROPOSED":
            require(p["lab_action"]==t["target"] and index_references(p["observed_evidence"])==index_references(t["evidence"]))
        return self.advance(rid,"REVIEWING",{"state":"PROPOSED" if p["state"]=="PROPOSED" else "ESCALATED",
            "review_id":proof["review_id"],"plan_sha256":proof["plan_sha256"]})
    def submitting(self,rid):
        return self.advance(rid,"PROPOSED",{"state":"SUBMITTING"})
    def verified(self,rid,receipt,verification):
        r=self.read(rid)
        b=receipt["binding"]
        require(receipt["classification"]=="SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT" and receipt["status"]=="SIMULATED"
            and receipt["production_authorized"] is False and receipt["executed_on_host"] is False
            and b["run_id"]==rid and b["review_id"]==r["review_id"] and b["plan_sha256"]==r["plan_sha256"]
            and b["lab_action"]==r["trigger"]["target"] and b["context_sha256"]==r["trigger"]["context_sha256"]
            and verification["classification"]=="SYNTHETIC_LAB_VERIFY" and verification["original_run_id"]==rid
            and verification["comparison_run_id"]!=rid and verification["action_receipt_sha256"]==digest(receipt)
            and verification["action_receipt_id"]==receipt["receipt_id"]
            and verification["status"] in ("RECOVERED","NOT_RECOVERED") and verification["production_authorized"] is False
            and verification["causality_established"] is False and verification["operational_decision"]=="DENY")
        return self.advance(rid,"SUBMITTING",{"state":verification["status"],"receipt_sha256":digest(receipt),
            "verification_sha256":digest(verification)},verification=verification)


def check_verification(run_id, record, receipt):
    measurements=receipt["measurements"]
    require(isinstance(measurements,dict))
    expected=measured_recovery_comparison(measurements.get("baseline_ms"),
        measurements.get("incident_ms"),measurements.get("recovery_ms"))
    # The receipt is versioned, but its hash is not a proof of arithmetic.
    # Reuse the producer's comparator rather than trusting its stored boolean.
    require(type(measurements.get("observed_reduction_ms")) in (int,float)
        and type(measurements.get("baseline_tolerance_multiplier")) in (int,float)
        and measurements.get("causality_established") is False
        and measurements.get("production_authorized") is False
        and measurements==expected
        and measurements["baseline_ms"]==record["trigger"]["measurement"]["baseline_ms"]
        and measurements["incident_ms"]==record["trigger"]["measurement"]["incident_ms"])
    require(receipt["classification"]=="SYNTHETIC_LAB_VERIFY"
        and receipt["original_run_id"]==run_id
        and re.fullmatch(r"RUN-[A-F0-9]{16}",receipt["comparison_run_id"])
        and receipt["comparison_run_id"]!=run_id
        and record["state"] in ("RECOVERED","NOT_RECOVERED")
        and receipt["status"]==record["state"]
        and receipt["action_receipt_sha256"]==record["receipt_sha256"]
        and digest(receipt)==record["verification_sha256"]
        and receipt["operational_decision"]=="DENY"
        and receipt["production_authorized"] is False
        and receipt["causality_established"] is False
        and measurements["classification"]=="MEASURED_LAB_RECOVERY_COMPARISON"
        and measurements["within_baseline_tolerance"] is (record["state"]=="RECOVERED"))


def read_dispatch(db, run_id):
    if (db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='autonomous_dispatch'").fetchone()
            and db.execute("SELECT 1 FROM autonomous_dispatch WHERE run_id=?", (run_id,)).fetchone()):
        return Dispatch._read(db, run_id)
    return None


def read_verification(db, run_id, record, *, allow_missing=False):
    versioned = record is not None and "verification_schema_version" in record
    if versioned:
        version = record["verification_schema_version"]
        require(type(version) is int and version == 1)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='autonomous_verification'").fetchone():
        row = db.execute("SELECT payload FROM autonomous_verification WHERE run_id=?", (run_id,)).fetchone()
        if row is not None:
            require(versioned)
            receipt = json.loads(row[0])
            check_verification(run_id, record, receipt)
            return receipt
    require(not versioned or allow_missing)
    return None


def check_learn_binding(record, case, verification):
    require(record["state"] == case["outcome"] == "RECOVERED"
        and case["review_id"] == record["review_id"]
        and case["plan_sha256"] == record["plan_sha256"]
        and case["action_receipt_sha256"] == record["receipt_sha256"]
        and case["verification_sha256"] == record["verification_sha256"]
        and case["incident_id"] == record["trigger"]["incident_id"])
    if verification is not None:
        require(case["action"] == "RESET_LAB_HTTP_DELAY"
            and "incident_type" not in case
            and case["source_run_id"] == verification["original_run_id"]
            and case["comparison_run_id"] == verification["comparison_run_id"]
            and case["outcome"] == verification["status"]
            and case["measurements"] == verification["measurements"])


def progress_for_run(clock,run_id):
    """Read-only local journal summary. A stored transition is not fresh execution."""
    from autonomous_resolution_memory import _catalog_for_run
    require(isinstance(run_id,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id))
    result={"classification":"SYNTHETIC_AUTONOMOUS_PROGRESS","run_id":run_id,
            "state":"NO_LOCAL_DISPATCH","journal":None,"learn":None,
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
    record=None;capacity=None;verification=None
    with closing(clock.connect()) as db:
        db.execute("BEGIN")
        if (db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='capacity_dispatch'").fetchone()
            and db.execute("SELECT 1 FROM capacity_dispatch WHERE run_id=?",(run_id,)).fetchone()):
            capacity=CapacityDispatch._read(db,run_id)
        record = read_dispatch(db, run_id)
        verification = read_verification(db, run_id, record)
        if capacity is None:
            catalog = _catalog_for_run(db, run_id)
    require(capacity is None or record is None)
    if capacity is not None:
        return capacity_progress(clock,result,capacity)
    if record is None:
        # Capacity outcomes have a verified historical Learn receipt, not
        # an E17 dispatch journal. Never invent live lifecycle transitions.
        entries=[e for e in catalog["cases"] if "incident_type" in e["case"]]
        require(len(entries)<=1)
        if entries:
            entry=entries[0];case=entry["case"]
            require(case["incident_type"] in CAPACITY_HISTORY_SCOPES)
            action,resource,measurement=CAPACITY_HISTORY_SCOPES[case["incident_type"]]
            require(case["action"]==action and case["scope"]==resource and case["measurement_classification"]==measurement
                and case["root_cause"]=="UNKNOWN" and case["action_authorized"] is False
                and len({case["source_run_id"],case["comparison_run_id"],case["refresh_run_id"]})==3
                and run_id in (case["source_run_id"],case["comparison_run_id"])
                and all(re.fullmatch(r"[a-f0-9]{64}",case[k]) for k in ("plan_sha256","action_receipt_sha256",
                    "policy_readback_sha256","verification_sha256","temporal_history_sha256","decision_sha256","review_receipt_sha256"))
                and re.fullmatch(r"AI-[a-f0-9]{32}",case["review_id"]) and digest(case)==entry["case_sha256"])
            result.update(state="HISTORICAL_RECOVERY",learn=entry,
                selected_role="source" if run_id==case["source_run_id"] else "comparison",
                live_execution_verified=False)
        return result
    trigger=record["trigger"]
    require(trigger["classification"]=="SYNTHETIC_MEASURED_AUTONOMY_TRIGGER"
        and trigger["production_authorized"] is False and trigger["action_authorized"] is False
        and trigger["operational_decision"]=="DENY"
        and record["state"] in ("REVIEWING","ESCALATED","PROPOSED","SUBMITTING","RECOVERED","NOT_RECOVERED"))
    state=record["state"]
    result.update(state=state,journal=record,journal_sha256=digest(record))
    if verification is not None:
        result["verification"]=verification
    cases=[entry for entry in catalog["cases"] if entry["case"]["source_run_id"]==run_id]
    require(len(cases)<=1)
    if cases:
        entry=cases[0]
        case=entry["case"]
        check_learn_binding(record, case, verification)
        require(digest(case)==entry["case_sha256"])
        result["learn"]=entry
    return result


class CapacityDispatch:
    """Durable positive LAB episode journal; not admission or execution authority.

    Once SUBMITTING is committed, no transition permits another submission.
    A process interruption stays ambiguous until independent reconciliation.
    No polling arbitrary Core runs, no automatic retry or rearming.
    """
    def __init__(self,clock):
        self.clock=clock

    @staticmethod
    def _read(db,rid):
        row=db.execute("SELECT target_id,witness_run_id,payload,payload_hash FROM capacity_dispatch WHERE run_id=?",(rid,)).fetchone()
        if row is None:raise KeyError("unknown capacity dispatch")
        record=json.loads(row[2])
        require(digest(record)==row[3] and record["run_id"]==rid
                and record["target_id"]==row[0] and record["witness_run_id"]==row[1]
                and record["state"] in ("REVIEWING","REVIEWED","SUBMITTING","RECOVERED")
                and record["production_authorized"] is False and record["action_authorized"] is False
                and record["operational_decision"]=="DENY")
        return record

    @staticmethod
    def _save(db,record):
        db.execute("UPDATE capacity_dispatch SET payload=?,payload_hash=? WHERE run_id=?",
            (json.dumps(record,sort_keys=True),digest(record),record["run_id"]))

    def read(self,rid):
        with closing(self.clock.connect()) as db:return self._read(db,rid)

    def claim(self,read_context,rid,detection,witness):
        from periodic_incident_detector import validate_capacity_detection,verify_capacity_detection_witness
        kind=detection["incident_type"]
        _,resource,_=CAPACITY_HISTORY_SCOPES[kind]
        require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
        core,ctx=read_context(rid);run=core["run"]
        require(run["run_id"]==rid and run["mode"]=="DEMO" and run["status"]=="CREATED"
                and core["production_authorized"] is False and ctx["production_authorized"] is False
                and ctx["run_id"]==rid and ctx["root"]==resource and ctx["policy"]=="DENY")
        refs=index_references(ctx["evidence"]);rows=ctx["verified_signals"]
        require(len(refs)==len(rows)==2 and index_references(rows)==refs)
        phases={}
        for row in rows:
            sig=row["signal"]
            require(sig["source"]=="event:lab-capacity-live-probe" and sig["enterprise"]["asset_id"]==resource)
            value=json.loads(sig["enterprise"]["message"])
            require(value["p"] not in phases)
            phases[value["p"]]=value
        require(set(phases)=={"baseline","fault"})
        validate_capacity_detection(detection,phases["baseline"],phases["fault"])
        verify_capacity_detection_witness(detection,witness,read_context,rid,resource)
        require(not set(refs)&set(index_references(witness["evidence"])))
        record={"classification":"SYNTHETIC_LAB_CAPACITY_DISPATCH","run_id":rid,
                "incident_id":run["incident_id"],"incident_type":kind,"target_id":detection["target_id"],
                "resource":resource,"witness_run_id":witness["run_id"],"detection_sha256":digest(detection),
                "witness_sha256":digest(witness),"context_sha256":digest([run["incident_id"],rid,sorted(refs.values(),key=lambda x:x["evidence_id"])]),
                "state":"REVIEWING","review_id":None,"review_sha256":None,"decision_sha256":None,
                "plan_sha256":None,"receipt_sha256":None,"history_sha256":None,"verification_sha256":None,"learn_sha256":None,
                "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS capacity_dispatch (run_id TEXT PRIMARY KEY, target_id TEXT UNIQUE NOT NULL, witness_run_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
            require(db.execute("SELECT COUNT(*) FROM capacity_dispatch").fetchone()[0]<10000)
            db.execute("INSERT INTO capacity_dispatch VALUES(?,?,?,?,?)",(rid,record["target_id"],record["witness_run_id"],json.dumps(record,sort_keys=True),digest(record)))
        return record

    def reviewed(self,rid,review,ledger):
        ident=review["review_id"]
        saved=ledger.read(ident);decision=ledger.read_decision(ident)
        rec=saved["record"];hand=decision["decision"]
        require(saved==review["receipt"] and decision==review["handoff"]
                and digest(rec)==saved["receipt_sha256"] and digest(hand)==decision["decision_sha256"]
                and rec["review_id"]==hand["review_id"]==ident
                and hand["receipt_sha256"]==saved["receipt_sha256"]
                and rec["context_sha256"]==hand["context_sha256"] and rec["state"]==hand["state"]
                and type(rec["run_ids"]) is list and len(rec["run_ids"])==len(set(rec["run_ids"]))
                and rec["run_ids"]==hand["run_ids"]==review["run_ids"] and rid in rec["run_ids"]
                and hand["production_authorized"] is False and hand["action_authorized"] is False
                and hand["operational_decision"]=="DENY")
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            record=self._read(db,rid)
            require(record["state"]=="REVIEWING" and record["witness_run_id"] not in rec["run_ids"])
            record.update(state="REVIEWED",review_id=ident,review_sha256=saved["receipt_sha256"],decision_sha256=decision["decision_sha256"])
            self._save(db,record)
        return record

    def submitting(self,proposals):
        """One atomic journal barrier for the complete positive batch."""
        require(type(proposals) is list and 2<=len(proposals)<=8)
        return self._submitting(proposals)

    def submitting_one(self,proposal):
        """Commit the same durable barrier for one ready plan.

        This does not grant Policy authority or submit a Worker. A failed
        or ambiguous subsequent transport must never rearm the incarnation.
        """
        require(type(proposal) is dict)
        return self._submitting([proposal])[0]

    def _submitting(self,proposals):
        ids=[a["plan"]["run_id"] for a in proposals]
        require(len(set(ids))==len(ids))
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            records=[]
            for a in proposals:
                p=a["plan"];record=self._read(db,p["run_id"])
                action,resource,_=CAPACITY_HISTORY_SCOPES[record["incident_type"]]
                require(record["state"]=="REVIEWED" and p["state"]=="PROPOSED"
                        and p["classification"]=="SYNTHETIC_LAB_CAPACITY_RESOLUTION_PROPOSAL"
                        and a["review_id"]==p["review_id"]==record["review_id"]
                        and p["review_receipt_sha256"]==record["review_sha256"]
                        and p["decision_sha256"]==record["decision_sha256"]
                        and re.fullmatch(r"[a-f0-9]{64}",record["review_sha256"])
                        and re.fullmatch(r"[a-f0-9]{64}",record["decision_sha256"])
                        and p["incident_id"]==record["incident_id"] and p["incident_type"]==record["incident_type"]
                        and p["target_context_sha256"]==record["context_sha256"]
                        and p["lab_action"]=={"action":action,"resource":resource,"target_id":record["target_id"]}
                        and type(p["max_attempts"]) is int and p["max_attempts"]==1
                        and a["plan_sha256"]==digest(p) and a["production_authorized"] is False
                        and a["action_authorized"] is False and a["operational_decision"]=="DENY")
                record.update(state="SUBMITTING",plan_sha256=a["plan_sha256"])
                records.append(record)
            for record in records:self._save(db,record)
        return records

    CHECKPOINT_FIELDS=("incident_type","original_run_id","comparison_run_id","receipt_id",
        "receipt_sha256","verification","temporal","fresh_observation","plan_sha256",
        "status","plan","worker_submissions","action_attempts")

    @classmethod
    def recovery_case(cls,case):
        from copy import deepcopy
        return {**{k:deepcopy(case[k]) for k in cls.CHECKPOINT_FIELDS},
                "review":{"review_id":case["review"]["review_id"]}}

    @staticmethod
    def _bind_reference(record,content):
        require(record["run_id"]==content["source_run_id"] and record["incident_id"]==content["incident_id"]
                and record["incident_type"]==content["incident_type"] and record["resource"]==content["scope"]
                and record["plan_sha256"]==content["plan_sha256"] and record["review_id"]==content["review_id"]
                and record["review_sha256"]==content["review_receipt_sha256"]
                and record["decision_sha256"]==content["decision_sha256"])

    @staticmethod
    def _checkpoint_read(db,rid):
        row=db.execute("SELECT payload,payload_hash FROM capacity_recovery_checkpoint WHERE run_id=?",(rid,)).fetchone()
        if row is None:raise KeyError("missing verified recovery checkpoint")
        payload=json.loads(row[0])
        require(digest(payload)==row[1] and payload["case"]["original_run_id"]==rid
                and payload["classification"]=="SYNTHETIC_LAB_VERIFIED_RECOVERY_CHECKPOINT"
                and payload["production_authorized"] is False
                and payload["action_authorized"] is False and payload["operational_decision"]=="DENY")
        return payload

    def read_checkpoint(self,rid):
        with closing(self.clock.connect()) as db:return self._checkpoint_read(db,rid)

    def checkpoint_recovery(self,case,**readers):
        """Persist the exact post-Verify recovery inputs before writing Learn."""
        from autonomous_resolution_memory import validate_capacity_reference
        case=self.recovery_case(case)
        rid=case["original_run_id"]
        before=self.read(rid)
        require(before["state"]=="SUBMITTING" and case["review"]["review_id"]==before["review_id"])
        content=validate_capacity_reference(case,**readers)
        self._bind_reference(before,content)
        payload={"classification":"SYNTHETIC_LAB_VERIFIED_RECOVERY_CHECKPOINT",
            "case":case,"reference_content_sha256":digest(content),"prior_journal_sha256":digest(before),
            "production_authorized":False,"action_authorized":False,"operational_decision":"DENY"}
        raw=json.dumps(payload,sort_keys=True,allow_nan=False)
        require(len(raw.encode())<=262144)
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            require(self._read(db,rid)==before)
            db.execute("CREATE TABLE IF NOT EXISTS capacity_recovery_checkpoint (run_id TEXT PRIMARY KEY, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
            if db.execute("SELECT 1 FROM capacity_recovery_checkpoint WHERE run_id=?",(rid,)).fetchone():
                require(self._checkpoint_read(db,rid)==payload)
            else:
                require(db.execute("SELECT COUNT(*) FROM capacity_recovery_checkpoint").fetchone()[0]<10000)
                db.execute("INSERT INTO capacity_recovery_checkpoint VALUES(?,?,?)",(rid,raw,digest(payload)))
        return payload

    def reconcile_checkpoint(self,rid,**readers):
        """Reopen exact checkpoint and complete Learn/journal; no action replay.

        Only the existing immutable reference insertion is permitted. A crash
        after it leaves a matching Learn row that the next invocation reuses.
        Missing or inconsistent receipts cannot produce a recovery.
        """
        from autonomous_resolution_memory import validate_capacity_reference,_remember_reference
        from copy import deepcopy
        before=self.read(rid)
        require(before["state"] in ("SUBMITTING","RECOVERED"))
        checkpoint=self.read_checkpoint(rid)
        prior={**before,"state":"SUBMITTING",**{k:None for k in
            ("receipt_sha256","history_sha256","verification_sha256","learn_sha256")}}
        require(checkpoint["prior_journal_sha256"]==digest(prior))
        case=deepcopy(checkpoint["case"])
        require(case==self.recovery_case(case) and case["review"]["review_id"]==before["review_id"])
        content=validate_capacity_reference(case,**readers)
        self._bind_reference(before,content)
        require(digest(content)==checkpoint["reference_content_sha256"])
        require(self.read_checkpoint(rid)==checkpoint and self.read(rid)==before)
        if before["state"]=="RECOVERED":
            # Never repair a missing Learn row for an already finalized journal.
            from autonomous_resolution_memory import load
            learned=load(self.clock,"LEARN-"+digest(content))
            require({k:v for k,v in learned.items() if k not in ("case_id","learned_at")}==content)
        else:
            learned=_remember_reference(self.clock,content)
        case["learn"]={"case_id":learned["case_id"],"case_sha256":digest(learned),"record":learned,
            "reopen":"PASS","idempotent_replay":"PASS","observed_evidence":False,"production_authorized":False}
        final=self.reconcile_recovered(case,**readers)
        return {"journal":final,"learn":case["learn"],"checkpoint_sha256":digest(checkpoint)}

    def reconcile_recovered(self,case,**readers):
        """Finish a verified existing recovery; never submit or create Learn.

        The caller supplies trusted, read-only deployment readers and the
        original exact case. No public endpoint or arbitrary Core scan.
        An absent or inconsistent receipt leaves SUBMITTING unchanged.
        """
        from autonomous_resolution_memory import verify_existing_capacity_reference
        rid=case["original_run_id"]
        before=self.read(rid)
        require(before["state"] in ("SUBMITTING","RECOVERED") and before["plan_sha256"]==case["plan_sha256"])
        saved=verify_existing_capacity_reference(self.clock,case,**readers)
        require(saved["review_id"]==before["review_id"] and saved["review_receipt_sha256"]==before["review_sha256"]
            and saved["decision_sha256"]==before["decision_sha256"] and saved["incident_id"]==before["incident_id"])
        return self.recovered(case,expected=before)

    def recovered(self,case,*,expected=None):
        """Record only a recovery already verified by product Verify and Learn."""
        rid=case["original_run_id"];v=case["verification"];h=case["temporal"];learn=case["learn"]
        with closing(self.clock.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            record=self._read(db,rid)
            require(record["state"] in ("SUBMITTING","RECOVERED") and record["plan_sha256"]==case["plan_sha256"]
                    and case["incident_type"]==record["incident_type"] and case["review"]["review_id"]==record["review_id"]
                    and case["status"]==v["status"]=="RECOVERED" and v["original_run_id"]==h["workflow_id"]==rid
                    and v["comparison_run_id"]==case["comparison_run_id"]!=rid
                    and v["receipt_sha256"]==h["receipt_sha256"]==case["receipt_sha256"]
                    and v["worker_action_verified"] is True and v["learn_eligible"] is True
                    and v["worker_history_sha256"]==digest(h) and v["production_authorized"] is False
                    and v["causality_established"] is False and h["attempt"]==1
                    and digest(learn["record"])==learn["case_sha256"]
                    and learn["record"]["source_run_id"]==rid
                    and learn["record"]["plan_sha256"]==record["plan_sha256"]
                    and learn["record"]["verification_sha256"]==digest(v)
                    and learn["record"]["temporal_history_sha256"]==digest(h))
            final={**record,"state":"RECOVERED","receipt_sha256":case["receipt_sha256"],"history_sha256":digest(h),
                "verification_sha256":digest(v),"learn_sha256":learn["case_sha256"]}
            if record["state"]=="RECOVERED":
                require(record==final)
                return record
            require(expected is None or record==expected)
            self._save(db,final)
            record=final
        return record


def capacity_progress(clock,result,record):
    """Project a stored source journal, not a live health probe or a retry grant."""
    from autonomous_resolution_memory import catalog_for_run
    rid=result["run_id"];state=record["state"]
    require(record["classification"]=="SYNTHETIC_LAB_CAPACITY_DISPATCH"
            and record["incident_type"] in CAPACITY_HISTORY_SCOPES
            and record["resource"]==CAPACITY_HISTORY_SCOPES[record["incident_type"]][1]
            and re.fullmatch(r"[a-f0-9]{32}",record["target_id"])
            and re.fullmatch(r"RUN-[A-F0-9]{16}",record["witness_run_id"])
            and record["witness_run_id"]!=rid
            and all(re.fullmatch(r"[a-f0-9]{64}",record[k]) for k in
                ("context_sha256","detection_sha256","witness_sha256")))
    review_keys=("review_sha256","decision_sha256")
    final_keys=("receipt_sha256","history_sha256","verification_sha256","learn_sha256")
    if state=="REVIEWING":
        require(record["review_id"] is None and all(record[k] is None for k in review_keys))
    else:
        require(re.fullmatch(r"AI-[a-f0-9]{32}",record["review_id"])
                and all(re.fullmatch(r"[a-f0-9]{64}",record[k]) for k in review_keys))
    if state in ("REVIEWING","REVIEWED"):require(record["plan_sha256"] is None)
    else:require(re.fullmatch(r"[a-f0-9]{64}",record["plan_sha256"]))
    if state=="RECOVERED":require(all(re.fullmatch(r"[a-f0-9]{64}",record[k]) for k in final_keys))
    else:require(all(record[k] is None for k in final_keys))
    entries=catalog_for_run(clock,rid)["cases"]
    require(len(entries)<=1)
    if entries:
        entry=entries[0];case=entry["case"]
        require(state in ("SUBMITTING","RECOVERED") and case["source_run_id"]==rid
                and case["incident_type"]==record["incident_type"] and case["scope"]==record["resource"]
                and case["review_id"]==record["review_id"] and case["plan_sha256"]==record["plan_sha256"]
                and case["review_receipt_sha256"]==record["review_sha256"]
                and case["decision_sha256"]==record["decision_sha256"])
    if state=="RECOVERED":
        require(len(entries)==1 and entry["case_sha256"]==record["learn_sha256"]
                and case["action_receipt_sha256"]==record["receipt_sha256"]
                and case["verification_sha256"]==record["verification_sha256"]
                and case["temporal_history_sha256"]==record["history_sha256"])
        result["learn"]=entry
    # A crash between Learn and journal finalization is still SUBMITTING.
    # Do not silently promote it or resubmit, even if a Learn record exists.
    result.update(state=state,journal=record,journal_sha256=digest(record),
        journal_kind="CAPACITY",selected_role="source",live_execution_verified=False,
        reconciliation_required=state=="SUBMITTING",retry_authorized=False)
    return result
