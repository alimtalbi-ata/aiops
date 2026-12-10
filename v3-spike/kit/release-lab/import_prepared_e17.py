"""Import the exact signed E17 OCI inventory; no application startup."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import zipfile
import time
from types import SimpleNamespace
from urllib.request import build_opener, ProxyHandler
from full_enterprise_producer_pins import (
    NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require,
)
from oci_import import restore

PHASE = "receiver-preflight"

def local_docker():
    uid = os.getuid()
    require(uid != 0, "non-root LAB required")
    sock = Path(f"/run/user/{uid}/docker.sock")
    require(stat.S_ISSOCK(sock.lstat().st_mode) and sock.stat().st_uid == uid,
            "local rootless socket required")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
           "XDG_RUNTIME_DIR": str(sock.parent)}
    def docker(*cmd, timeout=300):
        return subprocess.check_output(
            ["docker", "--host", "unix://" + str(sock), *cmd],
            env=env, stderr=subprocess.PIPE, text=True, timeout=timeout).strip()
    return docker


def verify_registry(docker, reg):
    require(not any(docker(*cmd) for cmd in (("container", "ls", "-aq"), ("volume", "ls", "-q"))),
            "dedicated unused LAB engine required")
    require(re.fullmatch(r"docker\.io/library/registry@sha256:[a-f0-9]{64}", reg),
            "invalid registry bootstrap")
    image, = json.loads(docker("image", "inspect", reg))
    # Docker can display Docker Hub official images without the canonical prefix.
    # Accept only equivalent names with the exact signed digest, never a tag.
    digest = reg.split("@", 1)[1]
    aliases = {name + "@" + digest for name in
               ("registry", "library/registry", "docker.io/library/registry", "docker.io/registry")}
    require(bool(aliases.intersection(image.get("RepoDigests") or ())) and
            (image["Os"], image["Architecture"]) == ("linux", "amd64"),
            "pre-provisioned signed registry required")
    require(set(docker("image", "ls", "-aq", "--no-trunc").splitlines()) == {image["Id"]},
            "foreign images on dedicated engine")


def check_registry_before_staging(archives):
    """Authenticate the small support ZIP, then use local Docker reads only."""
    global PHASE
    PHASE = "signed-support"
    from check_named_e17_signed_support import check
    from full_enterprise_producer_pins import NAMES
    require(archives.is_dir() and archives.resolve() == archives.absolute(), "real archive directory required")
    pin_path = Path(__file__).resolve().parents[3] / ".github/lab-pins/e17-named-ab91c2c9.json"
    receipt = check(pin_path, archives / (NAMES[0] + ".zip"))
    PHASE = "local-registry"
    docker = local_docker()
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless engine required")
    daemon = docker("info", "--format", "{{.ID}}")
    require(daemon != read_json(pin_path)["producer_daemon_id"], "producer daemon refused")
    verify_registry(docker, receipt["registry_reference"])
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    print(json.dumps({"stage": "SIGNED_REGISTRY_LOCAL_READY", "oci_payload_staged": False,
                      "production_authorized": False}, sort_keys=True))


def run(root):
    global PHASE
    uid = os.getuid()
    st = root.stat()
    require(uid != 0 and root.resolve() == root and stat.S_ISDIR(st.st_mode)
            and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o700,
            "private non-root LAB receiver required")
    docker = local_docker()
    PHASE = "docker-rootless"
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless engine required")
    daemon = docker("info", "--format", "{{.ID}}")
    PHASE = "signed-pins"
    pins = read_json(Path(__file__).resolve().parents[3] /
                     ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256
            and daemon != pins["producer_daemon_id"], "foreign pins or producer daemon")
    expected = SimpleNamespace(key_sha=pins["public_der_sha256"],
                               producer_daemon=pins["producer_daemon_id"],
                               bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    require((root / "receiver-inbox").is_dir() and not (root / "receiver-inbox").is_symlink(),
            "private inbox required")
    PHASE = "signed-admission"
    signed, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=NAMED_SOURCE, named_e17=True)
    # This first import is limited to a dedicated empty engine apart from its
    # already provisioned signed registry bootstrap image.
    reg = signed["statement"]["registry_reference"]
    PHASE = "registry-image"
    verify_registry(docker, reg)
    PHASE = "payload-verification"
    content = root / "full-receiver-content"
    from oci_transport import verify
    verify(content, expected.bom_sha)
    report = root / "lab-import-receipt.json"
    require(not os.path.lexists(report), "existing import receipt")
    PHASE = "loopback-port"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 15080))
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    PHASE = "registry-start"
    cid = docker("run", "-d", "--pull", "never", "--name", "v3-lab-oci-bootstrap",
                 "-p", "127.0.0.1:15080:5000", reg)
    require(re.fullmatch(r"[a-f0-9]{64}", cid), "invalid registry container")
    try:
        PHASE = "registry-readiness"
        for i in range(30):
            try:
                with build_opener(ProxyHandler({})).open("http://127.0.0.1:15080/v2/",
                                                       timeout=3) as response:
                    require(response.status == 200, "registry unavailable")
                break
            except OSError:
                if i == 29:
                    raise
                time.sleep(1)
        PHASE = "registry-restore"
        result = restore(content, expected.bom_sha, port=15080)
        require(result["manifests"] == {k:v["manifest_digest"] for k,v in bom["images"].items()},
                "manifest closure mismatch")
        PHASE = "image-pull-and-identity"
        # Docker's engine Id is not necessarily the platform config digest.
        # Reuse the same platform readback as the qualified cold receiver.
        import sys
        reader = Path(__file__).resolve().parents[1] / "poc-image-bom.py"
        reader_env = dict(env, DOCKER_HOST="unix://" + str(sock))
        for service, row in sorted(bom["images"].items()):
            PHASE = "image-pull-and-identity:" + service
            ref = row["reference"]
            docker("pull", "--platform", "linux/amd64", ref)
            actual, = json.loads(docker("image", "inspect", ref))
            require(ref in (actual.get("RepoDigests") or ()) and
                    actual["Id"] == row["engine_image_id"] and
                    (actual["Os"], actual["Architecture"]) == ("linux", "amd64"),
                    "restored engine identity mismatch")
            PHASE = "platform-config-readback:" + service
            config = subprocess.check_output(
                [sys.executable, "-c",
                 "import runpy,sys,pathlib; print(runpy.run_path(sys.argv[1])['platform_config'](sys.argv[2],pathlib.Path(sys.argv[3])))",
                 str(reader), ref, str(root)], env=reader_env, text=True,
                stderr=subprocess.PIPE, timeout=300).strip()
            require(config == row["config_digest"], "restored platform config mismatch")
    finally:
        if docker("info", "--format", "{{.ID}}") == daemon:
            docker("rm", "-f", "-v", cid)
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    receipt = {"classification": "V3_E17_LAB_IMPORT_ONLY", "source_sha": NAMED_SOURCE,
               "bom_sha256": expected.bom_sha, "receiver_daemon": daemon,
               "images": len(bom["images"]), "application_containers_started": 0,
               "runtime_qualified": False, "production_authorized": False}
    with report.open("x") as f:
        json.dump(receipt, f, sort_keys=True)
    print(json.dumps(receipt, sort_keys=True))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receiver", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    parser.add_argument("--registry-preflight", action="store_true",
                        help="treat the positional path as the original archive directory")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.registry_preflight:
            check_registry_before_staging(args.receiver.absolute())
        else:
            run(args.receiver.absolute())
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        if args.registry_preflight:
            raise SystemExit(f"V3_E17_REGISTRY_PREFLIGHT_REJECTED phase={PHASE}; no OCI staging") from None
        raise SystemExit(f"V3_E17_LAB_IMPORT_REJECTED phase={PHASE} type={type(error).__name__}; no automatic retry") from None

if __name__ == "__main__":
    main()
