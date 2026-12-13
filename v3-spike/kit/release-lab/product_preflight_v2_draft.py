"""Draft product V2 static boundary. No release, registry or runtime approval."""
import argparse
import json
from pathlib import Path
import re

from product_topology_candidate import RUNTIME, QUALIFICATION, CAPABILITIES, document, require, sha
from product_topology_compose import validate

DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
SOURCE = re.compile(r"[a-f0-9]{40}")
REF = re.compile(r"[a-z0-9][a-z0-9._:/-]*@(sha256:[a-f0-9]{64})")
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
ORIGIN = re.compile(rf"(?P<host>(?:{LABEL}\.)+[a-z][a-z0-9-]{{0,62}})(?::(?P<port>[1-9][0-9]{{0,4}}))?(?:/{LABEL}(?:[._]{LABEL})*)+")
OWNERS = {"application_bootstrap":"postgres", "orchestration_store":"temporal-postgres",
          "operator_audit":"gamma"}
BOM_CLASS = "V3_PRODUCT_V2_CANDIDATE_BOM"
PROVENANCE_CLASS = "V3_PRODUCT_V2_CANDIDATE_PROVENANCE"


def _keys(x, keys, message):
    require(type(x) is dict and set(x)==set(keys.split()), message)


def _token(value):
    return isinstance(value,str) and 1<=len(value)<=512 and value==value.strip() and value.isprintable()


def _digest(value):
    return isinstance(value,str) and DIGEST.fullmatch(value) is not None


def audit(bom_raw, provenance_raw, compose, expected_source, expected_compose_sha256, expected_registry_namespace):
    origin = (ORIGIN.fullmatch(expected_registry_namespace)
              if isinstance(expected_registry_namespace, str) and len(expected_registry_namespace) <= 253 else None)
    require(origin and not origin['host'].endswith(('.localhost', '.local'))
            and (origin['port'] is None or int(origin['port']) <= 65535),
            'expected independent product registry DNS name and namespace')
    prefix = expected_registry_namespace + '/'
    require(isinstance(expected_source,str) and SOURCE.fullmatch(expected_source)
            and _digest(expected_compose_sha256), "expected independent source and Compose pins")
    require(sha(compose)==expected_compose_sha256,"wrong reviewed Compose bytes")
    bom, provenance=document(bom_raw),document(provenance_raw)
    _keys(bom,"classification source_sha platform capabilities state_owners schema_profile runtime qualification",
          "wrong product candidate BOM envelope")
    require(bom["classification"]==BOM_CLASS and bom["source_sha"]==expected_source
            and bom["platform"]=="linux/amd64" and bom["capabilities"]==CAPABILITIES
            and bom["state_owners"]==OWNERS and bom["schema_profile"] in ("base","e17-named"),
            "wrong V2 candidate, capability placement or state ownership")
    runtime, qualification=bom["runtime"],bom["qualification"]
    require(type(runtime) is dict and set(runtime)==RUNTIME and type(qualification) is dict
            and set(qualification)==QUALIFICATION, "wrong runtime or QA roles")
    _keys(provenance,"classification source_sha bom_sha256 compose_sha256 records",
          "wrong product provenance envelope")
    records=provenance["records"]
    require(provenance["classification"]==PROVENANCE_CLASS and provenance["source_sha"]==expected_source
            and provenance["bom_sha256"]==sha(bom_raw) and provenance["compose_sha256"]==expected_compose_sha256
            and type(records) is dict and set(records)==RUNTIME|QUALIFICATION, "unbound provenance")
    for name,row in (runtime|qualification).items():
        _keys(row,"reference manifest_digest config_digest","unexpected OCI image fields: "+name)
        reference=row["reference"]
        pin=REF.fullmatch(reference) if isinstance(reference,str) else None
        require(pin and pin.group(1)==row["manifest_digest"] and _digest(row["config_digest"]),
                "missing immutable OCI identity: "+name)
        require(reference.startswith(prefix), "image outside pinned product registry namespace: "+name)
        p=records[name]
        _keys(p,"reference config_digest license source_ref registry_receipt_sha256 spdx_sha256",
              "wrong provenance fields: "+name)
        require(p["reference"]==reference and p["config_digest"]==row["config_digest"]
                and _token(p["source_ref"]) and _token(p["license"])
                and _digest(p["registry_receipt_sha256"]) and _digest(p["spdx_sha256"]),
                "missing or mismatched provenance entry: "+name)
    boundary=validate(compose.decode("utf-8"),runtime,named_e17_schema=bom["schema_profile"]=="e17-named")
    return {"classification":"V3_PRODUCT_V2_STRUCTURAL_PREFLIGHT_ONLY","result":"STATIC_PASS_ONLY",
            "source_sha":expected_source,"registry_namespace":expected_registry_namespace,"compose_sha256":expected_compose_sha256,"bom_sha256":sha(bom_raw),
            "runtime_count":len(RUNTIME),"qualification_count":len(QUALIFICATION),**boundary,
            "migration_approved":False,"registry_verified":False,"signature_verified":False,
            "cold_install_verified":False,"product_bom":"NOT_QUALIFIED","production_authorized":False}


def bounded(path, limit=1<<20):
    with path.open("rb") as f:
        data=f.read(limit+1)
    require(0<len(data)<=limit,"missing or oversized document: "+path.name)
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bom","provenance","compose"):
        p.add_argument(name,type=Path)
    p.add_argument("--source",required=True)
    p.add_argument("--compose-sha256",required=True)
    p.add_argument("--registry-namespace",required=True)
    a=p.parse_args()
    print(json.dumps(audit(*(bounded(x) for x in (a.bom,a.provenance,a.compose)),a.source,a.compose_sha256,a.registry_namespace),sort_keys=True))
