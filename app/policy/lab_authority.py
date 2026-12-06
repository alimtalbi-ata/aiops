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

def checked_dependency_context(review, prepared, read_run, read_evidence):
    """Policy-local, read-only canonical join for the fixed E32 cache case.

    The caller must reload the verified review and prepared context from a
    deployment-owned reader, then separately enforce the existing live
    preflight and owner fence. This does not issue or consume an admission.
    """
    from .lab_autonomy import DEPENDENCY_PREFLIGHT_SCOPES

    p=prepared
    b=review["binding"]
    a=review["assessment"]
    kind="CACHE_CONNECTION_FAILURE"
    resource=DEPENDENCY_PREFLIGHT_SCOPES[kind]
    rid,inc=p["run_id"],p["incident_id"]
    if (p["classification"]!="E32_PRIVATE_ADMISSION_INPUT_ONLY"
            or p["action_authorized"] is not False or p["production_authorized"] is not False
            or p["operational_decision"]!="DENY" or type(p["max_attempts"]) is not int or p["max_attempts"]!=0
            or not matches(rid,r"RUN-[A-F0-9]{16}") or not matches(inc,r"INC-CI-INGEST-[a-f0-9]{32}")
            or not matches(p["review_id"],r"PAI-[a-f0-9]{32}")
            or not matches(p["target_id"],r"[a-f0-9]{32}")
            or not all(matches(p[k],r"[a-f0-9]{64}") for k in ("receipt_sha256","binding_sha256","observation_sha256"))
            or review["review_id"]!=p["review_id"] or review["receipt_sha256"]!=p["receipt_sha256"]
            or review["receipt_persisted"] is not True or review["action_authorized"] is not False
            or review["production_authorized"] is not False or review["operational_decision"]!="DENY"
            or a["incident_type"]!=kind or a["resource"]!=resource
            or a["target_id"]!=p["target_id"] or a["observation_sha256"]!=p["observation_sha256"]
            or b["classification"]!="SYNTHETIC_E32_REVIEW_EVIDENCE_BINDING"
            or b["run_id"]!=rid or b["incident_id"]!=inc or b["target_id"]!=p["target_id"]
            or b["observation_sha256"]!=p["observation_sha256"] or b["binding_sha256"]!=p["binding_sha256"]
            or b["binding_sha256"]!=digest({k:v for k,v in b.items() if k!="binding_sha256"})
            or a["review_sha256"]!=digest({k:v for k,v in a.items() if k!="review_sha256"})
            or a["review_sha256"]!=b["review_sha256"]):
        raise ValueError("foreign E32 review or plan")
    expected=b["bindings"]
    if type(expected) is not dict or set(expected)!={"O001","O002","O003"}:
        raise ValueError("invalid E32 evidence aliases")
    refs={}
    for e in expected.values():
        if (type(e) is not dict or set(e)!={"evidence_id","payload_hash"}
                or not matches(e["evidence_id"],r"EVD-[A-F0-9]{16}")
                or not matches(e["payload_hash"],r"[a-f0-9]{64}") or e["evidence_id"] in refs):
            raise ValueError("invalid E32 evidence reference")
        refs[e["evidence_id"]]=e["payload_hash"]
    first=dict(read_run(rid)["run"])
    if (first["run_id"]!=rid or first["incident_id"]!=inc or first["mode"]!="DEMO"
            or first["scenario_id"]!="CI-INGEST" or first["status"]!="CREATED"):
        raise ValueError("foreign or inactive E32 Core run")
    items=read_evidence(rid)["items"]
    if type(items) is not list or len(items)!=3:
        raise ValueError("incomplete or unexpected E32 Evidence")
    observed={}
    for e in items:
        eid=e["evidence_id"]
        payload=e["payload"]
        sig=payload["signal"]
        ent=sig["enterprise"]
        if (eid not in refs or eid in observed or e["payload_hash"]!=refs[eid]
                or digest(payload)!=refs[eid] or e["source"]!="v3-synthetic-ingestion"
                or e["provenance"]["synthetic"] is not True or e["provenance"]["run_id"]!=rid
                or payload["run_id"]!=rid or payload["incident_id"]!=inc or payload["resource"]!=resource
                or ent["asset_id"]!=resource
                or sig["source"] not in ("event:lab-dependency-preaction","event:lab-dependency-preaction-review")):
            raise ValueError("foreign or corrupt E32 Evidence")
        observed[eid]=e["payload_hash"]
    if observed!=refs or read_run(rid)["run"]!=first:
        raise ValueError("E32 canonical context changed during read")
    return {"classification":"E32_POLICY_CANONICAL_READBACK_ONLY","run_id":rid,"incident_id":inc,
            "resource":resource,"target_id":p["target_id"],"review_id":p["review_id"],
            "plan_sha256":digest(p),"evidence_count":len(refs),"max_attempts":0,
            "action_authorized":False,"production_authorized":False,"operational_decision":"DENY"}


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

