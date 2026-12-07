"""Opt-in native private followup publication to an explicitly bound disposable GLPI.

Only the existing shared dynamic-ingestion CI contract can authorize this LAB
publication. Never changes ticket status, Core, Policy or remediation state.
"""
import hashlib
import html
import importlib
import json
import os
from pathlib import Path
import urllib.request

from glpi_rest import LabGLPI
from glpi_bridge import preview_ticket
from lab_context import dynamic_context

binding_api=importlib.import_module("incident-binding")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def main():
    require(os.getenv("V3_GLPI_PUBLISH_LAB_FOLLOWUP")=="1"
            and os.getenv("AIOPS_GLPI_DISPOSABLE")=="v3-glpi-ci"
            and not os.getenv("V3_GLPI_MEASURED_ARCHIVE")
            and os.getenv("V3_GLPI_MEASURED_CAMPAIGN","0")=="0",
            "explicit disposable publication required")
    binding=binding_api.load()
    require(binding is not None,"existing dynamic LAB binding required")
    root=Path(os.environ["RUNNER_TEMP"])/"glpi-proof"
    proof=json.loads((root/"receipt.json").read_text())
    fixture=json.loads(os.environ["AIOPS_GLPI_FIXTURE"])
    tid,fid=fixture["ticket_id"],fixture["followup_id"]
    rid,iid=binding["run_id"],binding["incident_id"]
    require(proof["classification"]=="V3_NATIVE_GLPI_CANONICAL_PREVIEW_ONLY"
            and proof["result"]=="PASS" and proof["source_sha"]==os.environ["GITHUB_SHA"]
            and proof["posted"] is False and proof["production_authorized"] is False
            and proof["dynamic_ingestion_bound"] is True
            and (proof["ticket_id"],proof["followup_id"],proof["run_id"],proof["incident_id"])==(tid,fid,rid,iid),
            "verified preview binding")

    def read_context():
        core,details=dynamic_context(int(os.environ["V3_GLPI_CORE_PORT"]),
            os.environ["V3_GLPI_CORE_READ_TOKEN"],rid,int(os.environ["V3_GLPI_TWIN_PORT"]),
            int(os.environ["V3_GLPI_EVIDENCE_PORT"]),binding["root"])
        return binding_api.verify_context(binding,core,details)

    core,details=read_context()
    with LabGLPI(int(os.environ["GLPI_LAB_PORT"]),os.environ["AIOPS_GLPI_APP_TOKEN"],
                 os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        ticket,followups=client.read_ticket(tid)
        require(ticket["name"]=="[SYNTHETIC] "+rid and iid in ticket["content"]
                and rid in ticket["content"] and int(ticket["status"])==1,"native bound new ticket")
        preview=preview_ticket(client,tid,fid,core,details,
                               synthetic_ticket_id=tid,synthetic_run_id=rid)
        require(digest(preview)==proof["preview_sha256"] and preview["posted"] is False
                and preview["production_authorized"] is False and preview["operational_decision"]=="DENY"
                and preview["input"]["is_private"]==1,"exact private preview")
        marker=preview["marker"]
        def matching(rows):
            return [r for r in rows if marker in html.unescape(str(r.get("content","")))]
        def verify(rows):
            matches=matching(rows)
            require(len(rows)==2 and len(matches)==1,"one private publication")
            row=matches[0]
            require(type(row.get("id")) is int and row["id"]!=fid
                    and row["itemtype"]=="Ticket" and row["items_id"]==tid
                    and int(row["is_private"])==1,"private native identity")
            body=html.unescape(row["content"])
            require(all(e["evidence_id"] in body and e["payload_hash"] in body
                        for e in binding["evidence"]),"native Evidence references")
            require([r for r in rows if r["id"]==fid]==[r for r in followups if r["id"]==fid],
                    "original question unchanged")
            return row["id"]
        existing=matching(followups)
        created=False
        if not existing:
            require(len(followups)==1 and followups[0]["id"]==fid,"unexpected initial followups")
            # Deliberately narrow POST. No generic write method, no retries after ambiguous failure.
            request=urllib.request.Request(client.base+"ITILFollowup",
                data=json.dumps({"input":preview["input"]}).encode(),method="POST",
                headers={"App-Token":client.app_token,"Session-Token":client.session,
                         "Content-Type":"application/json"})
            with client.opener.open(request,timeout=5) as response:
                raw=response.read(65537)
                require(response.status in (200,201) and len(raw)<=65536,"native publication response")
                returned=json.loads(raw)
                require(type(returned) is dict and type(returned.get("id")) is int
                        and returned["id"]>0,"native followup id")
            created=True
        after,rows=client.read_ticket(tid)
        published_id=verify(rows)
        if created:
            require(published_id==returned["id"],"POST/readback identity")
        require(all(after[k]==ticket[k] for k in ("id","name","content","status")),"ticket state unchanged")
    require(read_context()==(core,details),"canonical context unchanged")
    return {"classification":"V3_NATIVE_GLPI_PRIVATE_LAB_FOLLOWUP","result":"PASS",
            "source_sha":os.environ["GITHUB_SHA"],"run_id":rid,"incident_id":iid,
            "ticket_id":tid,"followup_id":published_id,"marker":marker,
            "created":created,"private":True,"evidence_count":len(binding["evidence"]),
            "core_readback_unchanged":True,"ticket_status_unchanged":True,
            "production_authorized":False,"operational_decision":"DENY"}

if __name__=="__main__":
    print(json.dumps(main(),sort_keys=True,indent=2))
