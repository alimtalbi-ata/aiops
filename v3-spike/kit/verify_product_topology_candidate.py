"""Static compatibility check of the V2 POC topology decision against the real LAB template.
Never a replacement for product_preflight, registry attestation or runtime qualification.
"""
import argparse,json,re
from pathlib import Path
import yaml

SERVICES={"core","evidence","gamma","policy","postgres","temporal","temporal-postgres","twin","worker"}
OWNERS={"postgres-data":("postgres","/var/lib/postgresql/data"),
        "temporal-data":("temporal-postgres","/var/lib/postgresql/data"),
        "gamma-audit":("gamma","/audit")}
BOOTSTRAP={"application":"POSTGRES_INIT_SQL_LAB","temporal":"TEMPORAL_AUTO_SETUP_LAB",
           "gamma":"EMBEDDED_SQLITE_LAB","upgrade_migration_qualified":False,"atomic_multistore_recovery":False}
GATES={"VERSIONED_UPGRADE_MIGRATION","DURABLE_REGISTRY_PROVENANCE","LICENSE_AND_SBOM",
       "TRUSTED_RELEASE_SIGNATURE","INDEPENDENT_VULNERABILITY_SCAN","EXTERNAL_SECRET_REFERENCES",
       "CLEAN_INSTALL_AND_RESTORE","INDEPENDENT_EXACT_SHA_GO"}
SQL={"./sql/001_schema.sql:/docker-entrypoint-initdb.d/001_schema.sql:ro",
     "./sql/004_operational_model.sql:/docker-entrypoint-initdb.d/004_operational_model.sql:ro",
     "./sql/008_event_idempotency.sql:/docker-entrypoint-initdb.d/008_event_idempotency.sql:ro",
     "./sql/poc-execution-receipts.sql:/docker-entrypoint-initdb.d/009_poc_execution_receipts.sql:ro"}

def require(ok,reason):
    if not ok:raise ValueError(reason)

def read_template(raw):
    """Quote only the expected full-line image markers for static YAML parsing."""
    markers=[]
    def quote(match):
        name=match.group(2)
        markers.append(name)
        return match.group(1)+'"@IMAGE_'+name+'@"'
    normalized=re.sub(r"(?m)^([ \t]+image:[ \t]*)@IMAGE_([a-z][a-z-]*)@[ \t]*$",quote,raw)
    require(set(markers)==SERVICES and len(markers)==len(SERVICES),"unexpected image marker inventory")
    return yaml.safe_load(normalized)

def validate(contract,template):
    require(contract["classification"]=="V3_PRODUCT_TOPOLOGY_V2_CANDIDATE"
        and type(contract["schema_version"]) is int and contract["schema_version"]==2
        and contract["scope"]=="BOUNDED_POC_ONLY" and contract["production_authorized"] is False
        and contract["release_authorized"] is False
        and contract["legacy_contract"]=="UNCHANGED_UNTIL_V2_QUALIFIED","candidate authority")
    require(set(contract["services"])==SERVICES and len(contract["services"])==len(SERVICES)
        and set(contract["demo_targets"])=={"capacity-client","e17-target"}
        and contract["state_owners"]=={k:v[0] for k,v in OWNERS.items()}
        and contract["bootstrap"]==BOOTSTRAP and set(contract["required_release_evidence"])==GATES,
        "candidate inventory or migration gates")
    require(contract["capabilities"]=={"hitl":{"owner":"gamma","store":"gamma-audit","path":"/audit",
        "mode":"ISOLATED_SQLITE","tenant_acl_qualified":False}},"HITL ownership")
    require(set(template)=={"services","networks","volumes"} and set(template["services"])==SERVICES,
        "LAB template topology")
    require(template["networks"]=={"edge":{},"backend":{"internal":True}}
        and template["volumes"]=={k:{} for k in OWNERS},"network or volume declarations")
    services=template["services"]
    for name,spec in services.items():
        require(spec["image"]=="@IMAGE_"+name+"@" and "build" not in spec
            and not set(spec)&{"privileged","devices","cap_add","network_mode","pid","ipc","volumes_from","extends"},
            "unexpected image or capability: "+name)
        require(set(spec["networks"])==({"backend","edge"} if name=="gamma" else {"backend"}),
            "network boundary: "+name)
        require(spec.get("ports",[])==(["127.0.0.1:18080:18080"] if name=="gamma" else []),
            "published port boundary: "+name)
        require(isinstance(spec.get("healthcheck",{}).get("test"),list) and bool(spec["healthcheck"]["test"]),
            "missing health check: "+name)
        mounts={k+":"+v[1] for k,v in OWNERS.items() if v[0]==name}
        if name=="postgres":mounts|=SQL
        require(set(spec.get("volumes",[]))==mounts and len(spec.get("volumes",[]))==len(mounts),
            "state ownership: "+name)
    gamma=services["gamma"]
    require(gamma["user"]=="1000:1000" and gamma["read_only"] is True
        and gamma["cap_drop"]==["ALL"] and gamma["security_opt"]==["no-new-privileges:true"]
        and gamma["environment"]["AIOPS_V3_GAMMA_CONTAINER_LAB"]=="1","GAMMA LAB confinement")
    require(set(gamma["depends_on"])=={"core","twin","evidence","policy"}
        and all(v=={"condition":"service_healthy"} for v in gamma["depends_on"].values()),
        "GAMMA dependencies")
    for name,expected in {"core":{"postgres"},"twin":{"postgres"},"evidence":{"postgres"},
        "policy":{"postgres"},"temporal":{"temporal-postgres"},"worker":{"core","evidence","temporal"}}.items():
        deps=services[name]["depends_on"]
        require(set(deps)==expected and all(v=={"condition":"service_healthy"} for v in deps.values()),
            "service dependencies: "+name)
    return {"classification":"V3_PRODUCT_TOPOLOGY_V2_STATIC_COMPATIBILITY","result":"PASS_STATIC_ONLY",
        "services":sorted(SERVICES),"hitl_owner":"gamma","state_owners":contract["state_owners"],
        "legacy_contract":"UNCHANGED","pending_release_evidence":sorted(GATES),
        "product_bom":"NOT_QUALIFIED","runtime_attested":False,"production_authorized":False,
        "release_authorized":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("contract",type=Path);p.add_argument("template",type=Path)
    a=p.parse_args()
    print(json.dumps(validate(json.loads(a.contract.read_text()),read_template(a.template.read_text())),sort_keys=True))
if __name__=="__main__":main()
