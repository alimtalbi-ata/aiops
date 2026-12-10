"""Activate and operate the exact signed GLPI LAB profile in a separate project."""
import argparse
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
from types import SimpleNamespace
from full_enterprise_producer_pins import (
    NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require,
)
from runtime_payload import read_regular, safe_path, sha
from e17_lab_status import status as base_status

HERE = Path(__file__).resolve().parent
ROLES = {"db": "glpi-db", "glpi": "glpi"}

def operate(args):
    uid = os.getuid()
    root = args.receiver.absolute()
    st = root.lstat()
    require(uid != 0 and root.resolve() == root and stat.S_ISDIR(st.st_mode)
            and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o700
            and re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", args.project),
            "private LAB receiver required")
    project = args.project + "-glpi"
    socket = Path(f"/run/user/{uid}/docker.sock")
    st = socket.lstat()
    require(stat.S_ISSOCK(st.st_mode) and st.st_uid == uid, "local rootless socket required")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
           "XDG_RUNTIME_DIR": str(socket.parent)}
    def docker(*cmd, timeout=60):
        return subprocess.check_output(["docker", "--host", "unix://" + str(socket), *cmd],
            env=env, text=True, stderr=subprocess.PIPE, timeout=timeout).strip()
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"), "rootless required")
    daemon = docker("info", "--format", "{{.ID}}")
    pins = read_json(HERE.parents[2] / ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256
            and daemon != pins["producer_daemon_id"], "foreign pins or producer daemon")
    expected = SimpleNamespace(key_sha=pins["public_der_sha256"], producer_daemon=pins["producer_daemon_id"],
                               bom_sha=pins["bom_sha256"], archive_sha=pins["content_tar_sha256"])
    signed, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=NAMED_SOURCE, named_e17=True)
    source = root / "receiver-inbox" / "bundle"
    raw = read_regular(safe_path(source, "console-distribution-manifest.json"))
    require(sha(raw) == signed["statement"]["support_manifest_sha256"], "support changed")
    profile = read_regular(safe_path(source, "compose.glpi.yml"))
    require(sha(profile)[7:] == json.loads(raw)["files"]["compose.glpi.yml"], "unsealed GLPI profile")
    def resources(kind, name=project):
        flag = "-aq" if kind == "container" else "-q"
        return docker(kind, "ls", flag, "--filter", "label=com.docker.compose.project=" + name).splitlines()
    def private_file(path):
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o600,
                "private state file required")
        return read_regular(path)
    for role in ROLES.values():
        image = bom["images"][role]
        actual, = json.loads(docker("image", "inspect", image["reference"]))
        require(actual["Id"] == image["engine_image_id"] and image["reference"] in actual["RepoDigests"],
                "missing or foreign image")
    state = root / ("business-" + project)
    conf = state / "compose.glpi.yml"
    secret = state / "glpi.env"
    binding = state / "binding.json"
    identity = {"project": project, "base_project": args.project, "daemon": daemon,
                "source_sha": NAMED_SOURCE, "bom_sha256": expected.bom_sha}
    before = set(resources("container", args.project))
    if args.operation == "enable":
        require(args.port is not None and 1024 <= args.port <= 65535 and args.port != 18080,
                "explicit private GLPI port required")
        require(base_status(root, args.project)["base_ready"], "healthy core required")
        require(not os.path.lexists(state) and not any(resources(k) for k in ("container", "volume", "network")),
                "existing GLPI state or resources")
        state.mkdir(mode=0o700)
        with conf.open("xb") as f:
            f.write(profile)
        with secret.open("x") as f:
            f.write("GLPI_LAB_DB_PASSWORD=" + secrets.token_hex(24) + "\n" +
                    "GLPI_LAB_ROOT_PASSWORD=" + secrets.token_hex(24) + "\n" +
                    "GLPI_LAB_PORT=" + str(args.port) + "\n")
        with binding.open("x") as f:
            json.dump({**identity, "port": args.port}, f, sort_keys=True)
        port = args.port
    else:
        require(args.port is None, "port cannot change on existing deployment")
        st = state.lstat()
        require(state.resolve() == state and stat.S_ISDIR(st.st_mode) and st.st_uid == uid
                and stat.S_IMODE(st.st_mode) == 0o700, "private GLPI state required")
        stored = json.loads(private_file(binding))
        port = stored.get("port")
        require(type(port) is int and 1024 <= port <= 65535 and port != 18080
                and stored == {**identity, "port": port}, "foreign binding")
        private_file(secret)
        require(private_file(conf) == profile, "local profile changed")
    compose = ("compose", "--project-name", project, "--project-directory", str(state),
               "--env-file", str(secret), "-f", str(conf))
    cfg = json.loads(docker(*compose, "config", "--format", "json"))
    require(set(cfg["services"]) == set(ROLES), "wrong GLPI service set")
    for service, role in ROLES.items():
        row = cfg["services"][service]
        require(row["image"] == bom["images"][role]["reference"] and
                row.get("platform") == "linux/amd64" and row.get("pull_policy") == "never"
                and not row.get("build") and not row.get("privileged") and not row.get("network_mode"),
                "unsafe GLPI profile")
        ports = row.get("ports", [])
        require((service == "db" and not ports) or
                (service == "glpi" and len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1"
                 and str(ports[0].get("published")) == str(port)
                 and str(ports[0].get("target")) == "80"), "unexpected GLPI exposure")
    def inspect():
        rows = {}
        for cid in resources("container"):
            row, = json.loads(docker("inspect", "--type", "container", cid))
            labels = row["Config"]["Labels"]
            service = labels.get("com.docker.compose.service")
            require(labels.get("com.docker.compose.project") == project and service in ROLES
                    and service not in rows, "foreign container")
            image = bom["images"][ROLES[service]]
            require(row["Image"] == image["engine_image_id"]
                    and row["Config"]["Image"] == image["reference"], "foreign image")
            rows[service] = {"id": row["Id"], "state": row["State"]["Status"],
                             "health": row["State"].get("Health", {}).get("Status", "UNKNOWN")}
        return rows
    prior = inspect()
    if args.operation == "enable":
        require(not prior, "existing GLPI containers")
    else:
        require(set(prior) == set(ROLES), "incomplete GLPI project; inspect manually")
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    if args.operation in ("enable", "start"):
        docker(*compose, "up", "-d", "--no-recreate", "--no-build", "--pull", "never",
               "--wait", "--wait-timeout", "300", timeout=600)
    elif args.operation == "stop":
        docker(*compose, "stop", timeout=180)
    after = inspect()
    require(set(after) == set(ROLES), "incomplete GLPI project")
    require(not prior or all(prior[n]["id"] == after[n]["id"] for n in ROLES), "container recreation")
    require(set(resources("container", args.project)) == before, "core container inventory changed")
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    print(json.dumps({"classification": "V3_GLPI_LAB_LIFECYCLE", "operation": args.operation,
        "project": project, "url": "http://127.0.0.1:" + str(port), "services": after,
        "http_verified": False, "ticket_verified": False, "persistence_qualified": False,
        "production_authorized": False}, sort_keys=True))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("enable", "start", "stop", "status"))
    parser.add_argument("receiver", type=Path)
    parser.add_argument("project")
    parser.add_argument("--port", type=int)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        operate(args)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit("V3_GLPI_LIFECYCLE_REJECTED: " + type(error).__name__
                         + "; inspect private LAB state; no automatic cleanup") from None

if __name__ == "__main__":
    main()
