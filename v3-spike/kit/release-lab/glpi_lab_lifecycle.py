"""Operate signed GLPI or Mattermost LAB profiles in separate projects."""
import argparse
import hashlib
from http.client import HTTPConnection, HTTPException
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
from runtime_payload import json_unique, read_regular, safe_path, sha
from e17_lab_status import status as base_status
from mattermost_binding_preflight import inspect as inspect_binding

HERE = Path(__file__).resolve().parent
PROFILES = {"glpi": {"db": "glpi-db", "glpi": "glpi"},
            "mattermost": {"db": "mattermost-db", "mattermost": "mattermost",
                           "callback": "mattermost-callback"}}

def mattermost_http_probe(docker, row, port):
    cid = row["id"]
    require(re.fullmatch(r"[a-f0-9]{64}", cid) and row["state"] == "running",
            "Mattermost container not running")
    binding = "127.0.0.1:" + str(port)
    require(docker("port", cid, "8065/tcp") == binding, "Mattermost loopback binding differs")
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        # Basic native ping only: no credentials, callback or enhanced checks.
        connection.request("GET", "/api/v4/system/ping", headers={"Accept":"application/json"})
        response = connection.getresponse()
        payload = response.read(2049)
        require(response.status == 200 and len(payload) <= 2048
                and response.getheader("Content-Type","").split(";",1)[0].strip().lower() == "application/json"
                and json_unique(payload).get("status") == "OK", "Mattermost native ping failed")
    finally:
        connection.close()
    require(docker("port", cid, "8065/tcp") == binding, "Mattermost loopback binding changed")
    return 200


