"""Fixed private NovaShop S3 effect adapter; not a registered product Worker.
Hosted disposable LAB, explicit second opt-in, no arbitrary command or service.
The Docker Engine version parameter is the CAS fence against concurrent writes.
An uncertain effect is terminal. Operator cleanup is separate from this receipt.
"""
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
from http.client import HTTPConnection
import json
import os
import socket
import time
from novashop_s3_admission import NovaShopAdmissionJournal,PROFILE,ACTION,RESOURCE,require
from novashop_s3_preaction import identity
from policy.lab_autonomy import digest,matches
from novashop_redis_campaign import preflight
from novashop_s3_campaign import checked_service

class LocalEngine(HTTPConnection):
    def __init__(self):
        super().__init__("localhost",timeout=4)
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect("/var/run/docker.sock")

def update_once(binding,*,oci_install=None):
    """Fixed single local API request. No retry on timeout or conflict."""
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("NOVASHOP_S3_EFFECT_LAB")=="1")
    expected=binding["target"]
    pin=None
    if oci_install is None:
        preflight()
        row=checked_service()
    else:
        from novashop_oci_owner import VerifiedOCIInstall
        require(type(oci_install) is VerifiedOCIInstall and oci_install.pin==expected["image"])
        pin=oci_install.pin
        row=oci_install.check(0)
    require(identity(row,expected_oci_image=pin)==expected and expected["replicas"]==0
            and binding["lab_action"]=={"action":ACTION,"resource":RESOURCE,"target_id":expected["service_id"]}
            and time.monotonic_ns()<binding["deadline_monotonic_ns"])
    # Preserve the exact service spec. The only modification is Replicas 0 -> 1.
    spec=deepcopy(row["Spec"])
    spec["Mode"]["Replicated"]["Replicas"]=1
    raw=json.dumps(spec,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    require(len(raw)<=65536)
    conn=LocalEngine()
    try:
        # Docker Engine rejects a stale service version atomically.
        require(time.monotonic_ns()<binding["deadline_monotonic_ns"])
        conn.request("POST","/v1.41/services/"+expected["service_id"]+"/update?version="+str(expected["service_version"]),
                     body=raw,headers={"Content-Type":"application/json","Connection":"close"})
        with conn.getresponse() as r:
            body=r.read(65537)
            require(r.status==200 and len(body)<=65536)
        accepted=json.loads(body)
        require(type(accepted) is dict and set(accepted)<= {"Warnings"})
    finally:
        conn.close()
    after=identity(checked_service() if oci_install is None else oci_install.check(1),expected_oci_image=pin)
    require(after["service_id"]==expected["service_id"] and after["image"]==expected["image"]
            and after["volume"]==expected["volume"] and after["replicas"]==1
            and after["service_version"]>expected["service_version"]
            and after["spec_sha256"]==digest(spec))
    return after

def execute_once(journal,args,*,execution_enabled,oci_install=None):
    """Private candidate invocation, not Temporal or an external endpoint."""
    require(type(journal) is NovaShopAdmissionJournal and callable(execution_enabled)
            and execution_enabled() is True and journal._enabled() is True)
    require(type(args) is dict and set(args)=={"admission_id","admission_sha256","review_id","plan_sha256"})
    require(matches(args["admission_id"],r"LAB-[a-f0-9]{32}") and matches(args["review_id"],r"NSP-[a-f0-9]{32}")
            and all(matches(args[k],r"[a-f0-9]{64}") for k in ("admission_sha256","plan_sha256")))
    before=journal.read(args["admission_id"]);binding=before["record"]["binding"]
    require(before["consumed_at"] is None and before["admission_sha256"]==args["admission_sha256"]
            and binding["review_id"]==args["review_id"] and binding["plan_sha256"]==args["plan_sha256"]
            and binding["profile"]==binding["rule"]==PROFILE and binding["max_attempts"]==1)
    pin=journal._owner.expected_oci_image
    if pin is None:
        require(oci_install is None)
    else:
        from novashop_oci_owner import VerifiedOCIInstall
        require(type(oci_install) is VerifiedOCIInstall and oci_install.pin==pin
                and identity(oci_install.check(0),expected_oci_image=pin)==binding["target"])
    # Durable consumption occurs before the effect. Never rearm a consumed grant.
    used=journal.consume(args["admission_id"],args["admission_sha256"],binding["workflow_id"])
    require(used["binding"]==binding and used["execution_status"]=="NOT_EXECUTED")
    with journal._owner._lock:
        require(execution_enabled() is True and journal._enabled() is True
                and journal._eligible(args["review_id"])==binding
                and journal._owner.deadline()==binding["deadline_monotonic_ns"]
                and time.monotonic_ns()<binding["deadline_monotonic_ns"])
        after=update_once(binding) if oci_install is None else update_once(binding,oci_install=oci_install)
    receipt={**args,"classification":"NOVASHOP_S3_PRIVATE_EFFECT_RECEIPT","status":"SERVICE_UPDATE_ACCEPTED",
             "binding":binding,"policy_readback_sha256":digest(used),"after_target":after,
             "consumed_at":used["consumed_at"],"completed_at":datetime.now(timezone.utc).isoformat(),
             "production_authorized":False,"operational_decision":"DENY","worker_action_verified":False,
             "physical_recovery_verified":False,"learn_eligible":False}
    with closing(journal._connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS novashop_s3_effects (admission_id TEXT PRIMARY KEY, payload TEXT NOT NULL, payload_hash TEXT NOT NULL)")
        db.execute("INSERT INTO novashop_s3_effects VALUES(?,?,?)",(args["admission_id"],json.dumps(receipt,sort_keys=True,separators=(",",":")),digest(receipt)))
    return read_effect(journal,args["admission_id"])

def read_effect(journal,admission_id):
    require(type(journal) is NovaShopAdmissionJournal and matches(admission_id,r"LAB-[a-f0-9]{32}"))
    with closing(journal._connect()) as db:
        row=db.execute("SELECT payload,payload_hash FROM novashop_s3_effects WHERE admission_id=?",(admission_id,)).fetchone()
    require(row is not None)
    r=json.loads(row[0]);state=journal.read(admission_id)
    require(digest(r)==row[1] and r["admission_id"]==admission_id and r["binding"]==state["record"]["binding"]
            and r["admission_sha256"]==state["admission_sha256"] and r["consumed_at"]==state["consumed_at"]
            and state["consumed_at"] is not None and r["production_authorized"] is False
            and r["worker_action_verified"] is False and r["physical_recovery_verified"] is False)
    return r
