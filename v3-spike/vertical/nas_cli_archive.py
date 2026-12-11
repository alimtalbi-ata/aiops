"""Read-only LAB diagnosis grounded in measured CLI, not an AI or action decision."""
from datetime import datetime
import json

from nas_wire_verify import FIXTURE, PROFILES, PROTOCOLS, ROOT, RUN, SHA, canonical, digest, match, require

SOURCE="lab-nas-cli-archive"
ORIGINAL_SHA="ce17813aa1d9cfbbe20f7379a374192a8d684f0d8da9f60dccc47e2c03e336da"
ORIGINAL_ARTIFACT=16516934125
PHASES=("baseline","fault","still_down","recovered")
CODES={
    "READ_OK":0, "CLIENT_NAME_UNRESOLVED":10, "SMB_TARGET_NOT_FOUND":1,
    "CLIENT_DEADLINE":124,
}
WITNESS={"ontap-nas":("nfs","SERVICE_STOP","CLIENT_NAME_UNRESOLVED"),
         "flashblade":("smb","SERVICE_STOP","SMB_TARGET_NOT_FOUND"),
         "powerscale":("smb","PROCESS_STALL","CLIENT_DEADLINE")}


def time(v):
    require(match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z",v),"bad CLI timestamp")
    return datetime.fromisoformat(v)


def validate(meta, probes):
    require(set(meta)=={"r","v","p","m","h"} and meta["h"]==ORIGINAL_SHA and match(RUN,meta["r"])
            and meta["v"] in PROFILES and (meta["p"],meta["m"])==WITNESS[meta["v"]][:2],
            "foreign NAS source")
    require(len(probes)==8,"missing NAS CLI samples")
    stamps=[]
    for i,c in enumerate(probes):
        phase,proto=PHASES[i//2],PROTOCOLS[i%2]
        require(set(c)=={"i","a","x","d","s","e","k"} and type(c["i"]) is int and c["i"]==i
                and all(match(SHA,c[j]) for j in ("s","e")) and type(c["x"]) is int
                and type(c["d"]) is int and 0<c["d"]<=8_000_000_000,"bad CLI sample")
        stamps.append(time(c["a"]))
        expected=WITNESS[meta["v"]][2] if phase in ("fault","still_down") and proto==meta["p"] else "READ_OK"
        require(c["k"]==expected and c["x"]==CODES[expected] and
                (c["s"]==FIXTURE)==(expected=="READ_OK"),"CLI symptom mismatch")
    require(all(a<b for a,b in zip(stamps,stamps[1:]))
            and (stamps[-1]-stamps[0]).total_seconds()<=180,"CLI chronology")
    return WITNESS[meta["v"]][2]


def rows_for(meta,probes):
    validate(meta,probes)
    h=digest([meta,probes])
    out=[]
    for i,rec in enumerate([meta,*probes]):
        message=canonical(rec)
        require(len(message)<=256,"CLI event too long")
        out.append({"id":f"nas-cli-{h[:32]}-{i}","kind":"event","source":SOURCE,"resource":ROOT,
                    "tenant":"synthetic-demo","synthetic":True,"severity":"critical" if i in (3,4) else "warning",
                    "enterprise":{"asset_id":ROOT,"occurred_at":probes[max(0,i-1)]["a"][:19]+"Z","message":message}})
    return h,out


def read_archive(rows,root):
    require(root==ROOT and len(rows)==9,"wrong NAS CLI evidence inventory")
    records,ids,stamps={},{},{}
    for row in rows:
        sig=row["signal"]
        require(set(sig)=={"event_id","source","sha256","enterprise"} and sig["source"]=="event:"+SOURCE
                and match(SHA,sig["sha256"]),"foreign NAS CLI Evidence")
        e=sig["enterprise"]
        require(set(e)=={"asset_id","occurred_at","message"} and e["asset_id"]==root and len(e["message"])<=256,"wrong CLI scope")
        v=json.loads(e["message"])
        require(type(v) is dict and canonical(v)==e["message"],"invalid CLI evidence")
        if "i" in v:
            require(type(v["i"]) is int and 0<=v["i"]<8,"invalid CLI index")
        i=v["i"]+1 if "i" in v else 0
        require(i not in records,"duplicate CLI evidence")
        records[i],ids[i],stamps[i]=v,sig["event_id"],e["occurred_at"]
    require(set(records)==set(range(9)),"incomplete CLI evidence")
    meta,*probes=(records[i] for i in range(9))
    symptom=validate(meta,probes)
    h=digest([meta,probes])
    require(all(ids[i]==f"nas-cli-{h[:32]}-{i}" and stamps[i]==probes[max(0,i-1)]["a"][:19]+"Z"
                for i in range(9)),"CLI archive identity changed")
    observations=[{"phase":PHASES[i//2],"protocol":PROTOCOLS[i%2],"observed_at":p["a"],"exit_code":p["x"],
                   "elapsed_ns":p["d"],"stdout_sha256":p["s"],"stderr_sha256":p["e"],"observation":p["k"]}
                  for i,p in enumerate(probes)]
    return {"incident_type":"NAS_PROTOCOL_UNAVAILABLE", "archive_kind":"HISTORICAL_NAS_CLI_DIAGNOSIS",
            "sim_run_id":meta["r"],"profile":meta["v"],"affected_protocol":meta["p"],"receipt_sha256":h,
            "source_artifact_id":ORIGINAL_ARTIFACT,"source_zip_sha256":ORIGINAL_SHA,
            "observations":observations,"client_symptom":symptom,"other_protocol_read_success":True,
            "lab_intervention_witness":meta["m"],"lab_witness_source":"DISPOSABLE_CONTAINER_STATE",
            "first_verification":"NOT_RECOVERED","final_verification":"RECOVERED",
            "root_cause":"UNKNOWN","causality_established":False,"ai_inference_performed":False,
            "fresh_post_action_observation":False,"worker_action_verified":False,"learn_eligible":False,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}
