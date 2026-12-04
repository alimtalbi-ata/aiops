"""GLPI projection of exactly one installed synthetic run; never changes Core."""
import json
import os
from pathlib import Path
import re
import secrets

from glpi_rest import LabGLPI

PROJECT = "v3-glpi-startup-ci"
BRANCH = "v3-spike/po-business-oci-stage-20261204"
FIXTURE = Path(__file__).resolve().parents[1] / "glpi-native-fixture.php"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def projection(binding, sha, daemon):
    require(type(binding) is dict and binding.get("classification")=="V3_INSTALLED_N8N_GAMMA_POSTGRES_BINDING"
            and binding.get("result")=="PASS" and binding.get("receiver_sha")==sha
            and binding.get("receiver_daemon")==daemon and binding.get("production_authorized") is False
            and binding.get("execution_submitted") is False, "installed binding required")
    rid,iid = binding.get("run_id"),binding.get("incident_id")
    require(isinstance(rid,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and isinstance(iid,str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid), "identity")
    refs = binding.get("evidence")
    require(type(refs) is dict and len(refs)==2 and all(
        isinstance(key,str) and re.fullmatch(r"EVD-[A-F0-9]{16}",key) and isinstance(digest,str)
        and re.fullmatch(r"[a-f0-9]{64}",digest) for key,digest in refs.items()), "two exact evidence hashes required")
    display = ["LAB SYNTHETIC INCIDENT",rid,iid] + [f"{k}={v}" for k,v in sorted(refs.items())]
    return rid,iid,refs," | ".join(display)


def verify_ticket(ticket, followups, tid, fid, rid, expected):
    require(ticket.get("id")==tid and ticket.get("name")=="[SYNTHETIC] "+rid
            and ticket.get("content")==expected and len(followups)==1
            and followups[0].get("id")==fid and str(followups[0].get("is_private"))=="1",
            "GLPI ticket or exact evidence content mismatch")


def qualify(binding, env, cmd, run, wait, daemon):
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")==BRANCH and os.getuid()!=0
            and os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and cmd[:4]==["docker","compose","--project-name",PROJECT], "isolated GLPI project required")
    sha=os.environ["GITHUB_SHA"]
    rid,iid,refs,expected=projection(binding,sha,daemon)
    local=dict(env,AIOPS_GLPI_DISPOSABLE=PROJECT,AIOPS_GLPI_BOUND_RUN=rid,
               AIOPS_GLPI_BOUND_INCIDENT=iid,AIOPS_GLPI_BOUND_EVIDENCE=json.dumps(refs),
               AIOPS_GLPI_APP_TOKEN=secrets.token_hex(24),AIOPS_GLPI_USER_TOKEN=secrets.token_hex(24))
    for k in ("AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN"):
        print("::add-mask::"+local[k],flush=True)
    names=("AIOPS_GLPI_DISPOSABLE","AIOPS_GLPI_BOUND_RUN","AIOPS_GLPI_BOUND_INCIDENT",
           "AIOPS_GLPI_BOUND_EVIDENCE","AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN")
    pass_env=tuple(part for k in names for part in ("-e",k))
    fixture=json.loads(run(cmd,local,"exec","-T","-u","www-data",*pass_env,"glpi","php",
                           stdin=FIXTURE.read_bytes(),timeout=60))
    tid,fid=fixture["ticket_id"],fixture["followup_id"]
    require(type(tid) is int and tid>0 and type(fid) is int and fid>0,"invalid GLPI fixture ids")
    run(cmd,env,"restart","glpi",timeout=120)
    def client():
        return LabGLPI(int(env["GLPI_LAB_PORT"]),local["AIOPS_GLPI_APP_TOKEN"],local["AIOPS_GLPI_USER_TOKEN"])
    def read():
        with client() as api:
            return api.read_ticket(tid)
    def ready():
        with client():
            return True
    wait(ready,"GLPI REST readiness after bootstrap")
    ticket,followups=read()
    verify_ticket(ticket,followups,tid,fid,rid,expected)
    def recheck():
        require(read()==(ticket,followups),"GLPI readback changed")
        return True
    recheck()
    return {"classification":"V3_INSTALLED_GLPI_SYNTHETIC_PROJECTION","result":"PASS",
            "receiver_sha":sha,"receiver_daemon":daemon,"run_id":rid,"incident_id":iid,
            "evidence":refs,"ticket_id":tid,"followup_id":fid,
            "native_fixture_created":True,"rest_readback_unchanged":True,
            "copilot_followup_posted":False,"execution_submitted":False,"production_authorized":False}, recheck
