"""Opt-in Policy authority for the isolated E17 LAB only.

No public grant, no HITL impersonation. Policy reloads canonical Core/Evidence
itself and requests the fresh persisted proposal from the fixed target owner.
The private Policy volume is distinct from the target audit volume.
"""
import hmac
import http.client
import json
import os
from pathlib import Path
import sqlite3
import stat
from .lab_admission_journal import AdmissionJournal
from .lab_autonomy import digest, matches

PROFILE="E17_DISPOSABLE_LAB_V1"
ROOT=Path("/var/lib/aiops-lab-policy")
ISSUE="/internal/lab-autonomy/issue"
CONSUME="/internal/lab-autonomy/consume"

def checked_context(admission, read_run, read_evidence):
    p=admission["plan"]
    if p["state"]!="PROPOSED":return admission
    if digest(p)!=admission["plan_sha256"]:raise ValueError("changed plan")
    expected={}
    for e in p["observed_evidence"]:
        rid=e["run_id"]
        if not matches(rid,r"RUN-[A-F0-9]{16}") or not matches(e["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}"):
            raise ValueError("invalid run scope")
        group=expected.setdefault(rid,{})
        if e["evidence_id"] in group:raise ValueError("duplicate reference")
        group[e["evidence_id"]]=e
    if len(expected)!=2 or p["run_id"] not in expected:raise ValueError("two bound runs required")
    incident_ids=set()
    for rid,refs in expected.items():
        run=read_run(rid)["run"]
        inc=run["incident_id"]
        if (run["run_id"]!=rid or run["mode"]!="DEMO" or run["scenario_id"]!="CI-INGEST"
                or run["status"]!="CREATED" or inc in incident_ids):
            raise ValueError("foreign or inactive Core run")
        incident_ids.add(inc)
        target=rid==p["run_id"]
        if target and inc!=p["incident_id"]:raise ValueError("incident mismatch")
        items=read_evidence(rid)["items"]
        if type(items) is not list or not 1<=len(items)<20:raise ValueError("incomplete Evidence")
        observed={}
        resource="NODE-CI-ROOT" if target else "NODE-CI-ENT-APP-PAY"
        for e in items:
            eid=e["evidence_id"]
            payload=e["payload"]
            if (not matches(eid,r"EVD-[A-F0-9]{16}") or eid in observed
                    or e["source"]!="v3-synthetic-ingestion"
                    or e["provenance"]["synthetic"] is not True or e["provenance"]["run_id"]!=rid
                    or payload["run_id"]!=rid or payload["incident_id"]!=inc
                    or payload["resource"]!=resource or digest(payload)!=e["payload_hash"]):
                raise ValueError("foreign or corrupt Evidence")
            observed[eid]={"evidence_id":eid,"payload_hash":e["payload_hash"],"run_id":rid,"incident_id":inc}
        if observed!=refs:raise ValueError("canonical Evidence changed")
        if target:
            binding=[{"evidence_id":eid,"payload_hash":observed[eid]["payload_hash"]} for eid in sorted(observed)]
            if digest([inc,rid,binding])!=p["target_context_sha256"]:raise ValueError("target context mismatch")
    return admission

def request_json(host,port,path,token,body=None):
    conn=http.client.HTTPConnection(host,port,timeout=5)
    try:
        conn.request("GET" if body is None else "POST",path,body=None if body is None else json.dumps(body),
                     headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        response=conn.getresponse()
        raw=response.read(65537)
        if response.status!=200 or len(raw)>65536:raise ValueError("authority input unavailable")
        return json.loads(raw)
    finally:conn.close()

def secrets_from(env):
    names=("V3_LAB_POLICY_ISSUER_TOKEN","V3_LAB_POLICY_CONSUMER_TOKEN","V3_LAB_POLICY_CONTEXT_TOKEN")
    values=tuple(env.get(n,"") for n in names)
    internal=env.get("AIOPS_INTERNAL_TOKEN","")
    if (not all(matches(v,r"[a-f0-9]{64}") for v in values) or len(set(values))!=3
            or internal in values or not 32<=len(internal)<=256 or not internal.isascii()
            or any(ord(c)<33 or ord(c)>126 for c in internal)):
        raise ValueError("distinct deployment credentials required")
    return (*values,internal)

def private_connect():
    info=ROOT.lstat()
    if ROOT.resolve()!=ROOT or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError("private Policy volume required")
    db=ROOT/"admissions.sqlite3"
    try:
        fd=os.open(db,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
    except FileExistsError:pass
    info=db.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode&0o077:
        raise ValueError("private Policy database required")
    return sqlite3.connect(db,timeout=5)

def build_journal(context_token,core_token):
    def load(review_id):
        if not matches(review_id,r"AI-[a-f0-9]{32}"):raise ValueError("invalid review")
        admission=request_json("e17-target",816,"/internal/e17/admission-input",context_token,{"review_id":review_id})
        if admission.get("review_id")!=review_id:raise ValueError("foreign review")
        return checked_context(admission,
            lambda rid:request_json("core",810,"/api/runs/"+rid,core_token),
            lambda rid:request_json("evidence",812,"/api/evidence?run_id="+rid+"&limit=20",core_token))
    return AdmissionJournal(private_connect,load,lambda:os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE)

def dispatch(path,authorization,raw,*,env=None,factory=build_journal):
    env=os.environ if env is None else env
    denied={"operational_decision":"DENY","production_authorized":False}
    if env.get("AIOPS_LAB_AUTONOMY_PROFILE")!=PROFILE or path not in (ISSUE,CONSUME):
        return 404,denied
    try:issuer,consumer,context,core=secrets_from(env)
    except ValueError:return 503,denied
    token=issuer if path==ISSUE else consumer
    if not isinstance(authorization,str) or not hmac.compare_digest(authorization,"Bearer "+token):
        return 401,denied
    try:
        if not isinstance(raw,bytes) or not 0<len(raw)<=4096:return 422,denied
        def pairs(items):
            result={}
            for k,v in items:
                if k in result:raise ValueError("duplicate key")
                result[k]=v
            return result
        data=json.loads(raw,object_pairs_hook=pairs)
        if type(data) is not dict:return 422,denied
        if path==ISSUE:
            if set(data)!={"review_id"} or not matches(data["review_id"],r"AI-[a-f0-9]{32}"):return 422,denied
            return 200,factory(context,core).issue(data["review_id"])
        if (set(data)!={"admission_id","admission_sha256","workflow_id"}
                or not matches(data["admission_id"],r"LAB-[a-f0-9]{32}")
                or not matches(data["admission_sha256"],r"[a-f0-9]{64}")
                or not matches(data["workflow_id"],r"RUN-[A-F0-9]{16}")):return 422,denied
        return 200,factory(context,core).consume(**data)
    except Exception:return 409,denied
