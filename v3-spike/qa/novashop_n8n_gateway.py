"""Read-only historical handoff for an isolated NovaShop n8n LAB.
No Core or GLPI credentials, no outbound requests, no execution routes.
"""
import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PREFIX="NOVASHOP_N8N_RECEIPT "
def require(ok):
    if not ok: raise ValueError("historical handoff rejected")

def unique(pairs):
    out={}
    for k,v in pairs:
        require(k not in out)
        out[k]=v
    return out

def load(raw,*,retained=False):
    require(0<len(raw)<=32768)
    d=json.loads(raw,object_pairs_hook=unique)
    require(type(d) is dict and set(d)=={"classification","source_sha","readback_sha256","tickets","action_authorized","production_authorized","operational_decision","root_cause"}| (set() if retained else {"ticket_inventory_ids"}))
    require(d["classification"]=="NOVASHOP_GLPI_HISTORICAL_LAB_HANDOFF" and d["action_authorized"] is False
            and d["production_authorized"] is False and d["operational_decision"]=="DENY" and d["root_cause"]=="UNKNOWN")
    require(re.fullmatch(r"[a-f0-9]{40}",d["source_sha"]) and re.fullmatch(r"[a-f0-9]{64}",d["readback_sha256"]))
    require(type(d["tickets"]) is list and len(d["tickets"])==3)
    by={}
    for t in d["tickets"]:
        b=t["binding"]; rid=b["run"]; scenario=b["scenario"]
        require(type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and rid not in by)
        require(t["title"]=="[SYNTHETIC] "+rid and t["status"]=="OPEN" and type(t["ticket_id"]) is int and t["ticket_id"]>0)
        require(re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",b["incident"]) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",b["evidence"]))
        require(all(re.fullmatch(r"[a-f0-9]{64}",v) for v in (b["evidence_sha256"],b["case_sha256"],t["content_sha256"])))
        by[rid]={"classification":"NOVASHOP_N8N_HISTORICAL_REFERENCE_ONLY","run_id":rid,
                 "incident_id":b["incident"],"scenario_id":scenario,"ticket_id":t["ticket_id"],
                 "evidence_id":b["evidence"],"evidence_sha256":b["evidence_sha256"],
                 "case_sha256":b["case_sha256"],"readback_sha256":d["readback_sha256"],
                 "root_cause":"UNKNOWN","operational_decision":"DENY","execution_submitted":False,
                 "action_authorized":False,"production_authorized":False}
    require({v["scenario_id"] for v in by.values()}=={"NOVASHOP_S3_DOWN","NOVASHOP_S3_LATENCY","NOVASHOP_S3_MEDIA_MISSING"})
    require(len({v["ticket_id"] for v in by.values()})==3 and len({v["incident_id"] for v in by.values()})==3)
    if not retained:
        inv=d["ticket_inventory_ids"]
        require(type(inv) is list and 3<=len(inv)<20 and all(type(i) is int and i>0 for i in inv) and inv==sorted(set(inv)) and {v["ticket_id"] for v in by.values()}<=set(inv))
    return by

def resolve(raw,by):
    require(0<len(raw)<=512)
    d=json.loads(raw,object_pairs_hook=unique)
    require(type(d) is dict and set(d)=={"run_id","synthetic","tenant"})
    require(d["synthetic"] is True and d["tenant"]=="synthetic-demo" and type(d["run_id"]) is str and d["run_id"] in by)
    return dict(by[d["run_id"]])

def handler(token,by,audit):
    require(re.fullmatch(r"[a-f0-9]{64}",token))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,status,body):
            raw=json.dumps(body,separators=(",",":")).encode()
            self.send_response(status);self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(raw)))
            self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            self.reply(200 if self.path=="/health" else 403,{"production_authorized":False})
        def do_POST(self):
            self.connection.settimeout(5)
            auth=self.headers.get_all("Authorization")
            if self.path!="/v3/lab/novashop/reference" or not auth or len(auth)!=1 or not hmac.compare_digest(auth[0],"Bearer "+token):
                print("NOVASHOP_N8N_REJECT AUTH",flush=True)
                self.reply(403,{"production_authorized":False});return
            # Keep JSON-only semantics; accept the standard UTF-8 media-type parameter.
            content=self.headers.get_all("Content-Type")
            if content not in (["application/json"],["application/json; charset=utf-8"],["application/json;charset=utf-8"]) or self.headers.get_all("Transfer-Encoding") is not None:
                print("NOVASHOP_N8N_REJECT CONTENT_TYPE",flush=True)
                self.reply(400,{"production_authorized":False});return
            try:
                phase="LENGTH"
                lengths=self.headers.get_all("Content-Length")
                require(lengths is not None and len(lengths)==1 and re.fullmatch(r"[1-9][0-9]{0,2}",lengths[0]))
                n=int(lengths[0]);require(n<=512)
                raw=self.rfile.read(n);require(len(raw)==n)
                phase="BODY"
                result=resolve(raw,by)
            except Exception:
                print("NOVASHOP_N8N_REJECT "+phase,flush=True)
                self.reply(400,{"production_authorized":False});return
            self.reply(200,result);audit(result)
    return Handler

if __name__=="__main__":
    require(os.getuid()!=0 and os.environ.get("NOVASHOP_REFERENCE_LAB")=="1")
    with Path("/lab/handoff.json").open("rb") as f: by=load(f.read(32769),retained=os.environ.get("NOVASHOP_RETAINED_ARCHIVE")=="1")
    ThreadingHTTPServer(("0.0.0.0",8188),handler(os.environ["N8N_REFERENCE_TOKEN"],by,
        lambda r:print(PREFIX+json.dumps(r,sort_keys=True),flush=True))).serve_forever()
