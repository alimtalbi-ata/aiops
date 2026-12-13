"""Check the exact Core image contents for E34 before any new business recipe.

Only trusted producer/receiver code calls this function after validating its
signed runtime BOM. The image is never started; nothing is built or pulled.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from distribution_manifest import read_regular, require
from novashop_signed_distribution import docker, guard


_REQUIRED = (
    "core/v3_novashop_s3_reconcile.py",
    "core/v3_novashop_s3_installed_read.py",
    "core/v3_novashop_s3_installed_pg.py",
    "shared/novashop_s3_closure.py",
    "shared/novashop_s3_contract.py",
)
_LIMIT = 256 * 1024


def _source_blobs(root, expected_source):
    require(type(expected_source) is str and re.fullmatch(r"[a-f0-9]{40}",expected_source),
            "missing reviewed Core source")
    head=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=10).strip()
    require(head==expected_source,"different Core checkout")
    blobs={}
    for path in _REQUIRED:
        data=subprocess.check_output(["git","-C",str(root),"show",expected_source+":app/"+path],timeout=10)
        require(0<len(data)<=_LIMIT,"missing or oversized Core source: "+path)
        blobs[path]=data
    return blobs


def _audit_files(blobs, read_installed):
    require(set(blobs)==set(_REQUIRED),"incomplete Core package selection")
    result={}
    for path in _REQUIRED:
        current=read_installed(path)
        require(type(current) is bytes and current==blobs[path],"installed Core file differs: "+path)
        result[path]=hashlib.sha256(current).hexdigest()
    return result


def _audit_core_image(root, *, expected_source, verified_runtime):
    guard()
    require(type(verified_runtime) is dict and verified_runtime.get("source_sha")==expected_source
            and verified_runtime.get("classification")=="DISPOSABLE_POC_IMAGE_BOM"
            and verified_runtime.get("production_authorized") is False,"foreign verified LAB runtime")
    blobs=_source_blobs(root,expected_source)
    core=verified_runtime["images"]["core"]
    ref,engine_id,manifest=(core[k] for k in ("reference","engine_image_id","manifest_digest"))
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",engine_id)
            and re.fullmatch(r"sha256:[a-f0-9]{64}",manifest)
            and ref=="127.0.0.1:15080/aiops-v3/core@"+manifest,"unbound Core image identity")
    image,=json.loads(docker("image","inspect",ref))
    require((image["Id"],image["Os"],image["Architecture"])==(engine_id,"linux","amd64"),
            "wrong installed Core image/platform")
    hashes=_audit_inert(engine_id,blobs)
    return dict(classification="V3_E34_CORE_PACKAGE_CONTENT_ONLY",
                result="PASS",source_sha=expected_source,manifest_digest=manifest,
                engine_image_id=engine_id,files=hashes,container_started=False,
                runtime_qualified=False,production_authorized=False)


def _audit_inert(engine_id, blobs):
    cid=docker("create","--pull","never","--network","none","--read-only",
               "--entrypoint","/bin/false",engine_id)
    require(re.fullmatch(r"[a-f0-9]{64}",cid),"ambiguous inspection container")
    try:
        readback,=json.loads(docker("inspect","--type","container",cid))
        require(readback["Image"]==engine_id and readback["State"]["Status"]=="created"
                and readback["State"]["Running"] is False
                and readback["HostConfig"]["NetworkMode"]=="none"
                and readback["HostConfig"]["ReadonlyRootfs"] is True,
                "Core inspection container is not inert")
        with tempfile.TemporaryDirectory() as temp:
            def read(path):
                dst=Path(temp)/path.replace("/","_")
                docker("cp",cid+":/app/"+path,str(dst))
                return read_regular(dst,_LIMIT)
            hashes=_audit_files(blobs,read)
    finally:
        docker("rm","-v",cid)
    return hashes


def _audit_rootless_producer(root, *, expected_source, verified_export_bom):
    """Reuse the inert check after the producer verifies its OCI export, before signing."""
    base=Path("/tmp/aiops-v3-rootless-ci")
    socket=f"unix:///run/user/{os.getuid()}/docker.sock"
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==socket and not os.getenv("DOCKER_CONTEXT")
            and os.getenv("V3_ROOT")==str(base),"disposable rootless producer required")
    info=json.loads(docker("info","--format","{{json .}}"))
    require("name=rootless" in info.get("SecurityOptions",[])
            and info.get("DockerRootDir")==str(base/"docker-data"),"wrong rootless producer")
    require(Path(verified_export_bom)==base/"e17-content-export/image-bom.json",
            "expected verified producer export")
    raw=read_regular(Path(verified_export_bom),1024**2)
    bom=json.loads(raw)
    require(bom.get("classification")=="DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM"
            and bom.get("source_sha")==expected_source and bom.get("production_authorized") is False
            and len(bom["images"])==11,"wrong producer BOM")
    row=bom["images"]["core"]; ref,manifest,config=(row[k] for k in ("reference","manifest_digest","config_digest"))
    require(all(re.fullmatch(r"sha256:[a-f0-9]{64}",v) for v in (manifest,config))
            and ref=="127.0.0.1:15080/aiops-v3/core@"+manifest,"foreign Core image")
    blobs=_source_blobs(root,expected_source)
    image,=json.loads(docker("image","inspect",ref))
    engine_id=image["Id"]
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",engine_id)
            and (image["Os"],image["Architecture"])==("linux","amd64"),"wrong Core engine image")
    hashes=_audit_inert(engine_id,blobs)
    return dict(classification="V3_E34_CORE_PRODUCER_CONTENT_ONLY",result="PASS",
                source_sha=expected_source,bom_sha256=hashlib.sha256(raw).hexdigest(),
                manifest_digest=manifest,config_digest=config,engine_image_id=engine_id,
                files=hashes,container_started=False,runtime_qualified=False,production_authorized=False)
