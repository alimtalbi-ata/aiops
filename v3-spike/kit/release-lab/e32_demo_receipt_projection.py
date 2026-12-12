"""Project only measured, bounded presentation facts from a completed private Owner.
Never publish raw model output, raw Verify payload, credentials or new authority.
A missing or invalid sidecar is reported separately, never replaced with synthetic values.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from datetime import datetime

SOURCE="d482ff8405a3acca208f6e854a6483528a4c061a"
PHASES=("baseline","incident","after")
ROLES=("ANALYST","CRITIC")
MODELS=("qwen2.5:0.5b-instruct","qwen2.5:7b-instruct")
HEX=r"[a-f0-9]{64}"
def need(ok):
    if not ok: raise ValueError("unverified_demo_projection")
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def match(v,p):
    return type(v) is str and re.fullmatch(p,v) is not None
def read(path):
    with Path(path).open("rb") as f:raw=f.read(262145)
    need(0<len(raw)<=262144)
    def unique(rows):
        out={}
        for k,v in rows:
            need(k not in out);out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique)
def project(owner,joined):
    need(joined.get("classification")=="E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY"
         and joined.get("source_sha")==owner.get("source_sha")==SOURCE
         and owner.get("classification")=="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY"
         and owner.get("result")=="OWNER_WINDOW_CLOSED"
         and owner.get("production_authorized") is joined.get("production_authorized") is False
         and owner.get("recipe_expected_verdict")==joined.get("component_verdict") in ("RECOVERED","NOT_RECOVERED"))
    h=owner["owner_handoff"]
    for k,p in (("run_id",r"RUN-[A-F0-9]{16}"),("incident_id",r"INC-CI-INGEST-[a-f0-9]{32}"),
                ("target_id",r"[a-f0-9]{32}"),("review_id",r"PAI-[a-f0-9]{32}")):
        need(match(joined[k],p) and joined[k]==h[k])
    need(match(joined["verify_record_sha256"],HEX))
    out={"classification":"E32_DEMO_PRESENTATION_ONLY","source_sha":SOURCE,
         "run_id":joined["run_id"],"incident_id":joined["incident_id"],"review_id":joined["review_id"],
         "verify_record_sha256":joined["verify_record_sha256"],"model_receipts":{"result":"NOT_AVAILABLE","items":[]},
         "measurement_windows":{"result":"NOT_AVAILABLE","items":[]},"continuous_series":False,
         "action_authorized":False,"production_authorized":False}
    try:
        attempts=owner["review_attempts"]
        need(type(attempts) is list and len(attempts)==1 and attempts[0]["review_id"]==h["review_id"]
             and attempts[0]["incident_type"]=="CACHE_CONNECTION_FAILURE" and attempts[0]["state"]=="OBSERVATION_SUPPORTED")
        calls=attempts[0]["invocations"];need(type(calls) is list and len(calls)==2)
        clean=[]
        for c,role,model in zip(calls,ROLES,MODELS):
            need(c["role"]==role and c["model"]==model and c["status"]=="VALIDATED" and c["prompt_version"]=="E32_V1"
                 and type(c["request_count"]) is int and c["request_count"]==1 and type(c["retry_count"]) is int and c["retry_count"]==0
                 and type(c["latency_ms"]) in (int,float) and math.isfinite(c["latency_ms"]) and 0<=c["latency_ms"]<=86400000
                 and c["provider_identity_attested"] is False)
            tokens=("prompt_tokens","completion_tokens","total_tokens")
            need(c["usage_source"]=="provider_reported" and all(type(c[k]) is int and 0<=c[k]<=10**9 for k in tokens)
                 and c["total_tokens"]==c["prompt_tokens"]+c["completion_tokens"]
                 or c["usage_source"]=="unavailable" and all(c[k] is None for k in tokens))
            clean.append({k:c[k] for k in ("role","model","status","prompt_version","latency_ms","request_count","retry_count","usage_source",*tokens)})
        out["model_receipts"]={"result":"PASS","items":clean,"state":"OBSERVATION_SUPPORTED","provider_identity_attested":False}
    except (ValueError,TypeError,KeyError):pass
    try:
        side=owner["measurement_window_readback"]
        need(side["result"]=="PASS" and type(side["projection"]) is dict)
        p=side["projection"]
        need(set(p)=={"classification","source_sha","run_id","incident_id","target_id","verify_record_sha256","windows",
                     "continuous_series","production_authorized","projection_sha256"}
             and p["classification"]=="E32_LAB_VERIFY_MEASUREMENT_WINDOWS_ONLY"
             and p["continuous_series"] is p["production_authorized"] is False
             and all(p[k]==joined[k] for k in ("source_sha","run_id","incident_id","target_id","verify_record_sha256"))
             and digest({k:v for k,v in p.items() if k!="projection_sha256"})==p["projection_sha256"])
        rec=owner["owner_verify"]["verification"]
        need(rec["record_sha256"]==joined["verify_record_sha256"]==digest(rec["record"]))
        samples=rec["record"]["verification"]["measurements"]
        windows=p["windows"];need(type(windows) is list and len(windows)==3)
        prior=None
        for phase,w in zip(PHASES,windows):
            need(set(w)=={"phase","started_at_utc","ended_at_utc","attempts","successes","probe_sha256"}
                 and w["phase"]==phase and type(w["attempts"]) is int and w["attempts"]==5
                 and type(w["successes"]) is int and w["successes"]==joined["probe_successes"][phase]==samples[phase]["successes"]
                 and w["probe_sha256"]==digest(samples[phase]))
            for k in ("started_at_utc","ended_at_utc"):
                need(match(w[k],r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{9}Z"))
                datetime.fromisoformat(w[k])
            need(w["started_at_utc"]<=w["ended_at_utc"] and (prior is None or prior<=w["started_at_utc"]))
            prior=w["ended_at_utc"]
        out["measurement_windows"]={"result":"PASS","items":windows,"projection_sha256":p["projection_sha256"]}
    except (ValueError,TypeError,KeyError):pass
    return out
def main():
    owner,joined,dest=sys.argv[1:]
    try:out=project(read(owner),read(joined))
    except (OSError,ValueError,TypeError,KeyError):
        out={"classification":"E32_DEMO_PRESENTATION_ONLY","result":"NOT_AVAILABLE","production_authorized":False}
    with Path(dest).open("x") as f:json.dump(out,f,sort_keys=True,allow_nan=False)
if __name__=="__main__":main()
