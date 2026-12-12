"""Publish only the three verified historical NovaShop S3 Runs to disposable GLPI.
No production endpoint, ticket status changes, followups, automatic retries or action.
"""
import argparse
import html
import json
import os
from pathlib import Path
import re
from urllib.request import Request
from novashop_twin_campaign import readback
from glpi_rest import LabGLPI
from novashop_ai_review import candidate
from enterprise_context import digest

class DisposableTicketWriter(LabGLPI):
    def __init__(self,port,app,user):
        if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
            or os.environ.get("COMPOSE_PROJECT_NAME")!="v3-glpi-ci"
            or os.environ.get("AIOPS_GLPI_DISPOSABLE")!="v3-glpi-ci"
            or port!=18080):
            raise ValueError("isolated native GLPI CI only")
        super().__init__(port,app,user)

    def list_tickets(self):
        if not self.session: raise ValueError("session required")
        rows=self._get("Ticket?range=0-19",{"Session-Token":self.session})
        if type(rows) is not list or len(rows)>=20 or any(type(x.get("id")) is not int or x["id"]<=0 or type(x.get("name")) is not str for x in rows):
            raise ValueError("bounded disposable ticket inventory required")
        return rows

    def create_once(self,title,content):
        if not self.session or not re.fullmatch(r"\[SYNTHETIC\] RUN-[A-F0-9]{16}",title):
            raise ValueError("explicit synthetic marker required")
        if not isinstance(content,str) or not 1<=len(content)<=2048 or not content.isascii():
            raise ValueError("bounded ASCII ticket content required")
        body=json.dumps({"input":{"name":title,"content":content,"entities_id":0,"type":1,
                                  "status":1,"urgency":3,"impact":3,"priority":3}}).encode()
        req=Request(self.base+"Ticket",data=body,headers={"App-Token":self.app_token,"Session-Token":self.session,
                                                        "Content-Type":"application/json"},method="POST")
        # No retry if the outcome is uncertain; a later explicit read reconciles the marker.
        with self.opener.open(req,timeout=10) as response:
            raw=response.read(65537)
            if response.status not in (200,201) or len(raw)>65536: raise ValueError("unverified creation response")
        row=json.loads(raw)
        if type(row) is not dict or type(row.get("id")) is not int or row["id"]<=0:
            raise ValueError("unverified ticket identifier")
        return row["id"]

def project(case):
    item,reference=candidate(case)
    run=case["run"]
    title="[SYNTHETIC] "+run["run_id"]
    fields={"incident":run["incident_id"],"scenario":item["scenario_id"],"run":run["run_id"],
            "evidence":reference,"evidence_sha256":case["evidence"][0]["payload_hash"],
            "sample":item["sample"],"comparison":item["comparison"],"threshold":item["threshold"],
            "unit":item["unit"],"case_sha256":digest(case)}
    # Fixed scalar values only; no model output or user-provided HTML.
    content="NOVASHOP_S3_LAB_HISTORICAL | "+" | ".join(f"{k}={v}" for k,v in fields.items())+" | RCA=UNKNOWN | POLICY=DENY | NO_ACTION"
    return title,content,fields

def verify_ticket(client,tid,title,content):
    ticket,followups=client.read_ticket(tid)
    observed=html.unescape(str(ticket.get("content","")))
    if (ticket.get("name")!=title or int(ticket.get("status",0))!=1
        or int(ticket.get("entities_id",-1))!=0 or int(ticket.get("is_deleted",0))!=0
        or content not in observed or followups!=[]):
        raise ValueError("GLPI historical ticket binding mismatch")
    return followups


def publish(client,canonical,*,allow_create):
    if (canonical["classification"]!="NOVASHOP_HISTORICAL_PHYSICAL_EVIDENCE_AND_MODELED_TWIN"
        or canonical["action_authorized"] is not False or canonical["production_authorized"] is not False
        or canonical["live_recovery_attested"] is not False or len(canonical["cases"])!=3):
        raise ValueError("unverified historical receipt")
    # Validate the entire batch before any ticket POST. A malformed third case
    # must not leave the first two tickets behind.
    projections=[project(case) for case in canonical["cases"]]
    if (len({title for title,_,_ in projections})!=3
        or {fields["scenario"] for _,_,fields in projections}!={
            "NOVASHOP_S3_DOWN","NOVASHOP_S3_MEDIA_MISSING","NOVASHOP_S3_LATENCY"}
        or len({fields["incident"] for _,_,fields in projections})!=3
        or len({fields["evidence"] for _,_,fields in projections})!=3):
        raise ValueError("distinct canonical S3 cases required")
    inventory=client.list_tickets()
    selected={title:[r for r in inventory if r["name"]==title] for title,_,_ in projections}
    if any(len(rows)>1 for rows in selected.values()):
        raise ValueError("ambiguous GLPI Run binding")
    if not allow_create and any(not rows for rows in selected.values()):
        raise ValueError("ticket unavailable during readback")
    # Validate pre-existing matches before any creation.
    for title,content,_ in projections:
        if selected[title]:
            verify_ticket(client,selected[title][0]["id"],title,content)
    results=[]
    for title,content,fields in projections:
        rows=[r for r in client.list_tickets() if r["name"]==title]
        if rows!=selected[title]:
            raise ValueError("GLPI inventory changed before publication")
        if not rows:
            if not allow_create: raise ValueError("ticket unavailable during readback")
            tid=client.create_once(title,content)
        else: tid=rows[0]["id"]
        matches=[r for r in client.list_tickets() if r["name"]==title]
        if len(matches)!=1 or matches[0]["id"]!=tid: raise ValueError("ticket identity mismatch")
        followups=verify_ticket(client,tid,title,content)
        results.append({"ticket_id":tid,"title":title,"status":"OPEN","binding":fields,
                        "content_sha256":digest(content),"followup_count":len(followups)})
    if len({r["ticket_id"] for r in results})!=3: raise ValueError("distinct tickets required")
    inventory=sorted(r["id"] for r in client.list_tickets())
    if len(set(inventory))!=len(inventory) or not {r["ticket_id"] for r in results}<=set(inventory):
        raise ValueError("invalid GLPI inventory")
    return {"classification":"NOVASHOP_GLPI_HISTORICAL_LAB_HANDOFF","source_sha":canonical["source_sha"],
            "readback_sha256":digest(canonical),"tickets":results,"ticket_inventory_ids":inventory,"root_cause":"UNKNOWN",
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("publish","readback"))
    p.add_argument("--campaign",required=True)
    p.add_argument("--latency-campaign",required=True)
    p.add_argument("--receipt",required=True)
    args=p.parse_args()
    action=args.mode
    args.mode="readback"
    # Keep GLPI project scoped to its own compose invocations only.
    project_name=os.environ.pop("COMPOSE_PROJECT_NAME",None)
    try: canonical=readback(args)
    finally:
        if project_name is not None: os.environ["COMPOSE_PROJECT_NAME"]=project_name
    if canonical!=json.loads(Path(args.receipt).read_text()): raise ValueError("canonical receipt mismatch")
    with DisposableTicketWriter(int(os.environ["GLPI_LAB_PORT"]),os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        result=publish(client,canonical,allow_create=action=="publish")
        if publish(client,canonical,allow_create=False)!=result: raise ValueError("immediate GLPI readback mismatch")
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__=="__main__": main()
