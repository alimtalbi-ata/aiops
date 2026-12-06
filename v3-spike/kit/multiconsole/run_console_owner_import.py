"""One import-only E32 witness on the pinned console-LAB owner's cold image."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from prepare_console_runtime_support import (
    PRODUCER, RECEIVER, SOURCE, archive, bind, require, sha,
)

OLD_SOURCE = "8a08bef13c054a7c88418992de5614d6b0b073cf"
PROBE = "sha256:d56749212d5d4c1288f6ad88c354572f3a52ce0ec3168afdce673ee4ff82d67d"
MARKER = "ENTERPRISE_PROXY_DISPOSABLE_LAB_ONLY"
NAME = "enterprise-owner"


def inputs(producer, receiver, template):
    with archive(producer, PRODUCER) as p, archive(receiver, RECEIVER) as r:
        receipt = bind(p, r)
        image = json.loads(r.read("cold-images.json"))[NAME]
    require(template.is_file() and not template.is_symlink() and template.stat().st_size < 8192,
            "original import probe required")
    raw = template.read_bytes()
    require(sha(raw) == PROBE and raw.count(OLD_SOURCE.encode()) == 1, "import probe checksum")
    return receipt, image, raw.replace(OLD_SOURCE.encode(), SOURCE.encode())


def circle(receipt, image, script, docker):
    info = docker(["info", "--format", "{{json .}}"])
    d = json.loads(info)
    require(re.fullmatch(r"[a-f0-9-]{36}", d["ID"]) is not None
            and d["ID"] != receipt["producer_daemon"] and "name=rootless" in d["SecurityOptions"]
            and d["DockerRootDir"] == "/tmp/aiops-v3-rootless-ci/docker-data",
            "not a dedicated cold rootless receiver")
    ins, = json.loads(docker(["image", "inspect", image["reference"]]))
    labels = ins["Config"]["Labels"]
    require(ins["Id"] == image["engine_image_id"] and image["reference"] in ins["RepoDigests"]
            and labels.get("org.opencontainers.image.revision") == SOURCE
            and labels.get("io.aiops.scope") == MARKER, "foreign owner image")
    require(not ins["Config"].get("Volumes"), "image declares volumes")
    args = ["create", "-i", "--network", "none", "--pull", "never", "--read-only",
            "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "64", "--memory", "256m", "--entrypoint", "python",
            image["reference"], "-I", "-B", "-"]
    cid = docker(args).decode().strip()
    require(re.fullmatch(r"[a-f0-9]{64}", cid) is not None, "foreign container identity")
    try:
        row, = json.loads(docker(["inspect", cid]))
        host, cfg = row["HostConfig"], row["Config"]
        require(row["Id"] == cid and row["Image"] == image["engine_image_id"]
                and cfg["Image"] == image["reference"] and cfg["User"] == "1000:1000"
                and cfg["Entrypoint"] == ["python"] and cfg["Cmd"] == ["-I", "-B", "-"]
                and host["ReadonlyRootfs"] is True and host["Privileged"] is False
                and host["NetworkMode"] == "none" and not row["Mounts"] and not host["PortBindings"]
                and host["CapDrop"] == ["ALL"]
                and any(opt.startswith("no-new-privileges") for opt in host["SecurityOpt"])
                and all(not v.startswith(("V3_", "OLLAMA_", "OPENAI_")) for v in cfg["Env"]),
                "owner sandbox differs from expected")
        proof = json.loads(docker(["start", "--attach", "--interactive", cid], script))
        finished, = json.loads(docker(["inspect", cid]))
        require(finished["State"]["ExitCode"] == 0 and not finished["State"]["Running"],
                "owner did not exit successfully")
        require(proof["classification"] == "UNIFIED_E32_OWNER_IMPORT_ONLY"
                and proof["result"] == "PASS" and proof["source_sha"] == SOURCE
                and len(proof["files"]) == len(proof["modules"]) == 6
                and all(proof[k] is False for k in ("dependency_target_started",
                    "business_campaign_executed", "action_authorized", "production_authorized")),
                "foreign import-only result")
        return {"result": "IMPORT_ONLY_PASS", "producer_sha": SOURCE,
                "image": image["reference"], "probe_daemon": d["ID"],
                "original_receiver_daemon": receipt["receiver_daemon"], "proof": proof}
    finally:
        docker(["rm", "-f", cid])


def isolated_docker(args, stdin=None):
    e = dict(os.environ)
    uid = os.getuid()
    socket = Path(f"/run/user/{uid}/docker.sock")
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("GITHUB_REF_NAME") == "v3-spike/po-shared-runtime-20261204"
            and uid != 0 and socket.is_socket() and not socket.is_symlink()
            and socket.stat().st_uid == uid, "dedicated rootless socket required")
    for key in ("DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
        e.pop(key, None)
    e["DOCKER_HOST"] = "unix://" + str(socket)
    return subprocess.run(["docker", *args], input=stdin, env=e, check=True,
                          capture_output=True, timeout=30).stdout


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("producer_zip", "receiver_zip", "original_probe"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--execute", action="store_true", help="use only an active dedicated CI cold receiver with the exact owner image")
    a = cli.parse_args()
    try:
        receipt, image, script = inputs(a.producer_zip, a.receiver_zip, a.original_probe)
        out = (circle(receipt, image, script, isolated_docker) if a.execute else
               {"result": "IMPORT_ONLY_INPUTS_VERIFIED", "source_sha": SOURCE, "image": image,
                "receiver_daemon": receipt["receiver_daemon"], "probe_sha256": sha(script),
                "import_executed": False, "business_campaign_executed": False,
                "production_authorized": False})
        print(json.dumps(out, sort_keys=True))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        cli.exit(2, f"import preflight refused: {exc}\n")
