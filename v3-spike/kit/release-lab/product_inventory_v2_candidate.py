"""Proposed V2 durable product inventory schema, static only.

Does not replace V1 product_preflight or grant a release. Registry prefixes
must come from deployment configuration, never the candidate manifest.
"""
import re
from product_topology_candidate import RUNTIME, CAPABILITIES, require

IMAGE = re.compile(r"[a-z0-9][a-z0-9.-]*(?::[0-9]{1,5})?/[a-z0-9][a-z0-9._/-]*@sha256:[0-9a-f]{64}")
SECRET = re.compile(r"[A-Z][A-Z0-9_]*")
HASH = re.compile(r"[a-f0-9]{64}")
SOURCE = re.compile(r"[a-f0-9]{40}")

def validate(bom, provenance, *, approved_registries, expected_source):
    require(type(approved_registries) is frozenset and bool(approved_registries)
            and all(type(x) is str and re.fullmatch(r"[a-z0-9][a-z0-9.-]*/[a-z0-9][a-z0-9._/-]*",x)
                    and "." in x.split("/")[0]
                    and x.split("/")[0] not in ("localhost","127.0.0.1")
                    and not x.split("/")[0].endswith((".local",".localhost",".internal"))
                    and not re.fullmatch(r"[0-9.]+",x.split("/")[0])
                    and all(p not in ("",".","..") for p in x.split("/"))
                    for x in approved_registries), "explicit external registry namespace required")
    require(type(expected_source) is str and SOURCE.fullmatch(expected_source), "expected exact source required")
    require(type(bom) is dict and set(bom)=={"schema","source_sha","services","capabilities"}
            and type(bom["schema"]) is int and bom["schema"]==2
            and bom["source_sha"]==expected_source and bom["capabilities"]==CAPABILITIES,
            "invalid V2 schema/source/capability ownership")
    services=bom["services"]
    require(type(services) is dict and set(services)==RUNTIME,"exact runtime service set required")
    for name,item in services.items():
        require(type(item) is dict and set(item)=={"image","profile","secrets","migration_owner"},
                "invalid service entry")
        image=item["image"]
        require(type(image) is str and IMAGE.fullmatch(image)
                and any(image.startswith(prefix+"/") for prefix in approved_registries)
                and all(part not in ("",".","..") for part in image.split("@")[0].split("/")),
                "unapproved or mutable image reference")
        require(item["profile"]=="default" and item["migration_owner"]==
                ("application" if name=="core" else "orchestration" if name=="temporal" else None),
                "invalid service profile or migration ownership")
        secrets=item["secrets"]
        require(type(secrets) is list and all(type(x) is str and SECRET.fullmatch(x) for x in secrets)
                and len(set(secrets))==len(secrets),"invalid external secret names")
    require(type(provenance) is dict and set(provenance)=={"schema","source_sha","images"}
            and type(provenance["schema"]) is int and provenance["schema"]==2
            and provenance["source_sha"]==expected_source
            and type(provenance["images"]) is dict and set(provenance["images"])==RUNTIME,
            "invalid V2 provenance inventory")
    for name,item in provenance["images"].items():
        require(type(item) is dict and set(item)=={"image","source","license","registry_receipt_sha256","sbom_sha256","scan_receipt_sha256","signature_receipt_sha256"}
                and item["image"]==services[name]["image"]
                and all(type(item[k]) is str and 0<len(item[k].strip())<=2048 for k in ("source","license"))
                and all(type(item[k]) is str and HASH.fullmatch(item[k]) for k in
                        ("registry_receipt_sha256","sbom_sha256","scan_receipt_sha256","signature_receipt_sha256")),
                "invalid structural provenance references")
    return {"classification":"V2_STATIC_CONTRACT_CANDIDATE","runtime_services":len(services),
            "capabilities":len(CAPABILITIES),"source_sha":expected_source,
            "structural_consistency":True,"registry_verified":False,"signature_verified":False,
            "vulnerability_scan_verified":False,"license_clearance_verified":False,
            "runtime_qualified":False,"product_bom":"NOT_QUALIFIED",
            "production_authorized":False,"operational_decision":"DENY"}
