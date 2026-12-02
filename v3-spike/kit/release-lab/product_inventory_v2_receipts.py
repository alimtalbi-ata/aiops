"""V2 offline receipt byte binding, not a registry or signature verifier.

Inputs are supplied by the release pipeline, never downloaded from an
untrusted manifest. No external registry, key, scanner or license decision
is inferred merely because these bytes have matching hashes.
"""
import hashlib
import re
from product_inventory_v2_candidate import validate
from product_topology_candidate import RUNTIME, document, require

FIELDS=("registry_receipt_sha256","sbom_sha256","scan_receipt_sha256","signature_receipt_sha256")
MAX_BYTES=64*1024**2
MAX_TOTAL=256*1024**2
OCI_MANIFESTS={"application/vnd.oci.image.manifest.v1+json",
               "application/vnd.docker.distribution.manifest.v2+json"}
OCI_INDEXES={"application/vnd.oci.image.index.v1+json",
             "application/vnd.docker.distribution.manifest.list.v2+json"}
DIGEST=re.compile(r"sha256:[a-f0-9]{64}")

def descriptor(item):
    require(type(item) is dict and type(item.get("digest")) is str
            and DIGEST.fullmatch(item["digest"]) and type(item.get("size")) is int
            and item["size"]>0 and type(item.get("mediaType")) is str
            and bool(item["mediaType"]),"invalid OCI descriptor")

def manifest(raw):
    obj=document(raw)
    require(type(obj) is dict and type(obj.get("schemaVersion")) is int
            and obj["schemaVersion"]==2,"invalid OCI manifest schema")
    media=obj.get("mediaType")
    if media in OCI_MANIFESTS:
        descriptor(obj.get("config"))
        layers=obj.get("layers")
        require(type(layers) is list and len(layers)<=1000,"invalid OCI layers")
        for layer in layers:descriptor(layer)
    elif media in OCI_INDEXES:
        items=obj.get("manifests")
        require(type(items) is list and 0<len(items)<=1000,"invalid OCI index")
        for item in items:descriptor(item)
    else:raise ValueError("unrecognized OCI manifest media type")
    return media

def spdx(raw):
    obj=document(raw)
    require(type(obj) is dict and obj.get("spdxVersion") in ("SPDX-2.2","SPDX-2.3")
            and type(obj.get("packages")) is list and 0<len(obj["packages"])<=100000,
            "invalid SPDX package inventory")
    ids=[p.get("SPDXID") if type(p) is dict else None for p in obj["packages"]]
    require(all(type(i) is str and i.startswith("SPDXRef-") for i in ids)
            and len(set(ids))==len(ids),"duplicate or invalid SPDX IDs")
    return len(ids)

def bind_bytes(bom,provenance,receipts,*,approved_registries,expected_source):
    base=validate(bom,provenance,approved_registries=approved_registries,expected_source=expected_source)
    require(type(receipts) is dict and set(receipts)==RUNTIME,"exact receipt service set required")
    total=0;images={}
    for service in sorted(RUNTIME):
        row=receipts[service];entry=provenance["images"][service]
        require(type(row) is dict and set(row)==set(FIELDS),"exact receipt byte set required")
        hashes={}
        for field in FIELDS:
            raw=row[field]
            require(type(raw) is bytes and 0<len(raw)<=MAX_BYTES,"missing or oversized receipt")
            total+=len(raw);require(total<=MAX_TOTAL,"receipt corpus too large")
            actual=hashlib.sha256(raw).hexdigest()
            require(actual==entry[field],"receipt byte hash mismatch: "+service+"/"+field)
            hashes[field]=actual
        # The registry receipt is the original unmodified OCI manifest/index
        # response body. Its SHA-256 must equal the image's pinned digest.
        require(entry["image"].endswith("@sha256:"+hashes["registry_receipt_sha256"]),
                "manifest bytes do not match image digest")
        media=manifest(row["registry_receipt_sha256"])
        packages=spdx(row["sbom_sha256"])
        images[service]={"image":entry["image"],"media_type":media,"package_entries":packages,
                         "receipt_hashes":hashes}
    return {**base,"classification":"V2_OFFLINE_RECEIPT_BYTES_BOUND",
            "receipt_count":len(RUNTIME)*len(FIELDS),"receipt_bytes":total,"images":images,
            "manifest_digest_consistency":True,"receipt_byte_integrity":True,
            "registry_verified":False,"signature_verified":False,
            "vulnerability_scan_verified":False,"license_clearance_verified":False,
            "runtime_qualified":False,"product_bom":"NOT_QUALIFIED",
            "production_authorized":False,"operational_decision":"DENY"}
