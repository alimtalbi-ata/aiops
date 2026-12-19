"""Persistent nine-service synthetic LAB only; no named E17 owner or grants."""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
from full_enterprise_producer_pins import (
    read_json, require,
)
from assemble import SERVICES
from named_e17_signed_render import project_base
from runtime_payload import read_regular, sha, safe_path
from oci_size_report import GROUPS
from product_topology_compose import validate

HERE = Path(__file__).resolve().parent
VOLUMES = {"postgres-data", "temporal-data", "gamma-audit"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("install", "start", "stop", "enable-observability", "enable-n8n"))
    parser.add_argument("receiver", type=Path)
    parser.add_argument("project")
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    parser.add_argument("--qualified-gamma", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        operate(args, qualified_gamma=args.qualified_gamma)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit("V3_BASE_LIFECYCLE_REJECTED; inspect private LAB state; no automatic cleanup") from None

def operate(args, *, v2_pins=None, v2_observability=False, v2_n8n=False, qualified_gamma=False):
    require(not qualified_gamma or (v2_pins is None and not v2_observability and not v2_n8n), "exclusive base profile")
    require(not qualified_gamma or args.operation in ("install", "start", "stop", "enable-observability", "enable-n8n"), "qualified GAMMA module scope")
    require(not v2_observability or v2_pins is not None, "explicit V2 pins required")
    require(not v2_n8n or (v2_observability and v2_pins is not None), "explicit V2 n8n scope required")
    uid = os.getuid()
    require(uid != 0 and re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", args.project),
            "explicit non-root LAB project required")
    root = args.receiver.absolute()
    info = root.stat()
    require(root.resolve() == root and stat.S_ISDIR(info.st_mode)
            and info.st_uid == uid and stat.S_IMODE(info.st_mode) == 0o700,
            "private receiver required")
    # Explicit local rootless socket; do not inherit remote Docker or Compose selection.
    socket = Path(f"/run/user/{uid}/docker.sock")
    require(stat.S_ISSOCK(socket.stat().st_mode) and socket.stat().st_uid == uid,
            "local rootless socket required")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
           "XDG_RUNTIME_DIR": str(socket.parent)}
    def docker(*cmd, timeout=60):
        return subprocess.check_output(
            ["docker", "--host", "unix://" + str(socket), *cmd],
            env=env, stderr=subprocess.PIPE, timeout=timeout, text=True).strip()
    require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "rootless engine required")
    daemon = docker("info", "--format", "{{.ID}}")
    from gamma_v2_base_identity import base_identity
    source_sha,expected=base_identity(HERE.parents[2] / ".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=v2_pins, qualified_gamma=qualified_gamma)
    require(daemon != expected.producer_daemon,"producer daemon refused")
    if v2_pins is not None:
        allowed = ("install", "start", "stop")
        if v2_observability:
            allowed += ("enable-observability",)
        if v2_n8n:
            allowed += ("enable-n8n",)
        require(args.operation in allowed, "V2 operation outside explicit module scope")
        state_dir = root / ("base-" + args.project) / "bundle"
        blocked = () if v2_n8n else (("compose.n8n.yml",) if v2_observability else
                                     ("compose.consoles.yml", "compose.n8n.yml"))
        require(not any(os.path.lexists(state_dir / x) for x in blocked),
                "V2 optional module outside explicit scope")
    inbox = root / "receiver-inbox"
    require(inbox.is_dir() and not inbox.is_symlink(), "private inbox required")
    signed, _, bom, _ = import_module("full-enterprise-cold-oci").admit(
        root, expected, source=source_sha, named_e17=True)
    support = read_regular(inbox / "bundle/console-distribution-manifest.json")
    require(sha(support) == signed["statement"]["support_manifest_sha256"], "support changed")
    files = json.loads(support)["files"]
    state = root / ("base-" + args.project)
    bundle = state / "bundle"
    secret = state / "lab.env"
    binding = state / "binding.json"
    identity = {"project": args.project, "daemon": daemon, "source_sha": source_sha,
                "bom_sha256": expected.bom_sha}
    def resources(kind):
        flag = "-aq" if kind == "container" else "-q"
        return docker(kind, "ls", flag, "--filter",
                      "label=com.docker.compose.project=" + args.project).splitlines()
    def private_file(path):
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == uid
                and stat.S_IMODE(st.st_mode) == 0o600, "private state file required")
    overlay = bundle / "compose.consoles.yml"
    obs_secret = state / "observability.env"
    obs_roles = GROUPS["observability"]
    if args.operation == "install":
        require(not os.path.lexists(state), "existing state")
        require(not any(resources(k) for k in ("container", "volume", "network")),
                "existing project resources")
        for volume in VOLUMES:
            require(args.project + "_" + volume not in docker("volume", "ls", "-q").splitlines(),
                    "existing volume")
        # No pull/build: the signed images must already be present on this daemon.
        for name in SERVICES:
            image = bom["images"][name]
            actual, = json.loads(docker("image", "inspect", image["reference"]))
            require(actual["Id"] == image["engine_image_id"]
                    and image["reference"] in actual["RepoDigests"], "missing or foreign image")
        state.mkdir(mode=0o700)
        project_base(inbox / "bundle", bundle, source_sha, bom, files)
        with secret.open("x") as f:
            f.write("V3_DB_PASSWORD=" + secrets.token_hex(24) +
                    "\nV3_LAB_TOKEN=" + secrets.token_hex(32) + "\n")
        with binding.open("x") as f:
            json.dump(identity, f, sort_keys=True)
    else:
        require(state.resolve() == state and state.is_dir()
                and state.stat().st_uid == uid and stat.S_IMODE(state.stat().st_mode) == 0o700,
                "private existing state required")
        private_file(binding)
        private_file(secret)
        require(read_json(binding) == identity, "foreign project binding")
    manifest = read_regular(bundle / "manifest.json")
    require(sha(manifest)[7:] == files["manifest.json"], "base manifest changed")
    for name, digest in json.loads(manifest)["files"].items():
        require(sha(read_regular(bundle / name))[7:] == digest == files[name],
                "base file changed")
    images = {name: bom["images"][name] for name in SERVICES}
    validate(read_regular(bundle / "compose.yml").decode(), images, named_e17_schema=True)
    enabling = args.operation == "enable-observability"
    active = os.path.lexists(overlay)
    require(not enabling or not active, "observability already staged; inspect state")
    compose = ("compose", "--project-name", args.project, "--project-directory", str(bundle),
               "--env-file", str(secret), "-f", str(bundle / "compose.yml"))
    if qualified_gamma:
        # Local deployment override only; signed bundle remains byte-identical.
        override = state / "qualified-gamma-port.yml"
        payload_port = b'services:\n  gamma:\n    ports: !override\n      - "127.0.0.1:28080:18080"\n'
        if args.operation == "install":
            with override.open("xb") as f:
                f.write(payload_port)
        private_file(override)
        require(read_regular(override) == payload_port, "foreign GAMMA port override")
        compose += ("-f", str(override))
    if enabling or active:
        from observability_preflight import inspect as inspect_overlay
        proof = inspect_overlay(root, v2_pins=v2_pins, qualified_gamma=qualified_gamma)
        source = inbox / "bundle"
        names = {"compose.consoles.yml": proof["profile_sha256"], **proof["assets"]}
        payload = {}
        for name, digest in names.items():
            raw = read_regular(safe_path(source, name))
            require(sha(raw) == digest and sha(raw)[7:] == files[name], "overlay changed")
            payload[name] = raw
        for name in obs_roles:
            item = bom["images"][name]
            actual, = json.loads(docker("image", "inspect", item["reference"]))
            require(actual["Id"] == item["engine_image_id"] and
                    item["reference"] in actual["RepoDigests"], "missing observability image")
        if enabling:
            require(not os.path.lexists(obs_secret), "existing observability secret")
            for name in names:
                require(not os.path.lexists(bundle / name), "existing overlay asset")
        else:
            private_file(obs_secret)
            for name, raw in payload.items():
                require(read_regular(safe_path(bundle, name)) == raw, "local overlay changed")
            compose += ("--env-file", str(obs_secret), "-f", str(overlay))
            images.update({name: bom["images"][name] for name in obs_roles})
    n8n_overlay = bundle / "compose.n8n.yml"
    n8n_secret = state / "n8n.env"
    n8n_roles = {"n8n", "n8n-intake"}
    n8n_active = os.path.lexists(n8n_overlay)
    n8n_enabling = args.operation == "enable-n8n"
    require(not n8n_enabling or (active and not n8n_active), "enable observability first; n8n must be fresh")
    if n8n_active or n8n_enabling:
        require(n8n_roles <= GROUPS["business"], "foreign n8n roles")
        n8n_payload = {}
        for name in ("compose.n8n.yml", "n8n-incident-to-run.json"):
            raw = read_regular(safe_path(inbox / "bundle", name))
            require(sha(raw)[7:] == files[name], "unsealed n8n asset")
            n8n_payload[name] = raw
        for name in n8n_roles:
            item = bom["images"][name]
            actual, = json.loads(docker("image", "inspect", item["reference"]))
            require(actual["Id"] == item["engine_image_id"] and
                    item["reference"] in actual["RepoDigests"], "missing n8n image")
        if n8n_active:
            private_file(n8n_secret)
            for name, raw in n8n_payload.items():
                require(read_regular(safe_path(bundle, name)) == raw, "local n8n asset changed")
            compose += ("--env-file", str(n8n_secret), "-f", str(n8n_overlay), "--profile", "n8n-lab")
            images.update({name: bom["images"][name] for name in n8n_roles})
        else:
            require(not os.path.lexists(n8n_secret) and
                    all(not os.path.lexists(bundle / name) for name in n8n_payload),
                    "existing n8n staging")
    cfg = json.loads(docker(*compose, "config", "--format", "json"))
    require(set(cfg["services"]) == set(images), "unexpected services")
    for name, row in cfg["services"].items():
        require(row["image"] == images[name]["reference"] and not row.get("build")
                and not row.get("privileged") and not row.get("network_mode"), "unsafe topology")
        ports = row.get("ports", [])
        require((name == "gamma" and len(ports) == 1
                 and ports[0]["host_ip"] == "127.0.0.1"
                 and str(ports[0]["published"]) == ("28080" if qualified_gamma else "18080")
                 and int(ports[0]["target"]) == 18080)
                or (name in obs_roles and len(ports) == 1
                    and ports[0].get("host_ip") == "127.0.0.1")
                or (name != "gamma" and name not in obs_roles and not ports), "unexpected exposure")
    seen = set()
    for cid in resources("container"):
        row, = json.loads(docker("inspect", "--type", "container", cid))
        labels = row["Config"]["Labels"]
        name = labels.get("com.docker.compose.service")
        require(name in images and name not in seen
                and labels.get("com.docker.compose.project") == args.project
                and row["Image"] == images[name]["engine_image_id"]
                and row["Config"]["Image"] == images[name]["reference"], "foreign container")
        seen.add(name)
    if args.operation != "install":
        require(seen == set(images), "incomplete existing project; inspect manually")
    require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
    if n8n_enabling:
        for name, raw in n8n_payload.items():
            with safe_path(bundle, name).open("xb") as f:
                f.write(raw)
        with n8n_secret.open("x") as f:
            f.write("V3_N8N_ENCRYPTION_KEY=" + secrets.token_hex(32) + "\n" +
                    "V3_N8N_INTAKE_TOKEN=" + secrets.token_hex(32) + "\n")
        compose += ("--env-file", str(n8n_secret), "-f", str(n8n_overlay), "--profile", "n8n-lab")
        merged = json.loads(docker(*compose, "config", "--format", "json"))
        require(set(merged["services"]) == set(images) | n8n_roles, "unexpected n8n topology")
        require(all(merged["services"][n] == cfg["services"][n] for n in images),
                "n8n changes existing service configuration")
        for name in n8n_roles:
            row = merged["services"][name]
            require(row["image"] == bom["images"][name]["reference"] and
                    not row.get("build") and not row.get("privileged") and
                    not row.get("network_mode") and not row.get("ports"), "unsafe n8n topology")
        require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
        docker(*compose, "up", "-d", "--no-recreate", "--no-build",
               "--pull", "never", "--wait", "--wait-timeout", "300", timeout=600)
    elif enabling:
        # Stage only after the existing project passes its original validation.
        for name, raw in payload.items():
            destination = safe_path(bundle, name)
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with destination.open("xb") as f:
                f.write(raw)
            if name != "compose.consoles.yml":
                destination.chmod(0o644)
        with obs_secret.open("x") as f:
            f.write("V3_GRAFANA_PASSWORD=" + secrets.token_hex(32) + "\n")
        compose += ("--env-file", str(obs_secret), "-f", str(overlay))
        merged = json.loads(docker(*compose, "config", "--format", "json"))
        require(set(merged["services"]) == set(SERVICES) | obs_roles, "unexpected merged services")
        require(all(merged["services"][n] == cfg["services"][n] for n in SERVICES),
                "extension changes core service configuration")
        for name in obs_roles:
            row = merged["services"][name]
            require(row["image"] == bom["images"][name]["reference"] and
                    not row.get("build") and not row.get("privileged") and
                    not row.get("network_mode") and len(row.get("ports", [])) == 1 and
                    row["ports"][0].get("host_ip") == "127.0.0.1", "unsafe console topology")
        require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
        docker(*compose, "up", "-d", "--no-recreate", "--no-build",
               "--pull", "never", "--wait", "--wait-timeout", "300", timeout=600)
    elif args.operation == "install":
        docker(*compose, "up", "-d", "--no-build", "--pull", "never",
               "--wait", "--wait-timeout", "300", timeout=600)
    elif args.operation == "start":
        # Reuse the already validated Compose up/wait path, but never recreate
        # a container or pull/build an image during a persistent restart.
        docker(*compose, "up", "-d", "--no-recreate", "--no-build",
               "--pull", "never", "--wait", "--wait-timeout", "300", timeout=600)
    else:
        docker(*compose, "stop", timeout=180)
    seeded = False
    if qualified_gamma and args.operation == "install":
        # Fresh project only. Reuse sealed SQL; never mutate the signed bundle.
        for name in ("poc-seed.sql", "poc-seed-datacenter.sql", "poc-seed-expanded.sql"):
            relative = "sql/" + name
            raw = read_regular(safe_path(bundle, relative))
            require(sha(raw)[7:] == files[relative], "unsealed LAB seed")
            require(docker("info", "--format", "{{.ID}}") == daemon, "daemon changed")
            subprocess.run(
                ["docker", "--host", "unix://" + str(socket), *compose,
                 "exec", "-T", "postgres", "sh", "-c",
                 'psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'],
                input=raw, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=True, timeout=120)
        docker(*compose, "exec", "-T", "gamma", "python", "-c",
               'import json,urllib.request; b="http://twin:811/api/twin/"; '
               'g=json.load(urllib.request.urlopen(b+"graph",timeout=10)); '
               'assert g["edges"] and any(n["node_id"]=="NODE-CI-ROOT" for n in g["nodes"]); '
               'i=json.load(urllib.request.urlopen(b+"impact/NODE-CI-ROOT",timeout=10)); '
               'assert i["root"]=="NODE-CI-ROOT" and i["affected"]')
        seeded = True
    print(json.dumps({"classification": "V3_SYNTHETIC_BASE_LIFECYCLE",
                      "operation": args.operation, "project": args.project,
                      "lab_seed_verified": seeded,
                      "observability_staged": enabling or active,
                      "n8n_staged": n8n_enabling or n8n_active,
                      "n8n_workflow_registered": False,
                      "source_sha": source_sha, "volumes_removed": False,
                      "named_owner_started": False, "runtime_qualified": False,
                      "production_authorized": False}, sort_keys=True))

if __name__ == "__main__":
    main()
