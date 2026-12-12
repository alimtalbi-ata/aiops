"""Receiver-only bounded read of one Storage context within the signed LAB backend.
Return private JSON to the trusted coordinator, never upload this response.
No write, arbitrary path, model call, action or host port.
"""
import json
import re
import sys
from pathlib import Path
from http.client import HTTPConnection

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
OPS={"CORE":("core",810),"EVIDENCE":("evidence",812),"TWIN":("twin",811)}

def need(ok):
    if not ok: raise ValueError("unverified_storage_context")

def unique(rows):
    out={}
    for k,v in rows:
        need(k not in out);out[k]=v
    return out

def reject_constant(_):
    raise ValueError("nonfinite JSON")

def read(request):
    need(type(request) is dict and set(request)=={"operation","run_id","token"})
    op,rid,token=(request[k] for k in ("operation","run_id","token"))
    need(type(op) is str and op in OPS and type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",rid))
    need(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token))
    host,port=OPS[op]
    path={"CORE":"/api/noc/runs/"+rid+"/storage-selection",
          "EVIDENCE":"/api/evidence?run_id="+rid+"&limit=20","TWIN":"/api/twin/graph"}[op]
    headers={"Accept":"application/json","Connection":"close"}
    if op=="CORE": headers["Authorization"]="Bearer "+token
    c=HTTPConnection(host,port,timeout=5)
    try:
        c.request("GET",path,headers=headers)
        r=c.getresponse()
        need(r.status==200 and not r.headers.defects and not r.headers.get_all("Transfer-Encoding"))
        lengths=r.headers.get_all("Content-Length",[])
        need(len(lengths)<=1 and (not lengths or lengths[0].isascii() and lengths[0].isdecimal() and len(lengths[0])<=10 and int(lengths[0])<=65536))
        raw=r.read(65537)
        need(0<len(raw)<=65536 and (not lengths or len(raw)==int(lengths[0])))
        result=json.loads(raw,object_pairs_hook=unique,parse_constant=reject_constant)
        need(type(result) is dict)
        if op=="CORE":
            need(result.get("classification")=="V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY"
                 and all(result.get(k) is False for k in ("production_authorized","action_authorized","tenant_acl_qualified"))
                 and type(result.get("selection")) is dict and result["selection"].get("run_id")==rid)
        if op=="EVIDENCE":
            need(type(result.get("items")) is list and len(result["items"])==1
                 and type(result["items"][0]) is dict)
        if op=="TWIN":
            need(type(result.get("nodes")) is list and type(result.get("edges")) is list)
        return result
    finally:
        c.close()

def main():
    try:
        need(Path("/lab/source-sha").read_text().strip()==SOURCE)
        raw=sys.stdin.buffer.read(2049);need(0<len(raw)<=2048)
        out=json.dumps(read(json.loads(raw,object_pairs_hook=unique)),sort_keys=True,allow_nan=False)
        need(len(out.encode())<=65536);print(out)
    except Exception:
        raise SystemExit("V3_STORAGE_PRIVATE_CONTEXT_REJECTED") from None

if __name__=="__main__":main()
