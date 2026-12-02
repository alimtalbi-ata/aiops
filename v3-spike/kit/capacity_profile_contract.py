"""Validate normalized Compose capacity wiring without printing credentials."""
import json
import re
import sys
from pathlib import Path

PROFILE="CAPACITY_DISPOSABLE_LAB_V1"
ROLES=("ISSUER","CONSUMER","CONTEXT","READBACK","ACTIVITY")

def require(ok, reason):
    if not ok: raise ValueError(reason)

def validate(graph, root, *, oci=False):
    root=Path(root)
    require(root.is_absolute() and root!=Path("/") and root.resolve()==root,"canonical root required")
    s=graph["services"]
    require(type(oci) is bool,"explicit profile type required")
    require(set(s)=={"postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker",("gamma" if oci else "temporal-ui")},"unexpected service set")
    policy=s["policy"]; worker=s["worker"]; pe=policy["environment"]; we=worker["environment"]
    require(pe.get("AIOPS_LAB_AUTONOMY_PROFILE")==we.get("AIOPS_LAB_AUTONOMY_PROFILE")==PROFILE,"capacity profile missing")
    require(we.get("AIOPS_V3_CAPACITY_TARGET")=="http://capacity-target:817","target route mismatch")
    tokens=[]
    for role in ROLES:
        key="V3_CAPACITY_"+role+"_TOKEN"
        owner=we if role=="ACTIVITY" else pe
        token=owner.get(key,"")
        require(isinstance(token,str) and re.fullmatch("[a-f0-9]{64}",token),"role credential invalid")
        tokens.append(token)
        if role=="READBACK": require(we.get(key)==token,"readback role mismatch")
        else: require(key not in (pe if role=="ACTIVITY" else we),"role credential leakage")
    internal=pe.get("AIOPS_INTERNAL_TOKEN")
    require(isinstance(internal,str) and len(internal)>=32 and we.get("AIOPS_INTERNAL_TOKEN")==internal and len(set(tokens+[internal]))==6,"role credentials must be distinct")
    require(not worker.get("ports"),"worker port must not be published")
    require(set(worker["networks"])=={"backend"},"worker network mismatch")
    require(graph["networks"]["backend"].get("internal") is True,"backend must be internal")
    volumes=policy.get("volumes",[])
    require(len(volumes)==1 and volumes[0].get("type")=="bind" and volumes[0].get("source")==str(root/"policy-capacity") and volumes[0].get("target")=="/var/lib/aiops-lab-policy" and not volumes[0].get("read_only"),"policy storage mismatch")
    for service in (policy,worker):
        require(not service.get("privileged") and not service.get("network_mode") and "ALL" in service.get("cap_drop",[]) and "no-new-privileges:true" in service.get("security_opt",[]),"container isolation mismatch")
    for name in set(s)-{"policy","worker"}:
        require(not any(k.startswith("V3_CAPACITY_") for k in s[name].get("environment",{})),"foreign role credentials")
    return {"classification":"OCI_CAPACITY_PROFILE_CONTRACT" if oci else "SOURCE_CAPACITY_PROFILE_CONTRACT","result":"PASS","production_authorized":False,"runtime_qualified":False}

if __name__=="__main__":
    try:
        if len(sys.argv)!=3: raise ValueError("expected normalized JSON and root")
        print(json.dumps(validate(json.loads(Path(sys.argv[1]).read_text()),sys.argv[2]),sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        # Never output the normalized graph or exception data from it.
        print("Capacity profile contract rejected: "+type(exc).__name__,file=sys.stderr)
        raise SystemExit(2)
