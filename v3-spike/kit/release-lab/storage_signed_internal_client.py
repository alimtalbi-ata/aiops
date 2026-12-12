"""Fixed internal read-only probe, executed in the admitted enterprise-owner image.

No arbitrary URLs, methods, redirects, raw response export, DB access or model calls.
The host receiver independently checks image, network, fresh daemon and container flags.
"""
import json
from http.client import HTTPConnection
from pathlib import Path
import re
import sys

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
SERVICES=(("core",810),("evidence",812),("twin",811))
ROUTE="/api/noc/runs/RUN-0000000000000000/storage-selection"

def need(ok):
    if not ok:
        raise ValueError("internal_transport_unverified")

def get(host,port,path,token=None):
    need((host,port) in SERVICES and (path=="/health" and token is None
         or host=="core" and path==ROUTE and (token is None or re.fullmatch(r"[a-f0-9]{64}",token))))
    connection=HTTPConnection(host,port,timeout=5)
    try:
        connection.request("GET",path,headers={} if token is None else {"Authorization":"Bearer "+token})
        response=connection.getresponse()
        need(response.status in (200,401,503))
        body=response.read(65537)
        need(0<len(body)<=65536)
        data=json.loads(body)
        need(type(data) is dict)
        return response.status,data
    finally:
        connection.close()

def probe(token):
    need(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token))
    health={}
    for role,port in SERVICES:
        status,body=get(role,port,"/health")
        need(status==200 and body.get("status")=="ok" and body.get("component")==role)
        health[role]=status
    status,body=get("core",810,ROUTE)
    need(status==401 and body.get("detail")=="invalid_noc_core_token")
    status,body=get("core",810,ROUTE,token)
    need(status==503 and body.get("detail")=="storage_selection_unavailable")
    return {"classification":"V3_STORAGE_INTERNAL_CLIENT_READBACK_ONLY","result":"PASS",
            "source_sha":SOURCE,"health":health,"missing_run_auth_status":401,
            "missing_run_authenticated_status":503,"requests":5,
            "incident_created":False,"model_inference_performed":False,
            "action_authorized":False,"production_authorized":False}

def main():
    try:
        need(Path("/lab/source-sha").read_text().strip()==SOURCE)
        raw=sys.stdin.buffer.read(65)
        need(len(raw)==64)
        print(json.dumps(probe(raw.decode("ascii")),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError):
        raise SystemExit("V3_STORAGE_INTERNAL_CLIENT_REJECTED") from None

if __name__=="__main__":
    main()
