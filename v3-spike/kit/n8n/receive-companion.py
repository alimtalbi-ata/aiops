"""Validate and load the n8n companion Docker export in a disposable receiver."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

NATIVE = "n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c"
TAGS = {"v3-n8n-gateway:ci", "v3-n8n-native:ci"}

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def digest(path):
    require(path.is_file() and not path.is_symlink(), "regular file required")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def main(root, expected_manifest, out, existing_enterprise=False):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted" and os.getuid()!=0, "disposable receiver only")
    require(os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock", "rootless socket")
    require("name=rootless" in run("docker","info","--format","{{json .SecurityOptions}}"), "rootless daemon")
    require(run("docker","info","--format","{{.DockerRootDir}}")=="/tmp/aiops-v3-rootless-ci/docker-data", "dedicated daemon")
    require(not root.is_symlink() and root.is_dir() and {p.name for p in root.iterdir()}=={"manifest.json","gateway-receipt.json","images.tar.gz"}, "export closure")
    require(re.fullmatch(r"[a-f0-9]{64}",expected_manifest) and digest(root/"manifest.json")==expected_manifest, "manifest identity")
    m=json.loads((root/"manifest.json").read_text())
    require(m["classification"]=="V3_N8N_COMPANION_DOCKER_EXPORT_ONLY" and m["native_source"]==NATIVE and m["production_authorized"] is False and m["core_connected"] is False and m["cold_load_qualified"] is False, "export scope")
    require(set(m["images"])==TAGS and all(re.fullmatch(r"sha256:[a-f0-9]{64}",v) for v in m["images"].values()), "image inventory")
    require(digest(root/"images.tar.gz")==m["archive_sha256"] and digest(root/"gateway-receipt.json")==m["gateway_receipt_sha256"], "member integrity")
    r=json.loads((root/"gateway-receipt.json").read_text())
    require(r["result"]=="PASS" and r["embedded"] is True and r["native_health"] is True and r["unauthenticated_denied"] is True and r["image_id"]==m["images"]["v3-n8n-gateway:ci"] and r["production_authorized"] is False, "gateway qualification")
    if existing_enterprise:
        receipt_path=Path("/tmp/aiops-v3-rootless-ci/receiver-proof/receipt.json")
        require(receipt_path.is_file() and not receipt_path.is_symlink(), "Enterprise receiver receipt")
        base=json.loads(receipt_path.read_text())
        require(base["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER" and base["result"]=="PASS"
                and (base["source_sha"],base["bom_sha256"]) in {("e582cf2cbce253e34354cd3adae120fb8d2079fc","sha256:99e4105178ac747149bdbaf6e15523e2f001b9b1518149980dc071eac2717b96"),("62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3","sha256:f00108bf25b4aa0523efb3dfbb661c9966ebb2545043022b51c00cb195aa6c9c")}
                and base["receiver_daemon"]==run("docker","info","--format","{{.ID}}")
                and base["production_authorized"] is False, "exact installed Enterprise receiver")
        require(bool(run("docker","ps","-q","--filter","label=com.docker.compose.project=v3-console-cold-ci","--filter","label=com.docker.compose.service=core")), "live installed Core")
    else:
        require(not run("docker","image","ls","-aq") and not run("docker","ps","-aq"), "empty receiver")
    before=set(run("docker","image","ls","--format","{{.Repository}}:{{.Tag}}").splitlines())
    require(not before.intersection(TAGS), "companion already present")
    subprocess.run(["docker","load","-i",str(root/"images.tar.gz")],check=True)
    require(set(run("docker","image","ls","--format","{{.Repository}}:{{.Tag}}").splitlines())==before | TAGS, "loaded image closure")
    for tag, identity in m["images"].items():
        row,=json.loads(run("docker","image","inspect",tag))
        require(row["Id"]==identity and row["Os"]=="linux" and row["Architecture"]=="amd64", "loaded image identity")
    require(run("docker","run","--rm","--pull","never","--network","none","--read-only","--entrypoint","python","v3-n8n-gateway:ci","-c",'import os,hashlib;assert os.getuid()==1000;print(hashlib.sha256(open("/lab/gateway.py","rb").read()).hexdigest())')==r["gateway_sha256"], "embedded code identity")
    with out.open("x") as f:
        json.dump({"result":"PASS","classification":"V3_N8N_COMPANION_COLD_LOAD_ONLY","manifest_sha256":expected_manifest,"images":m["images"],"source_sha":r["source_sha"],"cold_load_qualified":not existing_enterprise,"enterprise_daemon_load":existing_enterprise,"core_connected":False,"production_authorized":False},f,sort_keys=True)

if __name__=="__main__":
    require(len(sys.argv)==4 or (len(sys.argv)==5 and sys.argv[4]=="--existing-enterprise"), "explicit receiver mode")
    main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),len(sys.argv)==5)
