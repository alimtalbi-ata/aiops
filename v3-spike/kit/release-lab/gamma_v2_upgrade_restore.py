"""Start restored LAB databases in disposable offline containers, one at a time."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import time

from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_continuity import mount_identity
from gamma_v2_upgrade_plan import admitted

ROLES = ("postgres", "temporal-postgres", "glpi-db")
OFFLINE = ("--pull=never", "--network=none", "--memory=1g", "--cpus=1")

def archive_for(folder, name, mysql):
    matches = list(folder.rglob(name + ".tar.gz"))
    if len(matches) != 1 or matches[0].resolve() != matches[0].absolute():
        raise ValueError("missing, linked or ambiguous backup: " + name)
    path, = matches
    files = set()
    total = 0
    with tarfile.open(path, "r:gz") as archive:
        for item in archive:
            part = PurePosixPath(item.name)
            total += item.size
            if (part.is_absolute() or ".." in part.parts or total > 2**31
                    or not (item.isdir() or item.isfile()) or str(part) in files):
                raise ValueError("unsafe or oversized database archive")
            if item.isfile() and item.size:
                files.add(str(part))
    if mysql is None:
        return path
    if mysql:
        valid = all(any(f.startswith(prefix) for f in files) for prefix in ("mysql/", "glpi/"))
    else:
        valid = {"PG_VERSION", "global/pg_control"} <= files
    if not valid:
        raise ValueError("missing database files: " + name)
    return path

def docker(*args, **kwargs):
    runtime = "/run/user/" + str(os.getuid())
    return subprocess.check_output(
        ["docker", "--host", "unix://" + runtime + "/docker.sock", *args],
        env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "XDG_RUNTIME_DIR": runtime},
        stderr=subprocess.PIPE, timeout=180, **kwargs).decode().strip()

def check_mount(info, dest, existing):
    mount, = info["Mounts"]
    if (mount["Type"] != "volume" or mount["Destination"] != dest
            or not re.fullmatch("[a-f0-9]{64}", mount["Name"]) or mount["Name"] in existing
            or info["HostConfig"]["NetworkMode"] != "none" or info["HostConfig"]["PortBindings"]):
        raise ValueError("restore isolation failed")
    return mount["Name"]

MYSQL = """read -r MYSQL_PWD || exit 1
export MYSQL_PWD
client=$(command -v mariadb || command -v mysql) || exit 1
exec "$client" --protocol=socket -uroot -N -B glpi -e 'SELECT COUNT(*) FROM glpi_users'"""
PG = """read -r PGUSER && read -r PGPASSWORD || exit 1
export PGUSER PGPASSWORD
exec psql -X -At -v ON_ERROR_STOP=1 -d "$1" -c "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')" """

def probe(role, cid, env):
    if role == "glpi-db":
        password = env.get("MARIADB_ROOT_PASSWORD") or env.get("MYSQL_ROOT_PASSWORD")
        if not password:
            raise ValueError("GLPI database password unavailable")
        payload, script, db = password, MYSQL, "glpi"
    else:
        payload = env.get("POSTGRES_USER", "postgres") + "\n" + env.get("POSTGRES_PASSWORD", "")
        script, db = PG, "aiops" if role == "postgres" else "temporal"
    for _ in range(60):
        if docker("inspect", "-f", "{{.State.Running}}", cid) != "true":
            raise ValueError(role + " copy exited during startup")
        try:
            result = docker("exec", "-i", cid, "sh", "-c", script, "probe", db,
                            input=(payload + "\n").encode())
            if result.isdigit() and int(result) > 0:
                return
        except subprocess.CalledProcessError:
            pass
        time.sleep(2)
    raise ValueError(role + " restored SQL check failed")

def rehearse(role, live, archive):
    row = live["services"][role]
    dest = row["volumes"][0]["destination"]
    env = dict(item.split("=", 1) for item in json.loads(
        docker("inspect", "-f", "{{json .Config.Env}}", row["id"])) if "=" in item)
    cid = docker("create", *OFFLINE, "--label", "aiops.restore-test=true",
                 "--mount", "type=volume,volume-nocopy,dst=" + dest, row["image_reference"])
    if not re.fullmatch("[a-f0-9]{64}", cid):
        raise ValueError("invalid test container ID")
    print("Test", role, cid[:12], flush=True)
    try:
        info, = json.loads(docker("inspect", cid))
        name = check_mount(info, dest, live["volumes"])
        helper = live["services"]["postgres"]["image_reference"]
        with archive.open("rb") as stream:
            docker("run", "--rm", "-i", *OFFLINE, "--user=0:0", "--entrypoint=tar",
                   "--mount", "type=volume,volume-nocopy,src=" + name + ",dst=/restore",
                   helper, "-xzpf", "-", "-C", "/restore", stdin=stream)
        docker("start", cid)
        probe(role, cid, env)
        docker("stop", "-t", "30", cid)
    finally:
        docker("rm", "-fv", cid)
    print("PASS", role, "SQL", flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("project")
    parser.add_argument("backup", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    _, images = admitted(args.current)
    live = enterprise(args.project)
    mount_identity(live)
    archives = {}
    for role in ROLES:
        row = live["services"][role]
        if (row["image_reference"] != images[role]["reference"]
                or row["image_id"] != images[role]["engine_image_id"] or row["health"] != "healthy"):
            raise ValueError("unexpected live database: " + role)
        archives[role] = archive_for(args.backup, row["volumes"][0]["name"], role == "glpi-db")
    for role in ROLES:
        rehearse(role, live, archives[role])
    if live != enterprise(args.project):
        raise ValueError("live inventory changed during rehearsal")
    print(json.dumps(dict(database_restore_startup=True, live_inventory_unchanged=True,
                          migration_authorized=False, production_authorized=False)))

if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as exc:
        sys.exit("Docker restore test failed: " + type(exc).__name__)
