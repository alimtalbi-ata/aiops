"""Real GLPI readback and existing V3 Copilot preview. No ticket publication."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from urllib.error import HTTPError

from core_read import read_run
from glpi_bridge import preview_ticket
from glpi_rest import LabGLPI
from lab_context import context, dynamic_context
from importlib import import_module
binding_api=import_module("incident-binding")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def main():
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,
            "disposable rootless CI required")
    sha=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",sha), "source SHA")
    fixture=json.loads(os.environ["AIOPS_GLPI_FIXTURE"])
    tid,fid=fixture["ticket_id"],fixture["followup_id"]
    port=int(os.environ["GLPI_LAB_PORT"])
    token=os.environ["AIOPS_GLPI_APP_TOKEN"]
    user=os.environ["AIOPS_GLPI_USER_TOKEN"]
    binding=binding_api.load()
    rid=binding["run_id"] if binding else "RUN-CI-CONTEXT"
    core_token=os.environ["V3_GLPI_CORE_READ_TOKEN"]
    def read_context():
        if binding:
            core,details=dynamic_context(int(os.environ["V3_GLPI_CORE_PORT"]),core_token,rid,
                int(os.environ["V3_GLPI_TWIN_PORT"]),int(os.environ["V3_GLPI_EVIDENCE_PORT"]),binding["root"])
            return binding_api.verify_context(binding,core,details)
        core=read_run(int(os.environ["V3_GLPI_CORE_PORT"]),core_token,rid)
        details=context(int(os.environ["V3_GLPI_TWIN_PORT"]),int(os.environ["V3_GLPI_EVIDENCE_PORT"]),rid,"NODE-CI-ROOT")
        require(core["run"]["mode"]=="DEMO" and core["run"]["status"]=="CREATED" and
                core["run"]["incident_id"]=="INC-CI-CONTEXT" and len(details["evidence"])==2,"canonical fixture")
        return core,details

    def denied(fn):
        try:
            fn()
        except HTTPError as exc:
            require(exc.code in (400,401,403),"unexpected denial")
        else:
            raise RuntimeError("foreign credentials/session accepted")

    denied(lambda: LabGLPI(port,token,secrets.token_hex(24)).__enter__())
    denied(lambda: LabGLPI(port,secrets.token_hex(24),user).__enter__())
    core,details=read_context()
    with LabGLPI(port,token,user) as client:
        session=client.session
        ticket,followups=client.read_ticket(tid)
        require(ticket["name"]=="[SYNTHETIC] "+rid and len(followups)==1 and
                followups[0]["id"]==fid and int(followups[0]["is_private"])==1,"native fixture")
        if binding:
            require(binding["incident_id"] in ticket["content"] and rid in ticket["content"]
                    and "Operational decision: DENY" in ticket["content"],"canonical ticket context")
        result=preview_ticket(client,tid,fid,core,details,synthetic_ticket_id=tid,synthetic_run_id=rid)
        require(result["posted"] is False and result["input"]["is_private"]==1 and
                result["production_authorized"] is False and result["operational_decision"]=="DENY",
                "preview fence")
        for e in details["evidence"]:
            require(e["evidence_id"] in result["input"]["content"] and e["payload_hash"] in result["input"]["content"],"missing canonical evidence")
        require(client.read_ticket(tid)==(ticket,followups),"GLPI business data changed")
    require(client.session is None,"session still open")
    denied(lambda: client._get(f"Ticket/{tid}",{"Session-Token":session}))
    require(read_context()==(core,details),"Core or context changed")
    return {"classification":"V3_NATIVE_GLPI_CANONICAL_PREVIEW_ONLY","result":"PASS","source_sha":sha,
            "run_id":rid,"incident_id":core["run"]["incident_id"],"ticket_id":tid,"followup_id":fid,
            "evidence_count":len(details["evidence"]),"preview_sha256":digest(result),
            "glpi_readback_unchanged":True,"core_readback_unchanged":True,"negative_auth":True,
            "closed_session_denied":True,"posted":False,"production_authorized":False,
            "enterprise_runtime_qualified":False,"model_inference_qualified":False,
            **({"evidence_refs":binding["evidence"],"dynamic_ingestion_bound":True} if binding else {})}


if __name__=="__main__":
    print(json.dumps(main(),sort_keys=True,indent=2))
