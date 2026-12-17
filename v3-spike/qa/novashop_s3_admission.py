"""Private NovaShop S3 admission candidate. No route, Docker command or Worker.
Only deployment code supplies the live owner and independently verified Core/AI
reader. A historical E33 assessment cannot satisfy the live review contract.
"""
from copy import deepcopy
import threading
import time
from policy.lab_admission_journal import AdmissionJournal
from policy.lab_autonomy import digest, matches
from novashop_s3_preaction import validate_image

PROFILE="NOVASHOP_S3_DISPOSABLE_LAB_V1"
ACTION="RESTORE_LAB_S3_SINGLE_REPLICA"
RESOURCE="NODE-CI-ENT-NOVASHOP-S3"
MAX_AGE_NS=60_000_000_000

def require(ok):
    if not ok: raise ValueError("NovaShop S3 admission rejected")

def independent_pair(original, current):
    """Both minimum sample timestamps must exceed their original query cutoffs.
    collect() evaluates each instant query at observed_at, so advancing only
    the poll time, or losing an old series in a rollup, is insufficient.
    Regressing or future timestamps are invalid, not a reason to poll again.
    """
    advanced = []
    for key in ("s3", "postgres"):
        old, new = original[key], current[key]
        for row in (old,new):
            require(type(row["oldest_sample_at"]) in (int,float)
                    and type(row["observed_at"]) is int
                    and 0 <= row["observed_at"]-row["oldest_sample_at"] <= 20)
        require(new["observed_at"] >= old["observed_at"]
                and new["oldest_sample_at"] >= old["oldest_sample_at"])
        advanced.append(new["oldest_sample_at"] > old["observed_at"])
    return all(advanced)

def validate_observation(o,*,expected_oci_image=None):
    require(type(o) is dict and set(o)=={"classification","target","baseline_sha256","s3","postgres","media",
        "observed_at","proposed_action","max_attempts","action_authorized","production_authorized",
        "operational_decision","worker_action_verified","observation_sha256"})
    require(o["classification"]=="NOVASHOP_S3_PREACTION_OBSERVATION_ONLY"
            and o["proposed_action"]==ACTION and type(o["max_attempts"]) is int and o["max_attempts"]==0
            and o["operational_decision"]=="DENY" and all(o[k] is False for k in ("action_authorized","production_authorized","worker_action_verified"))
            and matches(o["baseline_sha256"],r"[a-f0-9]{64}") and o["observation_sha256"]==digest({k:v for k,v in o.items() if k!="observation_sha256"}))
    t=o["target"]
    require(type(t) is dict and set(t)=={"service_id","service_version","replicas","image","volume","spec_sha256"}
            and matches(t["service_id"],r"[a-z0-9]{25}") and type(t["service_version"]) is int and t["service_version"]>0
            and type(t["replicas"]) is int and t["replicas"]==0
            and t["volume"]=="novashop_s3data" and matches(t["spec_sha256"],r"[a-f0-9]{64}"))
    validate_image(t["image"],expected_oci_image)
    now=o["observed_at"]
    require(type(now) is int and 0<=time.time()-now<=10)
    from novashop_lab import records,SCENARIOS
    records(o["s3"])
    require(o["s3"]["scenario_id"]=="NOVASHOP_S3_DOWN" and o["s3"]["value"]==0)
    p=o["postgres"]
    family,target,_,_,op,threshold,unit,_=SCENARIOS["NOVASHOP_POSTGRES_DOWN"]
    require(p["scenario_id"]=="NOVASHOP_POSTGRES_DOWN" and p["incident_type"]==family
            and p["resource"]=="novashop-"+target and p["comparison"]==op and p["threshold"]==threshold
            and p["unit"]==unit and p["classification"]=="PROMETHEUS_LAB_OBSERVATION"
            and p["production_authorized"] is False and p["triggered"] is False
            and type(p["value"]) in (int,float) and p["value"]==1)
    for row in (o["s3"],p):
        require(type(row["observed_at"]) is int and type(row["oldest_sample_at"]) in (int,float)
                and 0<=now-row["observed_at"]<=10 and 0<=now-row["oldest_sample_at"]<=20)
    m=o["media"]
    require(type(m) is list and len(m)==3 and {x["key"] for x in m}=={"products/1/image.png","products/1/description.txt","products/1/demo.mp4"}
            and all(type(x["status"]) is int and x["status"]==503 for x in m))
    return t

class LiveS3Owner:
    """Process-local immutable original and nonrenewable deadline.
    probe is a private deployment callback, not a request payload. Production
    construction must use the physical preaction adapter, never a fixture.
    """
    def __init__(self,probe,*,expected_oci_image=None):
        require(callable(probe))
        self._probe=probe
        self._expected_oci_image=expected_oci_image
        self._lock=threading.RLock()
        start=time.monotonic_ns()
        self._original=deepcopy(probe())
        self._target=deepcopy(validate_observation(self._original,expected_oci_image=self._expected_oci_image))
        self._deadline=start+MAX_AGE_NS
        require(time.monotonic_ns()<self._deadline)
    @property
    def expected_oci_image(self):return self._expected_oci_image
    def original(self):
        return deepcopy(self._original)
    def refresh(self):
        with self._lock:
            require(time.monotonic_ns()<self._deadline)
            current=deepcopy(self._probe())
            require(validate_observation(current,expected_oci_image=self._expected_oci_image)==self._target
                    and current["baseline_sha256"]==self._original["baseline_sha256"]
                    and time.monotonic_ns()<self._deadline)
            return current
    def check_confirmation(self,current):
        with self._lock:
            self.deadline()
            require(validate_observation(current,expected_oci_image=self._expected_oci_image)==self._target
                    and current["baseline_sha256"]==self._original["baseline_sha256"]
                    and independent_pair(self._original,current))
            self.deadline()
    def confirmed_target(self):
        current=self.refresh()
        self.check_confirmation(current)
        return current["target"]
    def deadline(self):
        require(time.monotonic_ns()<self._deadline)
        return self._deadline

