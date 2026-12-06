"""Read-only handoff of the exact Console producer/receiver tuple; no Docker."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"release-lab"))
from distribution_manifest import ENTERPRISE_CONSOLE_CLASSIFICATION, verify
from oci_transport import read_bom

SIGNED="v3-enterprise-console-release-signed-producer"
OCI="v3-enterprise-console-release-oci-content"


def require(ok, msg):
    if not ok: raise ValueError(msg)


def sha(b):
    return "sha256:"+hashlib.sha256(b).hexdigest()


def handoff(meta, zip_path, *, source_sha, head_branch, producer_run, now=None):
    now=now or datetime.now(timezone.utc)
    r=meta["run"]
    require(isinstance(source_sha,str) and re.fullmatch(r"[a-f0-9]{40}",source_sha)
            and r["id"]==producer_run and r["head_sha"]==source_sha and r["head_branch"]==head_branch
            and r["path"]==".github/workflows/v3-console-release.yml" and r["event"]=="push"
            and r["status"]=="completed" and r["conclusion"]=="success","foreign producer run")
    jobs=[j for j in meta["jobs"] if j["name"]=="producer"]
    require(len(jobs)==1 and jobs[0]["status"]=="completed" and jobs[0]["conclusion"]=="success","producer job did not run successfully")
    pairs=meta["artifacts"]; artifacts={r["name"]:r for r in pairs}
    require(len(pairs)==len(artifacts)==2 and set(artifacts)=={SIGNED,OCI},"missing or duplicate artifacts")
    for a in artifacts.values():
        require(type(a["id"]) is int and a["id"]>0 and type(a["size_in_bytes"]) is int and a["size_in_bytes"]>0
                and a["expired"] is False and datetime.fromisoformat(a["expires_at"].replace("Z","+00:00"))>now
                and re.fullmatch(r"sha256:[a-f0-9]{64}",a["digest"]),"invalid or expired artifact")
    pinned=artifacts[SIGNED]
    require(not zip_path.is_symlink() and zip_path.is_file()
            and zip_path.stat().st_size==pinned["size_in_bytes"]<=32*1024*1024,"wrong signed ZIP size")
    raw=zip_path.read_bytes()
    require(sha(raw)==pinned["digest"],"wrong signed ZIP hash")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and sum(m.file_size for m in z.infolist())<=64*1024*1024
                and z.testzip() is None,"invalid signed ZIP")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            for name in ("manifest.json","manifest.sig","public.der"):
                (base/name).write_bytes(z.read("proof/auth/"+name))
            claimed=json.loads((base/"manifest.json").read_bytes())
            key=sha((base/"public.der").read_bytes())
            daemon=claimed["producer_daemon_id"]
            s=verify(base/"manifest.json",base/"manifest.sig",base/"public.der",key,source_sha,daemon,
                     classification=ENTERPRISE_CONSOLE_CLASSIFICATION)["statement"]
        bom_raw=z.read("proof/image-bom.json")
        bom=read_bom(bom_raw)
        m=json.loads(z.read("bundle/console-distribution-manifest.json"))
        ret=json.loads(z.read("proof/receipt.json"))
        require(s["bom_sha256"]==ret["bom_sha256"]==sha(bom_raw)==sha(z.read("bundle/enterprise-console-bom.json"))
                and s["support_manifest_sha256"]==sha(z.read("bundle/console-distribution-manifest.json"))
                and s["support_verifier_sha256"]==sha(z.read("proof/console-release-bind.py"))
                and s["sbom_index_sha256"]==sha(z.read("proof/sbom/index.json"))
                and ret["archive_sha256"]==s["archive_sha256"] and ret["public_key_sha256"]==key,
                "signature and producer receipt bindings differ")
        require(ret["result"]=="PASS" and ret["source_sha"]==ret["producer_checkout_sha"]==m["source_sha"]==m["producer_checkout_sha"]==source_sha
                and type(ret["images"]) is int and ret["images"]==len(bom["images"])==17
                and not any(o["production_authorized"] for o in (s,bom,m,ret))
                and ret["runtime_qualified"] is ret["cold_install_qualified"] is False,"wrong producer receipt")
        require({n[7:]:sha(z.read(n))[7:] for n in names
                 if n.startswith("bundle/") and n!="bundle/console-distribution-manifest.json"}==m["files"],
                "incomplete signed support")
    return {"classification":"SIGNED_CONSOLE_PINS_ONLY","result":"PASS","producer_job":jobs[0]["id"],
            "receiver_tuple":[source_sha,source_sha,key,daemon,s["bom_sha256"],s["archive_sha256"],str(producer_run)],
            "artifact_transport":[artifacts[SIGNED],artifacts[OCI]],"target":bom["images"]["e17-target"]["reference"],
            "content_zip_bytes_checked":False,"runtime_qualified":False,"production_authorized":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata",type=Path);p.add_argument("producer_zip",type=Path)
    p.add_argument("source");p.add_argument("branch");p.add_argument("run",type=int)
    args=p.parse_args()
    print(json.dumps(handoff(json.loads(args.metadata.read_text()),args.producer_zip,
                             source_sha=args.source,head_branch=args.branch,producer_run=args.run),indent=2,sort_keys=True))
