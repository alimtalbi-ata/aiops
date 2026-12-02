"""Verify the archived ephemeral LAB signature independently using OpenSSL.

Expected ZIP digests must come from the caller's independent artifact metadata.
No extraction, image execution, external registry trust or release authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile
from lab_product_gap_audit import audit,digest,require,BOM,MAX_MEMBER
from lab_release_handoff import handoff

PREFIX="distribution-proof/auth/"
MANIFEST=PREFIX+"manifest.json"
SIGNATURE=PREFIX+"manifest.sig"
KEY=PREFIX+"public.der"
INDEX="distribution-proof/sbom/index.json"
SUPPORT="runtime-support/runtime-manifest.json"
RECEIPT="cold-signature-verify.json"
# DER SubjectPublicKeyInfo prefix for RFC 8410 Ed25519, 32 byte public key.
ED25519_PREFIX=bytes.fromhex("302a300506032b6570032100")

def archive_hash(path,expected):
    require(isinstance(expected,str) and re.fullmatch(r"sha256:[a-f0-9]{64}",expected),"expected archive digest required")
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=64*1024**2,"invalid archive")
    require(digest(path.read_bytes())==expected,"archive digest mismatch")

def check_signature(manifest,signature,key):
    require(len(key)==44 and key.startswith(ED25519_PREFIX) and len(signature)==64,"not Ed25519")
    require(0<len(manifest)<=MAX_MEMBER,"invalid statement length")
    with tempfile.TemporaryDirectory() as root:
        root=Path(root)
        for name,raw in (("public.der",key),("manifest.json",manifest),("manifest.sig",signature)):
            (root/name).write_bytes(raw)
        proc=subprocess.run(["openssl","pkeyutl","-verify","-pubin","-keyform","DER",
            "-inkey",str(root/"public.der"),"-rawin","-in",str(root/"manifest.json"),
            "-sigfile",str(root/"manifest.sig")],capture_output=True,timeout=10)
        require(proc.returncode==0,"Ed25519 signature verification failed")

def read_members(path,names):
    with zipfile.ZipFile(path) as z:
        entries=z.namelist()
        require(len(entries)==len(set(entries)) and len(entries)<=256,"ambiguous ZIP")
        result={}
        for name in names:
            info=z.getinfo(name)
            require(not info.is_dir() and 0<info.file_size<=MAX_MEMBER,"invalid member")
            result[name]=z.read(info)
        return result

def verify(bom_archive,cold_archive,source_sha,run_id,bom_zip_sha,cold_zip_sha):
    archive_hash(bom_archive,bom_zip_sha);archive_hash(cold_archive,cold_zip_sha)
    gap=audit(bom_archive,source_sha)
    topology=handoff(gap,cold_archive,run_id)
    raw=read_members(cold_archive,(MANIFEST,SIGNATURE,KEY,INDEX,SUPPORT,RECEIPT,"lab-release-status.json"))
    check_signature(raw[MANIFEST],raw[SIGNATURE],raw[KEY])
    statement=json.loads(raw[MANIFEST]);receipt=json.loads(raw[RECEIPT])
    status=json.loads(raw["lab-release-status.json"])
    require(statement==receipt["statement"] and receipt["result"]=="PASS" and receipt["production_authorized"] is False
        and receipt["classification"]==statement["classification"]=="V3_E17_LAB_DISTRIBUTION"
        and receipt["statement_sha256"]==digest(raw[MANIFEST]) and receipt["public_key_sha256"]==digest(raw[KEY])
        and statement["source_sha"]==source_sha and statement["production_authorized"] is False
        and statement["schema_version"]==3 and statement["platform"]=="linux/amd64"
        and statement["bom_sha256"]==gap["bom_sha256"]
        and statement["sbom_index_sha256"]==digest(raw[INDEX])==status["sbom_index_sha256"]
        and statement["support_manifest_sha256"]==digest(raw[SUPPORT])
        and statement["archive_sha256"]==status["archive_sha256"],
        "signature receipt or distribution binding mismatch")
    original=json.loads(read_members(bom_archive,("distribution-signature-verify.json",))["distribution-signature-verify.json"])
    require(original==receipt,"producer and consumer signatures differ")
    return {"classification":"V3_INDEPENDENT_LAB_SIGNATURE_AUDIT","result":"PASS",
        "source_sha":source_sha,"ci_run_id":str(run_id),"archive_digests":{"bom":bom_zip_sha,"cold":cold_zip_sha},
        "statement_sha256":digest(raw[MANIFEST]),"public_key_sha256":digest(raw[KEY]),
        "bom_sha256":gap["bom_sha256"],"sbom_index_sha256":digest(raw[INDEX]),
        "support_manifest_sha256":digest(raw[SUPPORT]),"signature_algorithm":"Ed25519",
        "signature_trust":"ARCHIVED_EPHEMERAL_LAB_KEY_ONLY","payload_bytes_reverified":False,
        "product_registry_provenance":"NOT_ESTABLISHED","vulnerability_scan":"NOT_RUN",
        "production_authorized":False,"product_release":topology["result"]}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("bom_archive",type=Path);p.add_argument("cold_archive",type=Path)
    p.add_argument("source_sha");p.add_argument("run_id")
    p.add_argument("bom_zip_sha");p.add_argument("cold_zip_sha")
    a=p.parse_args()
    print(json.dumps(verify(a.bom_archive,a.cold_archive,a.source_sha,a.run_id,a.bom_zip_sha,a.cold_zip_sha),indent=2,sort_keys=True))
