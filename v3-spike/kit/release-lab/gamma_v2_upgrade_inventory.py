"""Read-only inventory of a local LAB project. Never emit container secrets."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess

def inventory(project):
    uid = os.getuid()
    if uid == 0 or not re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", project):
        raise ValueError("non-root LAB project required")
    socket = Path(f"/run/user/{uid}/docker.sock")
    info = socket.stat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != uid:
        raise ValueError("local rootless socket required")
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
           "XDG_RUNTIME_DIR": str(socket.parent)}
    def docker(*args):
        return subprocess.check_output(
            ["docker", "--host", "unix://" + str(socket), *args],
            env=env, stderr=subprocess.PIPE, text=True, timeout=60).strip()
    if "name=rootless" not in docker("info", "--format", "{{json .SecurityOptions}}"):
        raise ValueError("rootless daemon required")
    daemon = docker("info", "--format", "{{.ID}}")
    ids = docker("ps", "-aq", "--filter",
                 "label=com.docker.compose.project=" + project).splitlines()
    if not ids:
        raise ValueError("project not found")
    rows = json.loads(docker("inspect", "--type", "container", *ids))
    services = {}
    volumes = set()
    for row in rows:
        labels = row["Config"]["Labels"]
        name = labels.get("com.docker.compose.service")
        if not name or name in services or labels.get("com.docker.compose.project") != project:
            raise ValueError("unexpected project identity")
        mounts = []
        for mount in row["Mounts"]:
            if mount["Type"] == "volume":
                volumes.add(mount["Name"])
                mounts.append({"name": mount["Name"], "destination": mount["Destination"],
                               "rw": mount["RW"]})
        services[name] = {"id": row["Id"], "image_id": row["Image"],
                          "image_reference": row["Config"]["Image"],
                          "running": row["State"]["Running"],
                          "health": row["State"].get("Health", {}).get("Status"),
                          "volumes": mounts}
    if docker("info", "--format", "{{.ID}}") != daemon:
        raise ValueError("daemon changed")
    return {"classification": "READ_ONLY_PROJECT_INVENTORY",
            "project": project, "daemon": daemon, "services": services,
            "volumes": sorted(volumes), "migration_authorized": False,
            "production_authorized": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    args = parser.parse_args()
    print(json.dumps(inventory(args.project), sort_keys=True, indent=2))
