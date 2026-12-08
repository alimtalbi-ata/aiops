"""Verify and cold-load the exact signed LAB registry bootstrap, no remote pulls."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from distribution_manifest import canonical, sha, read_regular, write_new, SPKI_PREFIX
import hashlib

MANIFEST="sha256:c5beabacd86c17434fbb426845043c662308ab8964224efc9818ecf4ee194d40"
KEY="sha256:f59712fe2f05a798196f87c794e071d45c63dcc1b46e6b465dc2612b47744b29"
ARCHIVE="sha256:13cd40744027b8d2ffb22feabea50faff9d650d1033de97b0c86b6c7bd1903ed"
REF="docker.io/library/registry@sha256:a3d8aaa63ed8681a604f1dea0aa03f100d5895b6a58ace528858a7b332415373"
TAG="v3-enterprise-registry-bootstrap:ci"
SOURCE="62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3"
BOM="sha256:f00108bf25b4aa0523efb3dfbb661c9966ebb2545043022b51c00cb195aa6c9c"
PRODUCER="6e863e22-1f1e-4abe-bcf2-d097ddb60cb3"

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def docker(*args):
    return subprocess.check_output(["docker",*args],text=True,timeout=60).strip()

def verify(root, expected_ref):
    require(root.is_dir() and root.resolve()==root and {p.name for p in root.iterdir()}==
            {"manifest.json","manifest.sig","public.der","registry.tar.gz"},"registry archive closure")
    require(all(p.is_file() and not p.is_symlink() for p in root.iterdir()),"regular archive files")
    raw=read_regular(root/"manifest.json",16384)
    sig=read_regular(root/"manifest.sig",64)
    key=read_regular(root/"public.der",44)
    require(sha(raw)==MANIFEST and sha(key)==KEY and len(sig)==64 and len(key)==44 and key.startswith(SPKI_PREFIX),"pinned registry trust")
    with tempfile.TemporaryDirectory(prefix="v3-registry-verify-") as tmp:
        p=pathlib.Path(tmp)
        for name,value in (("manifest",raw),("sig",sig),("key",key)):
            write_new(p/name,value)
        subprocess.run(["openssl","pkeyutl","-verify","-pubin","-keyform","DER","-inkey",str(p/"key"),"-rawin","-in",str(p/"manifest"),"-sigfile",str(p/"sig")],check=True,timeout=15)
    m=json.loads(raw)
    require(raw==canonical(m) and m["classification"]=="V3_ENTERPRISE_LAB_REGISTRY_BOOTSTRAP_EXPORT_ONLY" and m["result"]=="PASS","signed export classification")
    require(m["source_sha"]==SOURCE and m["source_bom_sha256"]==BOM and m["producer_run"]==48012824244 and m["producer_checkout_sha"]=="d77b024453d848e764d93a802c647ba9cdefb4b8" and m["producer_daemon"]==PRODUCER,"producer tuple")
    require(m["registry_reference"]==expected_ref==REF and m["tag"]==TAG and m["platform"]=="linux/amd64" and m["signature_scope"]=="EPHEMERAL_LAB" and m["production_authorized"] is False and m["offline_startup_qualified"] is False,"signed reference and scope")
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",m["image_id"]) and m["archive_sha256"]==ARCHIVE,"signed image identity")
    with (root/"registry.tar.gz").open("rb") as f:
        require("sha256:"+hashlib.file_digest(f,"sha256").hexdigest()==ARCHIVE,"registry payload digest")
    return m

def receive(root, out, expected_ref):
    e=os.environ
    require(e.get("GITHUB_ACTIONS")=="true" and e.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0,"disposable CI only")
    require(e.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock" and docker("info","--format","{{.DockerRootDir}}")=="/tmp/aiops-v3-rootless-ci/docker-data" and "name=rootless" in docker("info","--format","{{json .SecurityOptions}}"),"private rootless daemon")
    require(not docker("image","ls","-aq") and not docker("ps","-aq") and not docker("volume","ls","-q"),"empty receiver")
    daemon=docker("info","--format","{{.ID}}")
    require(daemon!=PRODUCER and re.fullmatch(r"[a-f0-9-]{36}",daemon),"independent daemon")
    m=verify(root,expected_ref)
    subprocess.run(["docker","load","-i",str(root/"registry.tar.gz")],check=True,timeout=180)
    require(set(docker("image","ls","--format","{{.Repository}}:{{.Tag}}").splitlines())=={TAG},"tag closure")
    require(set(docker("image","ls","-aq","--no-trunc").splitlines())=={m["image_id"]},"image closure")
    actual,=json.loads(docker("image","inspect",TAG))
    require(actual["Id"]==m["image_id"] and actual["Os"]=="linux" and actual["Architecture"]=="amd64" and not docker("ps","-aq"),"loaded image identity")
    write_new(out,canonical({"classification":"V3_ENTERPRISE_LAB_REGISTRY_BOOTSTRAP_COLD_LOAD_ONLY","result":"PASS","registry_reference":REF,"tag":TAG,"image_id":m["image_id"],"manifest_sha256":MANIFEST,"archive_sha256":ARCHIVE,"receiver_daemon":daemon,"cold_load_qualified":True,"product_runtime_started":False,"external_registry_pull":False,"offline_startup_qualified":False,"production_authorized":False}))
    return TAG

if __name__=="__main__":
    require(len(sys.argv)==4,"receive-registry-bootstrap.py DIR RECEIPT EXPECTED_REFERENCE")
    receive(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),sys.argv[3])