def operate(args):
    verify_http = getattr(args,"verify_http",False)
    require(not verify_http or (args.module == "mattermost" and args.operation == "status"),
            "Mattermost HTTP probe is status-only")
    uid = os.getuid()
    root = args.receiver.absolute()
    st = root.lstat()
    require(uid != 0 and root.resolve() == root and stat.S_ISDIR(st.st_mode)
            and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o700
            and re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", args.project),
            "private LAB receiver required")
    module = args.module
    roles = PROFILES[module]
    profile_name = "compose." + module + ".yml"
    project = args.project + "-" + module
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
    profile = read_regular(safe_path(source, profile_name))
    require(sha(profile)[7:] == json.loads(raw)["files"][profile_name], "unsealed business profile")
    def resources(kind, name=project):
        flag = "-aq" if kind == "container" else "-q"
        return docker(kind, "ls", flag, "--filter", "label=com.docker.compose.project=" + name).splitlines()
    def private_file(path):
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o600,
                "private state file required")
        return read_regular(path)
    for role in roles.values():
        image = bom["images"][role]
        actual, = json.loads(docker("image", "inspect", image["reference"]))
        require(actual["Id"] == image["engine_image_id"] and image["reference"] in actual["RepoDigests"],
                "missing or foreign image")
    state = root / ("business-" + project)
    conf = state / profile_name
    secret = state / (module + ".env")
    binding = state / "binding.json"
    identity = {"project": project, "base_project": args.project, "daemon": daemon,
                "source_sha": NAMED_SOURCE, "bom_sha256": expected.bom_sha}
    before = set(resources("container", args.project))
    relay = None
    if args.operation == "enable":
        if module == "mattermost":
            require(args.binding_dir is not None, "real GAMMA binding required")
            relay = args.binding_dir.absolute()
            inspect_binding(relay)
            require(re.fullmatch(r"/[A-Za-z0-9_./-]+", str(relay)) is not None,
                    "unsafe dotenv binding path")
        else:
            require(args.binding_dir is None, "unexpected binding")
        require(args.port is not None and 1024 <= args.port <= 65535 and args.port != 18080,
                "explicit private GLPI port required")
        require(base_status(root, args.project)["base_ready"], "healthy core required")
        require(not os.path.lexists(state) and not any(resources(k) for k in ("container", "volume", "network")),
                "existing GLPI state or resources")
        state.mkdir(mode=0o700)
        with conf.open("xb") as f:
            f.write(profile)
        with secret.open("x") as f:
            if module == "glpi":
                f.write("GLPI_LAB_DB_PASSWORD=" + secrets.token_hex(24) + "\n" +
                        "GLPI_LAB_ROOT_PASSWORD=" + secrets.token_hex(24) + "\n" +
                        "GLPI_LAB_PORT=" + str(args.port) + "\n")
            else:
                f.write("MM_DB_PASSWORD=" + secrets.token_hex(24) +
                        "\nMM_LAB_PORT=" + str(args.port) +
                        "\nMM_LAB_BINDING_DIR=" + str(relay) + "\n")
        with binding.open("x") as f:
            json.dump({**identity, "port": args.port,
                       **({"relay": str(relay)} if relay else {})}, f, sort_keys=True)
        port = args.port
    else:
        require(args.port is None and args.binding_dir is None, "existing binding cannot change")
        st = state.lstat()
        require(state.resolve() == state and stat.S_ISDIR(st.st_mode) and st.st_uid == uid
                and stat.S_IMODE(st.st_mode) == 0o700, "private GLPI state required")
        stored = json.loads(private_file(binding))
        port = stored.get("port")
        if module == "mattermost":
            relay = Path(stored["relay"])
            if args.operation == "start":
                inspect_binding(relay)
        require(type(port) is int and 1024 <= port <= 65535 and port != 18080
                and stored == {**identity, "port": port,
                               **({"relay": str(relay)} if relay else {})}, "foreign binding")
        private_file(secret)
        require(private_file(conf) == profile, "local profile changed")
    compose = ("compose", "--project-name", project, "--project-directory", str(state),
               "--env-file", str(secret), "-f", str(conf))
    cfg = json.loads(docker(*compose, "config", "--format", "json"))
    require(set(cfg["services"]) == set(roles), "wrong GLPI service set")
    for service, role in roles.items():
        row = cfg["services"][service]
        require(row["image"] == bom["images"][role]["reference"] and
                row.get("platform") == "linux/amd64" and row.get("pull_policy") == "never"
                and not row.get("build") and not row.get("privileged") and not row.get("network_mode"),
                "unsafe GLPI profile")
        ports = row.get("ports", [])
        require((service != module and not ports) or
                (service == module and len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1"
                 and str(ports[0].get("published")) == str(port)
                 and str(ports[0].get("target")) == ("80" if module == "glpi" else "8065")),
                "unexpected business exposure")
        if service == "callback":
            require(row["environment"]["MM_LAB_BACKEND_MODE"] == "real", "mock backend refused")
            mounts = row.get("volumes", [])
            require(len(mounts) == 1 and mounts[0]["type"] == "bind"
                    and mounts[0]["source"] == str(relay) and mounts[0]["target"] == "/binding"
                    and mounts[0]["read_only"] is True, "unexpected relay mount")
    def inspect():
        rows = {}
        for cid in resources("container"):
            row, = json.loads(docker("inspect", "--type", "container", cid))
            labels = row["Config"]["Labels"]
            service = labels.get("com.docker.compose.service")
            require(labels.get("com.docker.compose.project") == project and service in roles
                    and service not in rows, "foreign container")
            image = bom["images"][roles[service]]
            require(row["Image"] == image["engine_image_id"]
                    and row["Config"]["Image"] == image["reference"], "foreign image")
            rows[service] = {"id": row["Id"], "state": row["State"]["Status"],
                             "health": row["State"].get("Health", {}).get("Status", "UNKNOWN")}
        return rows
    prior = inspect()
    if args.operation == "enable":
        require(not prior, "existing GLPI containers")
    else:
        require(set(prior) == set(roles), "incomplete GLPI project; inspect manually")
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    if args.operation in ("enable", "start"):
        docker(*compose, "up", "-d", "--no-recreate", "--no-build", "--pull", "never",
               "--wait", "--wait-timeout", "300", timeout=600)
    elif args.operation == "stop":
        docker(*compose, "stop", timeout=180)
    after = inspect()
    require(set(after) == set(roles), "incomplete GLPI project")
    require(not prior or all(prior[n]["id"] == after[n]["id"] for n in roles), "container recreation")
    require(set(resources("container", args.project)) == before, "core container inventory changed")
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    http_status = None
    if verify_http:
        http_status = mattermost_http_probe(docker, after["mattermost"], port)
        require(inspect() == after and set(resources("container",args.project)) == before
                and docker("info","--format","{{.ID}}") == daemon,
                "business or base project changed during ping")
    print(json.dumps({**({"http_status":http_status} if verify_http else {}),
        "classification": "V3_GLPI_LAB_LIFECYCLE" if module == "glpi" else "V3_MATTERMOST_LAB_LIFECYCLE", "operation": args.operation,
        "project": project, "url": "http://127.0.0.1:" + str(port), "services": after,
        "http_verified": http_status == 200, "ticket_verified": False, "persistence_qualified": False,
        "relay_authenticated": False,
        "production_authorized": False}, sort_keys=True))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("enable", "start", "stop", "status"))
    parser.add_argument("receiver", type=Path)
    parser.add_argument("project")
    parser.add_argument("--module", choices=tuple(PROFILES), default="glpi")
    parser.add_argument("--binding-dir", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--verify-http",action="store_true")
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        operate(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, HTTPException, subprocess.SubprocessError) as error:
        raise SystemExit("V3_GLPI_LIFECYCLE_REJECTED: " + type(error).__name__
                         + "; inspect private LAB state; no automatic cleanup") from None

if __name__ == "__main__":
    main()
