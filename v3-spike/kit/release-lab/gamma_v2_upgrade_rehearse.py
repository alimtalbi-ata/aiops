"""Rehearse V1 -> V2 -> V1 using isolated, disposable LAB copies."""
import argparse
import copy
import json
from pathlib import Path
import secrets
import subprocess
import sys
from contextlib import ExitStack

from gamma_v2_upgrade_compose import check_compose, verify_environment
from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_plan import admitted, CHANGED_ACTIVE, PINS
from gamma_v2_upgrade_restore import archive_for, docker, OFFLINE, probe
from gamma_v2_upgrade_stage import check_image
from gamma_v2_upgrade_state import LAYOUT

PERSIST = ("postgres", "temporal-postgres", "gamma", "n8n")
ROLES = CHANGED_ACTIVE | {"postgres", "temporal-postgres", "temporal", "n8n"}

def isolate(config, volumes):
    services = {role: copy.deepcopy(config["services"][role]) for role in sorted(ROLES)}
    networks = {}
    for role, row in services.items():
        for key in ("ports", "profiles", "volumes", "restart", "container_name"):
            row.pop(key, None)
        if any(row.get(k) for k in ("privileged", "build", "network_mode", "volumes_from",
                                    "secrets", "configs", "devices", "pid", "ipc", "external_links")):
            raise ValueError("unexpected service option: " + role)
        row["pull_policy"] = "never"
        if role in volumes:
            row["volumes"] = [dict(type="volume", source="copy-"+role, target=LAYOUT[role][1],
                                   volume={"nocopy": True})]
        if not row.get("networks"):
            raise ValueError("missing network: " + role)
        for network in row["networks"]:
            networks[network] = {"internal": True}
    return dict(services=services, networks=networks,
                volumes={"copy-"+k: dict(external=True, name=v) for k,v in volumes.items()})

def verify_copy(project, model, images, volumes):
    ids = docker("ps", "-aq", "--filter", "label=com.docker.compose.project="+project).splitlines()
    if len(ids) != len(ROLES):
        raise ValueError("incomplete rehearsal")
    seen = {}
    for row in json.loads(docker("inspect", *ids)):
        role = row["Config"]["Labels"]["com.docker.compose.service"]
        state = row["State"]
        if (role not in ROLES or role in seen or not state["Running"]
                or row["Image"] != images[role]["engine_image_id"]
                or row["Config"]["Image"] != images[role]["reference"]
                or row["HostConfig"]["PortBindings"]):
            raise ValueError("unexpected rehearsal container: " + role)
        if role not in ("n8n", "n8n-intake") and state.get("Health", {}).get("Status") != "healthy":
            raise ValueError("unhealthy copy: " + role)
        expected = [(volumes[role], LAYOUT[role][1], True)] if role in volumes else []
        if [(m.get("Name"), m["Destination"], m["RW"]) for m in row["Mounts"]] != expected:
            raise ValueError("unexpected copy mount: " + role)
        env = row["Config"]["Env"]
        verify_environment(model["services"][role], env, role)
        if role in PERSIST[:2]:
            probe(role, row["Id"], dict(v.split("=", 1) for v in env if "=" in v))
        seen[role] = row["Id"]
    return seen

def transition(previous, current):
    if {s for s in ROLES if previous[s] != current[s]} != CHANGED_ACTIVE:
        raise ValueError("unexpected recreation set")

def rehearse(args, live, configs, old, new):
    project = "v3-drill-" + secrets.token_hex(10)
    print("Temporary project", project, flush=True)
    archives = {k: archive_for(args.backup, live["services"][k]["volumes"][0]["name"],
                               False if k in PERSIST[:2] else None) for k in PERSIST}
    with ExitStack() as cleanup:
        volumes = {}
        for role, path in archives.items():
            name = docker("volume", "create", "--label", "aiops.drill="+project)
            if not name or name in live["volumes"] or name in volumes.values():
                raise ValueError("copy volume collision")
            cleanup.callback(docker, "volume", "rm", name)
            volumes[role] = name
            with path.open("rb") as stream:
                docker("run", "--rm", "-i", *OFFLINE, "--user=0:0", "--entrypoint=tar",
                       "--mount", "type=volume,volume-nocopy,src="+name+",dst=/restore",
                       old["postgres"]["reference"], "-xzpf", "-", "-C", "/restore", stdin=stream)
        compose = ("compose", "--project-name", project, "--env-file",
                   str(args.current / ("base-" + args.project) / "lab.env"), "-f", "-")
        previous = None
        for phase, config, images in (("baseline", configs[0], old), ("V2", configs[1], new),
                                      ("rollback", configs[0], old)):
            model = isolate(config, volumes)
            payload = json.dumps(model).encode()
            if previous is None:
                cleanup.callback(docker, *compose, "down", "--timeout", "20", input=payload)
            print("Starting", phase, flush=True)
            docker(*compose, "up", "-d", "--no-build", "--pull", "never",
                   "--wait", "--wait-timeout", "145", input=payload)
            current = verify_copy(project, model, images, volumes)
            if previous:
                transition(previous, current)
            previous = current
            print("PASS", phase, flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("project")
    parser.add_argument("target", type=Path)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    tool = Path(__file__).with_name("gamma_v2_upgrade_preflight.py")
    report = json.loads(subprocess.check_output(
        [sys.executable, str(tool), str(args.current), str(args.target), args.project]))
    live = report["snapshot"]
    _, old = admitted(args.current)
    _, new = admitted(args.target, PINS / "gamma-status-v2-8fd050c6.json")
    for role in CHANGED_ACTIVE:
        check_image(new[role])
    configs = check_compose(args.current.absolute(), args.target.absolute(), live, old, new)
    rehearse(args, live, configs, old, new)
    if enterprise(args.project) != live:
        raise ValueError("live inventory changed")
    print(json.dumps(dict(rollback_rehearsed=True, isolated_services=len(ROLES),
                          live_inventory_unchanged=True, migration_authorized=False,
                          production_authorized=False)))

if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as exc:
        sys.exit("Docker operation failed: " + str(exc.cmd[3:5]) + " (private output withheld)")
