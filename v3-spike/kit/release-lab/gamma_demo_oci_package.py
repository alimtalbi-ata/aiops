"""Read the exact source-owned GAMMA demo from the exported Full Enterprise BOM.
Producer-only, no container application start, no new pull, no signed-state claim.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from distribution_manifest import read_regular, require
from novashop_e34_core_package import _guard_rootless_producer
from novashop_signed_distribution import docker
from oci_transport import read_bom, digest, FULL_ENTERPRISE_PROFILE

SECTIONS = ("enterprise-discovery", "novashop-discovery", "storage-demo", "nova-e34-physical")
LIMIT = 512 * 1024


def source_bytes(repo, source):
    require(re.fullmatch(r"[a-f0-9]{40}", source), "invalid source SHA")
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True, timeout=10).strip()
    require(head == source, "different GAMMA checkout")
    raw = subprocess.check_output(["git", "-C", str(repo), "show", source + ":v3-spike/vertical/operator.html"], timeout=10)
    require(0 < len(raw) <= LIMIT, "missing or oversized GAMMA operator")
    html = raw.decode("utf-8")
    require(html.count("<script>") == html.count("</script>") == 1, "operator script structure")
    require(all(html.count('id="' + section + '"') == 1 for section in SECTIONS), "demo section closure")
    return raw


def audit(repo, bom_path, source):
    _guard_rootless_producer()
    raw_bom = Path(bom_path).read_bytes()
    full = read_bom(raw_bom)
    require(full["classification"] == FULL_ENTERPRISE_PROFILE and full["source_sha"] == source
            and full["production_authorized"] is False, "foreign Enterprise BOM")
    expected = source_bytes(repo, source)
    gamma = full["images"]["gamma"]
    ref, engine, manifest = (gamma[k] for k in ("reference", "engine_image_id", "manifest_digest"))
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", engine)
            and re.fullmatch(r"sha256:[a-f0-9]{64}", manifest)
            and ref == "127.0.0.1:15080/aiops-v3/gamma@" + manifest, "unbound GAMMA image")
    image, = json.loads(docker("image", "inspect", ref))
    require((image["Id"], image["Os"], image["Architecture"]) == (engine, "linux", "amd64"), "wrong GAMMA image")
    cid = docker("create", "--pull", "never", "--network", "none", "--read-only", "--entrypoint", "/bin/false", engine)
    require(re.fullmatch(r"[a-f0-9]{64}", cid), "ambiguous inspection container")
    try:
        inspection, = json.loads(docker("inspect", "--type", "container", cid))
        require(inspection["Image"] == engine and inspection["State"]["Status"] == "created"
                and inspection["State"]["Running"] is False
                and inspection["HostConfig"]["NetworkMode"] == "none"
                and inspection["HostConfig"]["ReadonlyRootfs"] is True, "inspection container not inert")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "operator.html"
            docker("cp", cid + ":/lab/vertical/operator.html", str(path))
            installed = read_regular(path, LIMIT)
            require(installed == expected, "packaged operator differs from source")
        inspection, = json.loads(docker("inspect", "--type", "container", cid))
        require(inspection["State"]["Status"] == "created" and inspection["State"]["Running"] is False,
                "unexpected GAMMA container start")
    finally:
        docker("rm", "-v", cid)
    return {
        "classification": "V3_GAMMA_DEMO_PACKAGE_CONTENT_ONLY",
        "result": "PASS", "source_sha": source, "distribution_bom_sha256": digest(raw_bom),
        "image_reference": ref, "manifest_digest": manifest, "engine_image_id": engine,
        "operator_sha256": hashlib.sha256(installed).hexdigest(),
        "sections": list(SECTIONS), "container_started": False,
        "runtime_qualified": False, "production_authorized": False,
    }


if __name__ == "__main__":
    repo, bom, source, out = sys.argv[1:]
    report = audit(Path(repo), Path(bom), source)
    with Path(out).open("x") as f:
        json.dump(report, f, sort_keys=True, indent=2)
        f.write("\n")
    print(json.dumps(report, sort_keys=True))