def e32_cache_readers(*, env=None, transport=request_json):
    """Fixed GET-only readers; configuration comes from the Policy deployment."""
    env=os.environ if env is None else env
    token=env.get("AIOPS_INTERNAL_TOKEN","")
    if (env.get("AIOPS_V3_E32_POLICY_READBACK")!="1"
            or not 32<=len(token)<=256 or not token.isascii()
            or any(not 33<=ord(c)<=126 for c in token)):
        raise ValueError("E32 canonical readers not enabled")

    def selection(rid):
        if not matches(rid,r"RUN-[A-F0-9]{16}"):
            raise ValueError("foreign E32 Run")
        return rid

    def core(rid):
        data=transport("core",810,"/api/noc/runs/"+selection(rid)+"?include_ingestion_scenario=true",token)
        if (data.get("data_classification")!="SYNTHETIC_CANONICAL_RUN"
                or data.get("live_remediation_authorized") is not False
                or data.get("tenant_acl_qualified") is not False
                or data.get("runtime_authenticated") is not False):
            raise ValueError("unverified E32 Core read")
        return data

    def evidence(rid):
        return transport("evidence",812,"/internal/evidence/e32-cache/"+selection(rid),token)

    return core,evidence


def e32_owner_preflight_reader(*, env=None, transport=request_json):
    """Fixed authenticated reader for the deployment-owned E32 preflight."""
    env=os.environ if env is None else env
    token=env.get("V3_DEPENDENCY_POLICY_READBACK_TOKEN","")
    protected=("AIOPS_INTERNAL_TOKEN","V3_DEPENDENCY_ACTIVITY_TOKEN","V3_DEPENDENCY_READBACK_TOKEN")
    if (env.get("AIOPS_V3_E32_POLICY_READBACK")!="1" or not matches(token,r"[a-f0-9]{64}")
            or token in {env.get(k) for k in protected}):
        raise ValueError("distinct E32 owner readback credential required")
    def load(review_id):
        if not matches(review_id,r"PAI-[a-f0-9]{32}"):
            raise ValueError("foreign E32 review")
        return transport("dependency-target",818,"/internal/dependency/preflight/"+review_id,token)
    return load


