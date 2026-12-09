"""Read-only E17 handoff for a disposable native n8n workflow.

This is NOT the existing n8n incident intake. It projects the already
reconciled E17 Run without issuing another Core command, creating a Run,
or submitting a Worker execution. No backend credentials in n8n.
"""
import hmac
import json
import re
from http.server import BaseHTTPRequestHandler
from named_e17_glpi_projection import project, digest, require

WORKFLOW="V3E17HANDOFF0001"
CREDENTIAL="V3E17READONLY001"
NAME="E17 LAB read-only handoff"
TRIGGER="Manual LAB trigger"
READER="Read verified E17 dossier"


def prepare(core,report,source,token):
    require(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token),"isolated read token")
    # Reuse the canonical validation of terminal identity, receipt digests,
    # Evidence, measured recovery and the DENY / no-Learn boundary.
    validated=project(core,report,source)
    q=core["receipt"]
    v=report["verification"]["verification"]
    rid=validated["run_id"]
    receipt={"classification":"V3_E17_N8N_TERMINAL_HANDOFF",
             "source_sha":source,"run_id":rid,"incident_id":validated["incident_id"],
             "comparison_run_id":q["comparison_run_id"],"core_status":"RESOLVED",
             "core_version":4,"verify_status":"RECOVERED",
             "median_ms":{k:v["measurements"][k+"_ms"] for k in ("baseline","incident","recovery")},
             "evidence_count":sum(len(rows) for rows in q["evidence"].values()),
             "verify_sha256":q["verify_sha256"],"core_readback_sha256":validated["core_readback_sha256"],
             "action_receipt_sha256":q["action_receipt_sha256"],
             "operational_decision":"DENY","root_cause":"UNKNOWN","learn":"PENDING",
             "handoff_only":True,"execution_submitted":False,"action_authorized":False,
             "production_authorized":False}
    receipt["handoff_sha256"]=digest(receipt)
    credentials=[{"id":CREDENTIAL,"name":NAME,"type":"httpHeaderAuth",
                  "data":{"name":"Authorization","value":"Bearer "+token}}]
    # The reviewed native intake uses the same manualTrigger/httpRequest pair.
    # This separate workflow deliberately uses GET and cannot call Core.
    workflow={"id":WORKFLOW,"name":NAME,"active":False,
              "nodes":[{"parameters":{},"id":"e17-trigger","name":TRIGGER,
                        "type":"n8n-nodes-base.manualTrigger","typeVersion":1,"position":[0,0]},
                       {"parameters":{"method":"GET","url":"http://e17-handoff:8188/v3/lab/runs/"+rid,
                                      "authentication":"genericCredentialType","genericAuthType":"httpHeaderAuth",
                                      "options":{"timeout":30000}},
                        "id":"e17-read","name":READER,"type":"n8n-nodes-base.httpRequest",
                        "typeVersion":4.2,"position":[260,0],
                        "credentials":{"httpHeaderAuth":{"id":CREDENTIAL,"name":NAME}}}],
              "connections":{TRIGGER:{"main":[[{"node":READER,"type":"main","index":0}]]}},
              "settings":{"executionOrder":"v1","saveDataErrorExecution":"none",
                          "saveDataSuccessExecution":"none","saveManualExecutions":False}}
    return receipt,credentials,[workflow]


def handler(receipt,token):
    """Serve a frozen terminal projection on one exact path. No Core client."""
    require(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token),"isolated read token")
    require(receipt["classification"]=="V3_E17_N8N_TERMINAL_HANDOFF"
            and receipt["handoff_only"] is True and receipt["production_authorized"] is False
            and receipt["execution_submitted"] is False and receipt["action_authorized"] is False
            and receipt["operational_decision"]=="DENY"
            and re.fullmatch(r"RUN-[A-F0-9]{16}",receipt["run_id"])
            and receipt["handoff_sha256"]==digest({k:v for k,v in receipt.items() if k!="handoff_sha256"}),
            "invalid frozen handoff")
    raw=json.dumps(receipt,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    require(len(raw)<=8192,"bounded terminal projection")
    path="/v3/lab/runs/"+receipt["run_id"]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,status,body):
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def deny(self):
            self.reply(403,b'{"production_authorized":false}')
        def do_GET(self):
            self.connection.settimeout(8)
            auth=self.headers.get_all("Authorization")
            if self.path!=path or not auth or len(auth)!=1 or not hmac.compare_digest(auth[0],"Bearer "+token):
                self.deny()
                return
            self.reply(200,raw)
        do_POST=do_PUT=do_PATCH=do_DELETE=do_HEAD=do_OPTIONS=do_TRACE=do_CONNECT=deny
    return Handler


def validate_readback(receipt,observed,before,after):
    """Caller supplies independent SQL projections before/after native n8n."""
    require(observed==receipt,"foreign n8n readback")
    require(before==after,"canonical runtime changed during read-only handoff")
    return {"classification":"V3_E17_N8N_HANDOFF_RECEIPT_CROSSCHECK",
            "source_sha":receipt["source_sha"],"run_id":receipt["run_id"],
            "handoff_sha256":receipt["handoff_sha256"],"workflow_id":WORKFLOW,
            "canonical_unchanged":True,"production_authorized":False}
