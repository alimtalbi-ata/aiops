"""Audit existing LAB receipts without promoting them to product provenance.

Read bounded ZIP members directly; do not extract, execute or publish images.
Receipt consistency is not an independent cryptographic signature verification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
from product_preflight import REQUIRED

MAX_MEMBER=8*1024**2
BOM="distribution-bom/image-bom.json"
NAMES=(BOM,"sbom-scan.json","sbom-verify.json","distribution-signature-verify.json","e17-content-verify.json")
DIGEST=re.compile(r"sha256:[a-f0-9]{64}")
SHA=re.compile(r"[a-f0-9]{40}")
SERVICES={"capacity-client","core","e17-target","evidence","gamma","policy","postgres","temporal","temporal-postgres","twin","worker"}

def require(ok,reason):
    if not ok:raise ValueError(reason)
def digest(raw):return "sha256:"+hashlib.sha256(raw).hexdigest()
def audit(path,source_sha):
    require(isinstance(source_sha,str) and SHA.fullmatch(source_sha),"invalid source SHA")
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=64*1024**2,"invalid archive")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and len(names)<=256,"ambiguous ZIP members")
        raw={}
        for name in NAMES:
            info=z.getinfo(name)
            require(not info.is_dir() and 0<info.file_size<=MAX_MEMBER,"invalid receipt size")
            raw[name]=z.read(info)
    bom,scan,verified,signature,content=(json.loads(raw[n]) for n in NAMES)
    require(bom["classification"]=="DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM" and bom["schema_version"]==1
        and bom["source_sha"]==source_sha and bom["production_authorized"] is False
        and set(bom["images"])==SERVICES,"wrong LAB BOM scope")
    bom_hash=digest(raw[BOM])
    for receipt,classification in ((scan,"V3_E17_LAB_SBOM_INDEX"),(verified,"V3_E17_LAB_SBOM_INDEX"),(content,"V3_E17_CONTENT_EXPORT")):
        require(receipt["classification"]==classification and receipt["source_sha"]==source_sha
            and receipt["production_authorized"] is False and receipt["result"]=="PASS"
            and receipt["bom_sha256"]==bom_hash,"unbound LAB receipt")
    require(scan==verified and set(scan["images"])==SERVICES and scan["vulnerability_scan"]=="NOT_RUN","unexpected SBOM scope")
    require(content["images"]==len(SERVICES) and type(content["blobs"]) is int and content["blobs"]>0
        and type(content["bytes"]) is int and content["bytes"]>0,"invalid content receipt")
    # CLI stdout is compact JSON; sbom_contract.py writes the signed index
    # using sorted keys, indent=2 and a final newline. Reconstruct that form.
    st=signature["statement"]
    require(signature["classification"]==st["classification"]=="V3_E17_LAB_DISTRIBUTION"
        and signature["result"]=="PASS" and signature["production_authorized"] is False
        and st["production_authorized"] is False and st["source_sha"]==source_sha and st["bom_sha256"]==bom_hash
        and st["platform"]=="linux/amd64" and st["schema_version"]==3
        and st["sbom_index_sha256"]==digest((json.dumps(scan,sort_keys=True,indent=2)+"\n").encode())
        and all(isinstance(x,str) and DIGEST.fullmatch(x) for x in (signature["public_key_sha256"],signature["statement_sha256"],st["archive_sha256"])),"unbound signature receipt")
    rows={}
    for name in sorted(SERVICES):
        image=bom["images"][name];sbom=scan["images"][name]
        require(all(isinstance(image[k],str) and DIGEST.fullmatch(image[k]) for k in ("manifest_digest","config_digest","engine_image_id"))
            and image["reference"]=="127.0.0.1:15080/aiops-v3/"+name+"@"+image["manifest_digest"]
            and (image["os"],image["architecture"])==("linux","amd64"),"invalid image identity")
        require(all(sbom[k]==image[k] for k in ("reference","manifest_digest","config_digest","engine_image_id"))
            and isinstance(sbom["report_sha256"],str) and DIGEST.fullmatch(sbom["report_sha256"])
            and type(sbom["packages"]) is int and sbom["packages"]>0,"unbound image inventory")
        rows[name]={"manifest_digest":image["manifest_digest"],"packages":sbom["packages"],"registry_scope":"EPHEMERAL_LAB"}
    return {"classification":"V3_LAB_PRODUCT_GAP_AUDIT","source_sha":source_sha,"result":"HOLD_PRODUCT",
        "lab_receipt_consistency":"PASS","archive_sha256":digest(path.read_bytes()),"bom_sha256":bom_hash,
        "lab_images":rows,"required_product_service_overlap":sorted(REQUIRED & SERVICES),
        "missing_required_product_services":sorted(REQUIRED-SERVICES),"lab_only_or_unmapped_services":sorted(SERVICES-REQUIRED),
        "content_bytes":content["bytes"],"content_blobs":content["blobs"],
        "signature_receipt":"BOUND_NOT_INDEPENDENTLY_REVERIFIED","sbom_receipts":"BOUND_NOT_RESCANNED",
        "vulnerability_scan":"NOT_RUN","product_registry_provenance":"NOT_ESTABLISHED","production_authorized":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path);parser.add_argument("source_sha")
    args=parser.parse_args()
    print(json.dumps(audit(args.archive,args.source_sha),sort_keys=True,indent=2))
if __name__=="__main__":main()