def verified_e32_dependency_context(review_id, load_guarded_owner, *, readers=None):
    """Join verified canonical reads to a second owner check; never issue a grant.

    The loader is injected by the deployment, not by an HTTP client. The
    owner's monotonic deadline is revalidated there and compared here only
    for identity. Neither this observer nor its receipt authorizes a Worker.
    """
    from copy import deepcopy
    from .lab_autonomy import evaluate_dependency_preflight

    if not matches(review_id,r"PAI-[a-f0-9]{32}") or not callable(load_guarded_owner):
        raise ValueError("unverified E32 owner or review")
    read_run,read_evidence=readers if readers is not None else e32_cache_readers()

    def reload_verified():
        packet=deepcopy(load_guarded_owner(review_id))
        if type(packet) is not dict or set(packet)!={"prepared","snapshot"}:
            raise ValueError("unverified E32 owner response")
        prepared,snapshot=packet["prepared"],packet["snapshot"]
        # The owner supplies the monotonic deadline; never reinterpret an
        # absolute value in Policy's clock domain. Require its exact plan
        # shape before trusting the digest or contacting Core/Evidence.
        if (type(prepared) is not dict or set(prepared)!={
                "classification","review_id","run_id","incident_id","target_id",
                "binding_sha256","receipt_sha256","observation_sha256",
                "deadline_monotonic_ns","max_attempts","action_authorized",
                "production_authorized","operational_decision"}
                or prepared["classification"]!="E32_PRIVATE_ADMISSION_INPUT_ONLY"
                or type(prepared["deadline_monotonic_ns"]) is not int
                or prepared["deadline_monotonic_ns"]<=0
                or type(prepared["max_attempts"]) is not int or prepared["max_attempts"]!=0
                or prepared["action_authorized"] is not False
                or prepared["production_authorized"] is not False
                or prepared["operational_decision"]!="DENY"):
            raise ValueError("unverified E32 prepared plan")
        out=evaluate_dependency_preflight(review_id,lambda ident:snapshot)
        if (out["decision"]!="PREFLIGHT_PASSED" or out["max_attempts"]!=0
                or out["action_authorized"] is not False or out["production_authorized"] is not False
                or out["operational_decision"]!="DENY"
                or any(out[k]!=prepared[k] for k in (
                    "review_id","run_id","incident_id","target_id","binding_sha256","receipt_sha256"))
                or snapshot["live"]["observation_sha256"]!=prepared["observation_sha256"]):
            raise ValueError("guarded E32 preflight rejected")
        return prepared,snapshot

    p1,s1=reload_verified()
    canonical=checked_dependency_context(s1["record"],p1,read_run,read_evidence)
    p2,s2=reload_verified()
    if p2!=p1 or s2["record"]!=s1["record"]:
        raise ValueError("E32 owner or reviewed plan changed during read")
    return p2, canonical


def observed_dependency_readback(review_id, load_guarded_owner, *, readers=None):
    """Preserve the existing read-only receipt and never expose an admission."""
    _,canonical=verified_e32_dependency_context(review_id,load_guarded_owner,readers=readers)
    return dict(canonical,classification="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY",
                owner_rechecked_after_canonical_read=True)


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

def private_read_connect(root=None):
    """Open the existing private Policy journal with no creation or writes."""
    root=ROOT if root is None else root
    info=root.lstat()
    if root.resolve()!=root or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError("private Policy volume required")
    db=root/"admissions.sqlite3"
    info=db.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode&0o077:
        raise ValueError("private Policy database required")
    con=sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)
    try:
        con.execute("PRAGMA query_only=ON")
        return con
    except Exception:
        con.close()
        raise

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


# Distinct capacity authority. Existing E17 routes and profile remain unchanged.
CAPACITY_ISSUE="/internal/capacity/issue"
CAPACITY_CONSUME="/internal/capacity/consume"
CAPACITY_READ="/internal/capacity/admissions/"

