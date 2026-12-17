"""Render both signed profiles against the retained state without starting services."""
import copy
import hmac
import json
import os
import subprocess
from runtime_payload import read_regular, safe_path
from gamma_v2_upgrade_plan import CHANGED_ACTIVE

FLAG = "AIOPS_V3_GAMMA_ENTERPRISE_STATUS"

def verify_delta(before, after, old, new, roles):
    expected = copy.deepcopy(before)
    if set(expected["services"]) != set(roles):
        raise ValueError("unexpected Compose services")
    for service, role in roles.items():
        row = expected["services"][service]
        if row["image"] != old[role]["reference"]:
            raise ValueError("foreign Compose image: " + role)
        if role in CHANGED_ACTIVE:
            row["image"] = new[role]["reference"]
        if role == "gamma":
            if FLAG in row["environment"]:
                raise ValueError("GAMMA flag already present")
            row["environment"][FLAG] = "1"
    if expected != after:
        raise ValueError("unexpected Compose changes beyond images and GAMMA status")

def verify_environment(config, observed, role):
    values = {}
    for entry in observed:
        key, sep, value = entry.partition("=")
        if not sep or key in values:
            raise ValueError("ambiguous environment: " + role)
        values[key] = value
    for key, value in config.get("environment", {}).items():
        if value is None or key not in values or not hmac.compare_digest(
                values[key].encode(), str(value).encode()):
            raise ValueError("live environment differs: " + role)

def check_compose(current, target, live, old, new, *, active=0):
    project = live["project"]
    uid = os.getuid()
    runtime = f"/run/user/{uid}"
    env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": runtime}
    def docker(*args):
        return subprocess.check_output(
            ["docker", "--host", "unix://" + runtime + "/docker.sock", *args],
            text=True, env=env, stderr=subprocess.PIPE, timeout=90).strip()

    for business in (False, True):
        name = project + "-glpi" if business else project
        state = current / (("business-" if business else "base-") + name)
        directory = state if business else state / "bundle"
        profiles = ["compose.glpi.yml"] if business else [
            "compose.yml", "compose.consoles.yml", "compose.n8n.yml"]
        secrets = ["glpi.env"] if business else ["lab.env", "observability.env", "n8n.env"]
        roles = ({"db": "glpi-db", "glpi": "glpi"} if business else
                 {k: k for k in live["services"] if k not in ("glpi", "glpi-db")})
        args = ["compose", "--project-name", name, "--project-directory", str(directory)]
        for filename in secrets:
            args.extend(["--env-file", str(state / filename)])
        if not business:
            args.extend(["--profile", "n8n-lab"])
        configs = []
        for root in (current, target):
            flags = args.copy()
            for filename in profiles:
                path = safe_path(root / "receiver-inbox" / "bundle", filename)
                if root == current and read_regular(path) != read_regular(safe_path(directory, filename)):
                    raise ValueError("installed Compose file changed: " + filename)
                flags.extend(["-f", str(path)])
            configs.append(json.loads(docker(*flags, "config", "--format", "json")))
        verify_delta(*configs, old, new, roles)
        if not business:
            base_configs = configs
        for service, role in roles.items():
            row = live["services"][role]
            observed = json.loads(docker("inspect", "--type", "container", "--format",
                                         "{{json .Config.Env}}", row["id"]))
            verify_environment(configs[active]["services"][service], observed, role)
    if docker("info", "--format", "{{.ID}}") != live["daemon"]:
        raise ValueError("daemon changed during Compose validation")
    return base_configs
