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


def _guard_rootless_producer():
    """Only the existing isolated E17 producer, never an arbitrary daemon."""
    root="/tmp/aiops-v3-rootless-ci"
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getuid()!=0 and os.getenv("V3_ROOT")==root
            and not os.getenv("DOCKER_CONTEXT")
            and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock",
            "isolated rootless producer required")
    require("name=rootless" in json.loads(docker("info","--format","{{json .SecurityOptions}}"))
            and docker("info","--format","{{.DockerRootDir}}")==root+"/docker-data",
            "foreign rootless producer")


def _audit_core_image(root, *, expected_source, verified_runtime):
    guard()
    return _audit_content(root,expected_source=expected_source,verified_runtime=verified_runtime)


def _audit_producer_core_image(root, *, expected_source, verified_runtime):
    _guard_rootless_producer()
    return _audit_content(root,expected_source=expected_source,verified_runtime=verified_runtime,
                          expected_class="DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM")


def _audit_content(root, *, expected_source, verified_runtime, expected_class="DISPOSABLE_POC_IMAGE_BOM"):
    require(type(verified_runtime) is dict and verified_runtime.get("source_sha")==expected_source
            and verified_runtime.get("classification")==expected_class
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
    return dict(classification="V3_E34_CORE_PACKAGE_CONTENT_ONLY",
                result="PASS",source_sha=expected_source,manifest_digest=manifest,
                engine_image_id=engine_id,files=hashes,container_started=False,
                runtime_qualified=False,production_authorized=False)