def checked_capacity_context(admission,read_run,read_evidence):
    from datetime import datetime
    from .lab_autonomy import CAPACITY_SCOPES,evaluate_capacity_admission
    p=admission["plan"]
    if evaluate_capacity_admission(p["review_id"],lambda _:admission,enabled=True)["decision"]!="LAB_ELIGIBLE":
        raise ValueError("unverified capacity proposal")
    refs_by_run={}
    for e in p["observed_evidence"]:
        refs_by_run.setdefault(e["run_id"],{})[e["evidence_id"]]=e
    incidents=set()
    target_resource=CAPACITY_SCOPES[p["incident_type"]][1]
    allowed={scope[1] for scope in CAPACITY_SCOPES.values()}|{"NODE-CI-ENT-APP-PAY"}
    for rid,refs in refs_by_run.items():
        run=read_run(rid)["run"]
        inc=run["incident_id"]
        if (run["run_id"]!=rid or run["mode"]!="DEMO" or run["scenario_id"]!="CI-INGEST"
            or run["status"]!="CREATED" or inc in incidents):raise ValueError("foreign run")
        incidents.add(inc)
        target=rid==p["run_id"]
        if target and inc!=p["incident_id"]:raise ValueError("wrong target incident")
        rows=read_evidence(rid)["items"]
        if type(rows) is not list or not 1<=len(rows)<20:raise ValueError("incomplete evidence")
        observed={};resources=set();phases={}
        for e in rows:
            eid=e["evidence_id"];payload=e["payload"]
            resource=payload["resource"];resources.add(resource)
            if (not matches(eid,r"EVD-[A-F0-9]{16}") or eid in observed or e["source"]!="v3-synthetic-ingestion"
                or e["provenance"]["synthetic"] is not True or e["provenance"]["run_id"]!=rid
                or payload["run_id"]!=rid or payload["incident_id"]!=inc
                or resource not in allowed or digest(payload)!=e["payload_hash"]):
                raise ValueError("invalid capacity evidence")
            observed[eid]={"evidence_id":eid,"payload_hash":e["payload_hash"],"run_id":rid,"incident_id":inc}
            if target:
                sig=payload["signal"];ent=sig["enterprise"]
                if (resource!=target_resource or sig["source"]!="event:lab-capacity-live-probe"
                    or ent["asset_id"]!=resource):raise ValueError("wrong live observation")
                data=json.loads(ent["message"])
                if (set(data)!={"p","t","m","at"} or data["p"] not in ("baseline","fault")
                    or data["p"] in phases or data["t"]!=admission["observation"]["target_id"]
                    or datetime.fromisoformat(data["at"]).strftime("%Y-%m-%dT%H:%M:%SZ")!=ent["occurred_at"]):
                    raise ValueError("invalid live phase")
                phases[data["p"]]=data
        if observed!=refs or len(resources)!=1:raise ValueError("canonical evidence changed")
        if target:
            o=admission["observation"]
            if (set(phases)!={"baseline","fault"} or phases["fault"]["at"]!=o["measured_at"]
                or phases["fault"]["m"]!=o["probe"] or not datetime.fromisoformat(phases["baseline"]["at"])<datetime.fromisoformat(o["measured_at"])):
                raise ValueError("live fault differs from evidence")
    if "fresh_observation" in admission:
        from .lab_autonomy import check_capacity_refresh
        from datetime import timezone
        r=check_capacity_refresh(admission,datetime.now(timezone.utc))
        rid=r["run_id"];run=read_run(rid)["run"]
        if (run["run_id"]!=rid or run["incident_id"]!=r["incident_id"]
            or run["incident_id"] in incidents or run["mode"]!="DEMO"
            or run["scenario_id"]!="CI-INGEST" or run["status"]!="CREATED"):
            raise ValueError("foreign refresh run")
        rows=read_evidence(rid)["items"]
        if type(rows) is not list or len(rows)!=1:raise ValueError("incomplete refresh")
        e=rows[0];payload=e["payload"];sig=payload["signal"];ent=sig["enterprise"]
        if (e["evidence_id"]!=r["evidence_id"] or e["payload_hash"]!=r["payload_hash"]
            or e["source"]!="v3-synthetic-ingestion" or e["provenance"]["synthetic"] is not True
            or e["provenance"]["run_id"]!=rid or payload["run_id"]!=rid
            or payload["incident_id"]!=r["incident_id"] or payload["resource"]!=r["resource"]
            or digest(payload)!=r["payload_hash"] or sig["source"]!="event:lab-capacity-live-refresh"
            or ent["asset_id"]!=r["resource"] or ent["occurred_at"]!=datetime.fromisoformat(r["measured_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
            or json.loads(ent["message"])!={"p":"refresh","t":r["target_id"],"m":r["probe"],
                                            "at":r["measured_at"],"r":r["original_run_id"]}):
            raise ValueError("refresh evidence mismatch")
    return admission

def capacity_secrets(env):
    names=("V3_CAPACITY_ISSUER_TOKEN","V3_CAPACITY_CONSUMER_TOKEN","V3_CAPACITY_CONTEXT_TOKEN","V3_CAPACITY_READBACK_TOKEN")
    vals=tuple(env.get(n,"") for n in names)
    internal=env.get("AIOPS_INTERNAL_TOKEN","")
    if (not all(matches(v,r"[a-f0-9]{64}") for v in vals) or len(set(vals))!=4 or internal in vals
        or not 32<=len(internal)<=256 or any(not 33<=ord(c)<=126 for c in internal)):
        raise ValueError("distinct capacity role credentials required")
    return (*vals,internal)

def build_capacity_journal(context_token,core_token):
    from .lab_admission_journal import CapacityAdmissionJournal
    from .lab_autonomy import CAPACITY_PROFILE
    def load(review_id):
        if not matches(review_id,r"AI-[a-f0-9]{32}"):raise ValueError("invalid review")
        data=request_json("capacity-target",817,"/internal/capacity/admission-input",context_token,{"review_id":review_id})
        if data.get("review_id")!=review_id:raise ValueError("foreign review")
        return checked_capacity_context(data,
            lambda rid:request_json("core",810,"/api/runs/"+rid,core_token),
            lambda rid:request_json("evidence",812,"/api/evidence?run_id="+rid+"&limit=20",core_token))
    return CapacityAdmissionJournal(private_connect,load,lambda:os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==CAPACITY_PROFILE)

def capacity_dispatch(path,authorization,raw,*,env=None,factory=build_capacity_journal):
    from .lab_autonomy import CAPACITY_PROFILE,CAPACITY_RULE
    from datetime import datetime,timezone
    env=os.environ if env is None else env
    deny={"operational_decision":"DENY","production_authorized":False}
    read=path.startswith(CAPACITY_READ)
    if env.get("AIOPS_LAB_AUTONOMY_PROFILE")!=CAPACITY_PROFILE or (path not in (CAPACITY_ISSUE,CAPACITY_CONSUME) and not read):
        return 404,deny
    try:issuer,consumer,context,reader,core=capacity_secrets(env)
    except ValueError:return 503,deny
    token=reader if read else issuer if path==CAPACITY_ISSUE else consumer
    if not isinstance(authorization,str) or not hmac.compare_digest(authorization,"Bearer "+token):return 401,deny
    try:
        if read:
            ident=path[len(CAPACITY_READ):]
            if raw!=b"" or not matches(ident,r"LAB-[a-f0-9]{32}"):return 422,deny
            saved=factory(context,core).read(ident);record=saved["record"];binding=record["binding"]
            if (record["admission_id"]!=ident or digest(record)!=saved["admission_sha256"]
                or binding.get("profile")!=CAPACITY_PROFILE or binding.get("rule")!=CAPACITY_RULE
                or saved["consumed_at"] is None):return 409,deny
            issued,used=(datetime.fromisoformat(x) for x in (record["issued_at"],saved["consumed_at"]))
            if issued.utcoffset()!=timezone.utc.utcoffset(None) or used.utcoffset()!=timezone.utc.utcoffset(None) or not 0<=(used-issued).total_seconds()<=60:return 409,deny
            return 200,{"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":ident,
                "admission_sha256":saved["admission_sha256"],"binding":binding,"consumed_at":saved["consumed_at"],
                "execution_status":"NOT_EXECUTED","production_authorized":False,"operational_decision":"DENY","executed_on_host":False}
        if type(raw) is not bytes or not 0<len(raw)<=4096:return 422,deny
        def pairs(items):
            result={}
            for k,v in items:
                if k in result:raise ValueError("duplicate key")
                result[k]=v
            return result
        data=json.loads(raw,object_pairs_hook=pairs)
        if type(data) is not dict:return 422,deny
        if path==CAPACITY_ISSUE:
            if set(data)!={"review_id"} or not matches(data["review_id"],r"AI-[a-f0-9]{32}"):return 422,deny
            return 200,factory(context,core).issue(data["review_id"])
        if (set(data)!={"admission_id","admission_sha256","workflow_id"}
            or not matches(data["admission_id"],r"LAB-[a-f0-9]{32}")
            or not matches(data["admission_sha256"],r"[a-f0-9]{64}")
            or not matches(data["workflow_id"],r"RUN-[A-F0-9]{16}")):return 422,deny
        return 200,factory(context,core).consume(**data)
    except Exception:return 409,deny
