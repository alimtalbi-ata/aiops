"""CI-only E32 readback from inside the isolated Policy container.

The owner prints a ready identity, not a result or authority. Feed exactly
that JSON object in stdin. No endpoint, mutation, command or Worker handling.
"""
import json
import os
import sys
from .lab_autonomy import DEPENDENCY_PREFLIGHT_SCOPES, matches
from .lab_authority import observed_dependency_readback,e32_owner_preflight_reader


def read_ready(raw,source):
    def pairs(xs):
        result={}
        for k,v in xs:
            if k in result: raise ValueError("duplicate identity key")
            result[k]=v
        return result
    if not 0<len(raw)<=4096 or not matches(source,r"[a-f0-9]{40}"):
        raise ValueError("unverified recipe identity")
    x=json.loads(raw,object_pairs_hook=pairs)
    if (type(x) is not dict or set(x)!={"classification","source_sha","review_id","run_id",
            "incident_id","resource","target_id","plan_sha256","window_seconds","action_authorized",
            "production_authorized"}
            or x["classification"]!="E32_CACHE_READBACK_READY_ONLY" or x["source_sha"]!=source
            or not matches(x["review_id"],r"PAI-[a-f0-9]{32}") or not matches(x["run_id"],r"RUN-[A-F0-9]{16}")
            or not matches(x["incident_id"],r"INC-CI-INGEST-[a-f0-9]{32}")
            or not matches(x["target_id"],r"[a-f0-9]{32}") or not matches(x["plan_sha256"],r"[a-f0-9]{64}")
            or x["resource"]!=DEPENDENCY_PREFLIGHT_SCOPES["CACHE_CONNECTION_FAILURE"]
            or type(x["window_seconds"]) is not int or not 1<=x["window_seconds"]<=45
            or x["action_authorized"] is not False or x["production_authorized"] is not False):
        raise ValueError("foreign read-only handoff")
    return x


def main():
    if os.getuid()==0 or os.getenv("AIOPS_V3_E32_POLICY_READBACK")!="1":
        raise ValueError("disposable E32 Policy profile required")
    ready=read_ready(sys.stdin.buffer.read(4097),os.getenv("V3_CLIENT_SOURCE_SHA",""))
    result=observed_dependency_readback(ready["review_id"],e32_owner_preflight_reader())
    if (any(result[k]!=ready[k] for k in ("review_id","run_id","incident_id","resource","target_id","plan_sha256"))
            or result["classification"]!="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
            or result["operational_decision"]!="DENY" or result["action_authorized"] is not False
            or result["production_authorized"] is not False or type(result["max_attempts"]) is not int
            or result["max_attempts"]!=0 or result["owner_rechecked_after_canonical_read"] is not True):
        raise ValueError("readback differs from the original handoff")
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
