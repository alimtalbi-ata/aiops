"""Sanitized diagnostic for an Owner that never became ready.

Read no live model endpoint and export no raw logs, payloads, tokens or grants.
A readiness failure is terminal for this isolated recipe, never a retry signal.
"""
import json
import os
import re
import stat

MESSAGES={
    "advisory abstention; no intervention":"ADVISORY_ABSTENTION",
    "unvalidated model pair; no intervention":"MODEL_PAIR_UNVALIDATED",
    "private LAB campaign only":"LAB_SCOPE_REJECTED",
    "invalid source identity":"SOURCE_IDENTITY_REJECTED",
    "invalid E32 cache profile":"CACHE_PROFILE_REJECTED",
    "independent cache owner requires the real pinned pair":"MODEL_CONFIGURATION_REJECTED",
    "invalid model endpoints":"MODEL_CONFIGURATION_REJECTED",
    "Core projection changed during scenario read":"CORE_PROJECTION_CHANGED",
}
STATES={"UNKNOWN","DISPUTED","OBSERVATION_SUPPORTED"}
STATUSES={"VALIDATED","REJECTED","RECEIVED","FAILED","ERROR","TIMEOUT"}
ERROR_CLASSES={"ValueError","RuntimeError","OSError","TimeoutError","KeyError","TypeError","ImportError","ModuleNotFoundError","ConnectionError"}

def read_report(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or not 0<st.st_size<=262144:
            raise ValueError("unverified private report")
        raw=f.read(262145)
        if len(raw)!=st.st_size:
            raise ValueError("private report changed")
    return json.loads(raw)

def summarize(report,stderr,reason,source,verdict):
    if (reason not in ("OWNER_STOPPED","READINESS_TIMEOUT")
            or not re.fullmatch(r"[a-f0-9]{40}",source)
            or verdict not in ("RECOVERED","NOT_RECOVERED")):
        raise ValueError("unverified diagnostic scope")
    # Only match a complete final exception line, never copy its message.
    lines=stderr.splitlines()
    error="UNKNOWN"
    code="UNCLASSIFIED"
    for line in reversed(lines):
        match=re.fullmatch(r"([A-Z][A-Za-z]+(?:Error|Exception)): (.*)",line)
        if match:
            error=match[1] if match[1] in ERROR_CLASSES else "OTHER"
            code=MESSAGES.get(match[2],"UNCLASSIFIED")
            break
    out={"classification":"E32_OWNER_PRE_READY_DIAGNOSTIC_ONLY","result":"FAIL",
         "source_sha":source,"expected_verdict":verdict,"reason":reason,
         "error_class":error,"failure_code":code,"report_verified":False,
         "review_attempts":[],"driver_launched_by_receiver":False,
         "action_execution_attested":False,"production_authorized":False}
    if not (type(report) is dict and report.get("classification")=="V3_E32_INDEPENDENT_CACHE_OWNER_ONLY"
            and report.get("source_sha")==source and report.get("recipe_expected_verdict")==verdict
            and report.get("production_authorized") is False
            and report.get("owner_handoff") is None):
        return out
    attempts=report.get("review_attempts",[])
    if type(attempts) is not list or len(attempts)>1:
        return out
    clean=[]
    for row in attempts:
        if (type(row) is not dict or row.get("incident_type")!="CACHE_CONNECTION_FAILURE"
                or row.get("state") not in STATES or type(row.get("invocations")) is not list
                or len(row["invocations"])>2):
            return out
        calls=[]
        for i,c in enumerate(row["invocations"]):
            if type(c) is not dict or c.get("role")!=("ANALYST","CRITIC")[i]:
                return out
            calls.append({"role":c["role"],"status":c.get("status") if c.get("status") in STATUSES else "OTHER"})
        clean.append({"state":row["state"],"invocations":calls})
    out["report_verified"]=True
    out["review_attempts"]=clean
    return out
