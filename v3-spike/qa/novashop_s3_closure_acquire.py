"""Private live E34 readback. No route, SQL writer, effect, inference or archive reader."""
from copy import deepcopy
from dataclasses import dataclass
from typing import Callable
import json
import os
import subprocess

from novashop_oci_candidate import SERVICES
from novashop_oci_owner import VerifiedOCIInstall
from novashop_s3_admission import NovaShopAdmissionJournal, matches, require
from novashop_s3_evidence import EvidencePublisher
from novashop_s3_effect import read_effect
from novashop_s3_preaction import identity
from novashop_s3_verify import VerifyJournal, history_valid
from novashop_worker_lab import HISTORY_SCRIPT, worker_identity
from policy.lab_autonomy import digest
from worker.v3_novashop_transport import validate_args, validate_state


def read_temporal(worker, rid):
    require(matches(rid, r"RUN-[A-F0-9]{16}") and worker_identity()==worker)
    raw=subprocess.check_output(
        ["docker","exec",worker["container_id"],"python","-c",HISTORY_SCRIPT,rid],timeout=35)
    require(len(raw)<=65536)
    return json.loads(raw)


@dataclass(frozen=True)
class _PrivateAcquisition:
    report: dict
    read_owner: Callable
    confirm_runtime: Callable


def _acquire_live(*, installation, publisher, journal, verify, worker, admission_id, run_id):
    """Acquire one same-install readback from already open trusted LAB objects.

    No CLI or caller-supplied receipt objects. The invoking recipe must own
    the existing installation, publisher, journals and initial Worker identity.
    PostgreSQL transaction wiring and product qualification are separate.
    """
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("NOVASHOP_S3_EFFECT_LAB")=="1"
            and os.getenv("NOVASHOP_E34_COMPONENT_FIXTURE")=="0"
            and os.getenv("NOVASHOP_E34_RAG","0")=="0")
    require(type(installation) is VerifiedOCIInstall and type(publisher) is EvidencePublisher
            and type(journal) is NovaShopAdmissionJournal and type(verify) is VerifyJournal
            and publisher.owner is journal._owner
            and publisher.connect is journal._connect is verify.connect
            and publisher.owner.expected_oci_image == verify._expected_oci_image == installation.pin
            and matches(admission_id, r"LAB-[a-f0-9]{32}") and matches(run_id, r"RUN-[A-F0-9]{16}")
            and type(worker) is dict)

    def runtime():
        p=installation.provenance()
        require(p["consumer_daemon_id"]!=p["producer_daemon_id"]
                and p["s3_reference"]==installation.pin and p["production_authorized"] is False
                and os.environ["V3_NOVASHOP_OCI_S3_IMAGE"]==installation.pin
                and os.environ["V3_NOVASHOP_OCI_BOM_SHA256"]==p["bom_sha256"]
                and worker_identity()==worker)
        target=identity(installation.check(1),expected_oci_image=installation.pin)
        tasks=installation.final_tasks()
        require(set(tasks)==set(SERVICES) and all(t["replicas"]==SERVICES[k][1]
                and len(t["tasks"])==t["replicas"] for k,t in tasks.items()))
        stable_tasks={k:{**t,"tasks":sorted(t["tasks"],key=lambda row:row["container_id"])} for k,t in tasks.items()}
        return {"install":p,"worker":deepcopy(worker),"target":target,"tasks":stable_tasks}

    def owners():
        original=publisher.read_exact()
        state=journal.read(admission_id)
        effect=read_effect(journal,admission_id)
        physical=verify.read(admission_id,journal)
        return original,state,effect,physical

    begin=runtime()
    before=owners()
    original,state,effect,physical=before
    run=original["run"]
    require(run["run_id"]==run_id and physical["run_id"]==run_id
            and physical["incident_id"]==run["incident_id"]
            and physical["admission_id"]==effect["admission_id"]==admission_id
            and physical["original_evidence"]==original["evidence"]
            and physical["action_receipt_sha256"]==digest(effect)
            and physical["operator_cleanup_performed"] is False
            and physical["measurements"]["target"]==effect["after_target"]==begin["target"])
    args={k:effect[k] for k in ("admission_id","admission_sha256","review_id","plan_sha256")}
    validate_args(args)
    require(validate_state(state,run,args,consumed=True,expected_oci_image=installation.pin)==effect["binding"])
    history=read_temporal(worker,run_id)
    history_valid(history,run_id,effect)
    require(physical["history_sha256"]==history["history_sha256"])
    require(digest(owners())==digest(before) and digest(runtime())==digest(begin))
    report={"classification":"NOVASHOP_E34_SAME_INSTALL_ACQUISITION_ONLY","run_id":run_id,
            "incident_id":run["incident_id"],"admission_id":admission_id,
            "component_verdict":physical["status"],"install":begin["install"],
            "runtime_sha256":digest(begin),"evidence_sha256":digest(original["evidence"]),
            "policy_sha256":digest(state),"effect_sha256":digest(effect),"verify_sha256":digest(physical),
            "history_sha256":history["history_sha256"],
            "core_write_performed":False,"action_authorized":False,"production_authorized":False}

    def read_owner():
        live=owners()
        require(digest(live)==digest(before))
        return deepcopy((live[0],live[1],live[2],history,live[3]))

    def confirm_runtime():
        return digest(runtime())

    return _PrivateAcquisition(report,read_owner,confirm_runtime)


def acquire_live(**trusted):
    """Preserve the read-only report; private callables never enter the report."""
    return _acquire_live(**trusted).report
