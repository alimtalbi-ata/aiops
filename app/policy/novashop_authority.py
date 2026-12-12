"""Private native Policy route for the isolated NovaShop LAB only.

The existing vertical validation closure must be installed before activation.
No public JSON supplies an admission bundle or canonical context.
"""
import hmac
import json
import os
from .lab_authority import private_connect, request_json
from .lab_autonomy import matches

PROFILE="NOVASHOP_REDIS_SWARM_LAB_V1"
PREFIX="/internal/novashop-redis/"
ISSUE=PREFIX+"issue"
CONSUME=PREFIX+"consume"
READ=PREFIX+"admission/"

def credentials(env):
    names=("V3_NOVASHOP_POLICY_ISSUER_TOKEN","V3_NOVASHOP_POLICY_TOKEN",
           "V3_NOVASHOP_POLICY_CONTEXT_TOKEN","V3_NOVASHOP_POLICY_OWNER_READ_TOKEN")
    vals=tuple(env.get(k,"") for k in names)
    core=env.get("AIOPS_INTERNAL_TOKEN","")
    if (not all(matches(v,r"[a-f0-9]{64}") for v in vals) or len(set(vals))!=4 or core in vals
        or not 32<=len(core)<=256 or any(not 33<=ord(c)<=126 for c in core)):
        raise ValueError("distinct NovaShop Policy roles required")
    return (*vals,core)

def build_journal(context_token,core_token):
    # Lazy import: standard native image remains unchanged when profile disabled.
    # An opt-in deployment must supply this exact audited vertical closure.
    from novashop_policy_component import NovaShopAdmissionJournal
    from novashop_context import read_context_with
    from core_read import project_run
    def load(review_id):
        if not matches(review_id,r"NRI-[a-f0-9]{32}"): raise ValueError("foreign review")
        bundle=request_json("novashop-owner",819,PREFIX+"admission-input/"+review_id,context_token)
        if bundle["ledger"]["review_id"]!=review_id: raise ValueError("foreign owner receipt")
        return bundle
    def canonical(rid):
        if not matches(rid,r"RUN-[A-F0-9]{16}"): raise ValueError("foreign canonical run")
        return read_context_with(rid,
            lambda r:project_run(request_json("core",810,"/api/noc/runs/"+r+"?include_ingestion_scenario=true",core_token),r,include_ingestion_scenario=True),
            lambda r:request_json("evidence",812,"/api/evidence?run_id="+r+"&limit=20",core_token),
            lambda path:request_json("twin",811,path,core_token))
    def target():
        # Owner must check live Redis, healthy PostgreSQL and exact Swarm revision.
        return request_json("novashop-owner",819,PREFIX+"target",context_token)
    return NovaShopAdmissionJournal(private_connect,load,canonical,target,
        enabled=lambda:os.environ.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE)

def dispatch(path,authorization,raw,*,env=None,factory=build_journal):
    env=os.environ if env is None else env
    deny={"operational_decision":"DENY","production_authorized":False}
    read=path.startswith(READ)
    if env.get("AIOPS_LAB_AUTONOMY_PROFILE")!=PROFILE or (path not in (ISSUE,CONSUME) and not read):
        return 404,deny
    try: issuer,consumer,context,owner_reader,core=credentials(env)
    except ValueError:return 503,deny
    tokens=(consumer,owner_reader) if read else (issuer,) if path==ISSUE else (consumer,)
    if not isinstance(authorization,str) or not any(hmac.compare_digest(authorization,"Bearer "+t) for t in tokens):
        return 401,deny
    try:
        if read:
            aid=path[len(READ):]
            if raw!=b"" or not matches(aid,r"LAB-[a-f0-9]{32}"):return 422,deny
            saved=factory(context,core).read(aid)
            record=saved["record"]; binding=record["binding"]
            if binding.get("profile")!=PROFILE or binding.get("rule")!=PROFILE:return 409,deny
            # The owner may only read a consumed record. Worker can read before consumption.
            if hmac.compare_digest(authorization,"Bearer "+owner_reader) and saved["consumed_at"] is None:return 409,deny
            return 200,saved
        if type(raw) is not bytes or not 0<len(raw)<=4096:return 422,deny
        def pairs(items):
            result={}
            for k,v in items:
                if k in result:raise ValueError("duplicate key")
                result[k]=v
            return result
        data=json.loads(raw,object_pairs_hook=pairs)
        if type(data) is not dict:return 422,deny
        if path==ISSUE:
            if set(data)!={"review_id"} or not matches(data["review_id"],r"NRI-[a-f0-9]{32}"):return 422,deny
            return 200,factory(context,core).issue(data["review_id"])
        if (set(data)!={"admission_id","admission_sha256","workflow_id"}
            or not matches(data["admission_id"],r"LAB-[a-f0-9]{32}")
            or not matches(data["admission_sha256"],r"[a-f0-9]{64}")
            or not matches(data["workflow_id"],r"RUN-[A-F0-9]{16}")):return 422,deny
        journal=factory(context,core)
        saved=journal.read(data["admission_id"])
        if saved["record"]["binding"].get("profile")!=PROFILE:return 409,deny
        return 200,journal.consume(**data)
    except ImportError:return 503,deny
    except Exception:return 409,deny
