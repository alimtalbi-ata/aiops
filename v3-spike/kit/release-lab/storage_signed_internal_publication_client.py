"""Fixed, one-shot synthetic publication transport inside the signed Owner.
Only used by a fresh hosted LAB receiver. No Policy, Worker or other routes.
"""
import json
from pathlib import Path
import re
import sys
from http.client import HTTPConnection

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
RUN=r"RUN-[A-F0-9]{16}"
EVD=r"EVD-[A-F0-9]{16}"
BIND={"scenario_id","sim_run_id","simulator_instance","revision","profile","target","input_sha256","classification"}

def need(ok):
    if not ok: raise ValueError("unverified_storage_publication")

def route(port,path,doc):
    need(type(port) is int and type(path) is str)
    if port==18141:
        host,remote="core",810
        if doc is None:
            need(re.fullmatch(r"/api/noc/runs/"+RUN+r"/storage-selection",path))
        elif path=="/api/incidents":
            need(type(doc) is dict and set(doc)=={"external_id","title","severity","source","synthetic","payload"}
                 and re.fullmatch(r"CI-STORAGE-NATIVE-[a-f0-9]{32}",doc["external_id"])
                 and doc["title"]=="Synthetic Storage native service QA" and doc["severity"]=="P3"
                 and doc["source"]=="aiops-storage-sim-lab/v1" and doc["synthetic"] is True
                 and type(doc["payload"]) is dict and set(doc["payload"])==BIND
                 and doc["payload"]["classification"]=="V3_STORAGE_LAB_CORE_BINDING_V1"
                 and doc["payload"]["scenario_id"]=="SAN_REPLICATION_LAG" and doc["payload"]["target"]=="lab-array-01")
        else:
            need(path=="/api/runs" and type(doc) is dict and set(doc)=={"mode","scenario_id","incident_id","idempotency_key"}
                 and doc["mode"]=="DEMO" and doc["scenario_id"]=="SAN_REPLICATION_LAG"
                 and re.fullmatch(r"INC-[A-Za-z0-9-]{1,90}",doc["incident_id"])
                 and re.fullmatch(r"ci-storage-native:[a-f0-9]{32}",doc["idempotency_key"]))
    elif port==18142:
        host,remote="evidence",812
        if doc is None:need(re.fullmatch(r"/api/evidence/"+EVD,path))
        else:
            need(path=="/api/evidence" and type(doc) is dict and set(doc)=={"source","external_id","observed_at","claim","confidence","provenance","payload"}
                 and doc["confidence"]==1 and doc["claim"]=="Synthetic storage simulator observation; not a diagnosis or physical verification"
                 and type(doc["provenance"]) is dict and doc["provenance"]["synthetic"] is True
                 and re.fullmatch(RUN,doc["provenance"]["run_id"])
                 and type(doc["payload"]) is dict and doc["payload"]["run_id"]==doc["provenance"]["run_id"]
                 and doc["payload"]["physical_io_verified"] is doc["payload"]["production_authorized"] is False
                 and doc["payload"]["candidate_incident_type"]=="SAN_REPLICATION_LAG")
    else:raise ValueError("foreign port")
    return host,remote,"GET" if doc is None else "POST"

def request(req):
    need(type(req) is dict and set(req)=={"port","path","doc","token"})
    port,path,doc,token=(req[k] for k in ("port","path","doc","token"))
    need(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token))
    host,remote,method=route(port,path,doc)
    headers={"Accept":"application/json","Connection":"close"}
    if host=="core":headers["Authorization"]="Bearer "+token
    body=None if doc is None else json.dumps(doc,allow_nan=False).encode()
    if body is not None:
        need(len(body)<=65536);headers["Content-Type"]="application/json"
    c=HTTPConnection(host,remote,timeout=5)
    try:
        c.request(method,path,body=body,headers=headers)
        r=c.getresponse()
        need(r.status==200 and not r.headers.defects and not r.headers.get_all("Transfer-Encoding"))
        lengths=r.headers.get_all("Content-Length",[])
        need(len(lengths)<=1 and (not lengths or lengths[0].isascii() and lengths[0].isdecimal() and len(lengths[0])<=10 and int(lengths[0])<=65536))
        raw=r.read(65537)
        need(0<len(raw)<=65536 and (not lengths or len(raw)==int(lengths[0])))
        result=json.loads(raw);need(type(result) is dict)
        return result
    finally:c.close()

def main():
    try:
        need(Path("/lab/source-sha").read_text().strip()==SOURCE)
        raw=sys.stdin.buffer.read(131073);need(0<len(raw)<=131072)
        out=json.dumps(request(json.loads(raw)),sort_keys=True,allow_nan=False)
        need(len(out.encode())<=65536);print(out)
    except Exception:raise SystemExit("V3_STORAGE_PRIVATE_PUBLICATION_REJECTED") from None

if __name__=="__main__":main()