def evaluate(review_id,snapshot,owner,*,enabled):
    """No effect: classify the independently verified server-owned snapshot."""
    require(type(owner) is LiveS3Owner and enabled is True)
    require(matches(review_id,r"NSP-[a-f0-9]{32}") and type(snapshot) is dict and set(snapshot)=={"run","review","evidence"})
    run=snapshot["run"]; r=snapshot["review"]; refs=snapshot["evidence"]
    require(run["mode"]=="DEMO" and run["scenario_id"]=="CI-INGEST" and run["status"]=="CREATED"
            and matches(run["run_id"],r"RUN-[A-F0-9]{16}") and matches(run["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"))
    original=owner.original()
    target=owner.confirmed_target()
    require(type(refs) is list and len(refs)==3
            and all(type(e) is dict and set(e)=={"evidence_id","payload_hash","run_id","incident_id","observation_role"}
                    and matches(e["evidence_id"],r"EVD-[A-F0-9]{16}") and matches(e["payload_hash"],r"[a-f0-9]{64}")
                    and e["run_id"]==run["run_id"] and e["incident_id"]==run["incident_id"] for e in refs)
            and {e["observation_role"] for e in refs}=={"BASELINE","FAULT","REFRESH"}
            and len({e["evidence_id"] for e in refs})==3)
    # This schema is reserved for a future live ledger writer. Historical
    # E33 results, even supported and persisted, deliberately fail here.
    require(type(r) is dict and set(r)=={"classification","review_id","run_id","incident_id","target","observation_sha256",
            "evidence_sha256","state","analyst","critic","invocations","receipt_sha256","receipt_persisted",
            "action_authorized","production_authorized","operational_decision"})
    require(r["classification"]=="NOVASHOP_S3_LIVE_PREACTION_REVIEW" and r["review_id"]==review_id
            and r["run_id"]==run["run_id"] and r["incident_id"]==run["incident_id"] and r["target"]==target
            and r["observation_sha256"]==original["observation_sha256"] and r["evidence_sha256"]==digest(refs)
            and r["receipt_sha256"]==digest({k:v for k,v in r.items() if k!="receipt_sha256"})
            and r["receipt_persisted"] is True and r["state"]=="OBSERVATION_SUPPORTED"
            and r["action_authorized"] is False and r["production_authorized"] is False and r["operational_decision"]=="DENY")
    calls=r["invocations"]
    require(type(calls) is list and len(calls)==2 and [c["role"] for c in calls]==["ANALYST","CRITIC"]
            and all(c["status"]=="VALIDATED" and c["prompt_version"]=="E34_V2"
                    and type(c["request_count"]) is int and c["request_count"]==1
                    and type(c["retry_count"]) is int and c["retry_count"]==0 for c in calls)
            and calls[0]["model"]!=calls[1]["model"])
    ids=sorted(e["evidence_id"] for e in refs)
    require(r["analyst"]=={"candidate_id":"C001","evidence_ids":ids,"verdict":"SELECT_CANDIDATE"}
            and r["critic"]=={"candidate_id":"C001","evidence_ids":ids,"verdict":"AGREE_CANDIDATE"})
    return {"review_id":review_id,"run_id":run["run_id"],"incident_id":run["incident_id"],"workflow_id":run["run_id"],
            "plan_sha256":digest([PROFILE,ACTION,target,r["receipt_sha256"]]),"context_sha256":digest(refs),
            "review_receipt_sha256":r["receipt_sha256"],"observation_sha256":original["observation_sha256"],
            "deadline_monotonic_ns":owner.deadline(),"lab_action":{"action":ACTION,"resource":RESOURCE,"target_id":target["service_id"]},
            "target":target,"rule":PROFILE,"profile":PROFILE,"max_attempts":1}

class NovaShopAdmissionJournal(AdmissionJournal):
    """Reuse atomic uniqueness and consumption. No actual deployment wiring yet."""
    def __init__(self,connect,*,owner,load_verified,enabled):
        require(type(owner) is LiveS3Owner and callable(load_verified) and callable(enabled))
        self._owner=owner
        super().__init__(connect,load_verified,enabled)
    def _eligible(self,review_id):
        return evaluate(review_id,deepcopy(self._load(review_id)),self._owner,enabled=self._enabled())
    def _check_commit_boundary(self,binding):
        # Inside the write transaction, recheck current physical target and deadline.
        require(self._enabled() is True and binding["profile"]==PROFILE
                and self._owner.deadline()==binding["deadline_monotonic_ns"]
                and self._owner.confirmed_target()==binding["target"]
                and time.monotonic_ns()<binding["deadline_monotonic_ns"])
