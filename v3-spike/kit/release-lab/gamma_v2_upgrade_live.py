"""Switch only the seven signed LAB images. Keep V1 private state for rollback."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from gamma_v2_upgrade_compose import check_compose
from gamma_v2_upgrade_continuity import compare, mount_identity
from gamma_v2_upgrade_inventory import enterprise
from gamma_v2_upgrade_plan import admitted, base_identity, CHANGED_ACTIVE, PINS, plan
from gamma_v2_upgrade_preflight import SERVICES, reconcile
from gamma_v2_upgrade_restore import docker
from gamma_v2_upgrade_stage import check_image
from gamma_v2_upgrade_state import private, validate_state

PROJECT = "v3-lab-enterprise"

def switch(current, release):
    state = current / ("base-" + PROJECT)
    flags = ["compose", "--project-name", PROJECT, "--project-directory", str(state / "bundle")]
    for name in ("lab.env", "observability.env", "n8n.env"):
        flags.extend(["--env-file", str(state / name)])
    flags.extend(["--profile", "n8n-lab"])
    for name in ("compose.yml", "compose.consoles.yml", "compose.n8n.yml"):
        flags.extend(["-f", str(release / "receiver-inbox" / "bundle" / name)])
    docker(*flags, "up", "-d", "--no-deps", "--no-build", "--pull", "never",
           "--force-recreate", "--wait", "--wait-timeout", "135", *sorted(CHANGED_ACTIVE))

def consoles():
    for port in (18080, 18081):
        for attempt in range(10):
            result = subprocess.run(["curl", "-q", "--noproxy", "*", "-s", "--max-time", "5",
                                     "-o", "/dev/null", "-w", "%{http_code}",
                                     f"http://127.0.0.1:{port}/"], capture_output=True)
            if result.returncode == 0 and result.stdout in (b"200", b"301", b"302", b"303", b"307", b"308"):
                break
            if attempt == 9:
                raise ValueError("console unavailable on port " + str(port))
            time.sleep(2)

def continuity(before, after):
    compare(before, after)
    for role in SERVICES:
        previous, now = before["services"][role], after["services"][role]
        if role not in CHANGED_ACTIVE and previous["id"] != now["id"]:
            raise ValueError("unexpected recreation: " + role)
        if previous["health"] == "healthy" and now["health"] != "healthy":
            raise ValueError("health check failed: " + role)

def attempt(apply, verify, recover):
    try:
        apply()
        return verify()
    except (Exception, KeyboardInterrupt) as error:
        print("V2 failed:", type(error).__name__, "attempting V1 recovery", flush=True)
        try:
            recover()
        except (Exception, KeyboardInterrupt) as failure:
            raise SystemExit("V1 recovery NOT verified: " + type(failure).__name__ +
                             ". Inspect LAB state before retrying.") from None
        raise SystemExit("V2 failed. V1 recovery verified.") from None

def run(args):
    current, target = args.current.absolute(), args.target.absolute()
    before = enterprise(PROJECT)
    mount_identity(before)
    source, old = admitted(current)
    goal, new = admitted(target, PINS / "gamma-status-v2-8fd050c6.json")
    delta = plan(current, target)
    _, pins = base_identity(PINS / "e17-named-ab91c2c9.json")
    validate_state(current, before, source, pins.bom_sha)
    state = current / ("base-" + PROJECT)
    glpi = current / ("business-" + PROJECT + "-glpi")
    paths = [state / n for n in ("lab.env", "observability.env", "n8n.env")] + [glpi / "glpi.env"]
    saved = [private(p) for p in paths]
    def guard():
        if docker("info", "--format", "{{.ID}}") != before["daemon"]:
            raise ValueError("Docker daemon changed")
        if saved != [private(p) for p in paths]:
            raise ValueError("private state changed")
        docker("volume", "inspect", *before["volumes"])
    def verify(active):
        guard()
        after = enterprise(PROJECT)
        reconcile(new if active else old, delta, after)
        continuity(before, after)
        if args.operation == "upgrade-check":
            receipts = sorted(target.parent.glob("pre-switch-*.json"))
            if receipts:
                continuity(json.loads(receipts[-1].read_text()), after)
        check_compose(current, target, after, old, new, active=active)
        consoles()
        print(json.dumps(dict(lab_release=goal if active else source, services=17,
                              volumes_checked=9, private_files_stable_during_command=True,
                              live_environment_matched=True, consoles_reachable=True,
                              production_authorized=False)), flush=True)
    for role in sorted(CHANGED_ACTIVE):
        check_image(old[role])
    if args.operation == "upgrade-check":
        active = int(before["services"]["gamma"]["image_reference"] == new["gamma"]["reference"])
        verify(active)
        return
    def restore():
        guard()
        switch(current, current)
        verify(0)
    if args.operation == "upgrade-rollback":
        if set(before["services"]) != SERVICES:
            raise ValueError("unexpected project topology")
        for role, row in before["services"].items():
            if row["image_reference"] not in (old[role]["reference"], new[role]["reference"]):
                raise ValueError("unrecognized image: " + role)
        restore()
        return
    reconcile(old, delta, before)
    check_compose(current, target, before, old, new)
    for role in sorted(CHANGED_ACTIVE):
        check_image(new[role])
    consoles()
    guard()
    if enterprise(PROJECT) != before:
        raise ValueError("inventory changed before switch")
    receipt = target.parent / ("pre-switch-" + str(time.time_ns()) + ".json")
    with receipt.open("x") as stream:
        json.dump(before, stream)
        stream.flush()
        os.fsync(stream.fileno())
    print("Pre-switch inventory", receipt, flush=True)
    print("Switching", *sorted(CHANGED_ACTIVE), flush=True)
    attempt(lambda: switch(current, target), lambda: verify(1), restore)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["upgrade-apply", "upgrade-rollback", "upgrade-check"])
    parser.add_argument("current", type=Path)
    parser.add_argument("project", choices=[PROJECT])
    parser.add_argument("target", type=Path)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    fd = os.open(args.current, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args)
    finally:
        os.close(fd)

if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as exc:
        sys.exit("Docker operation failed: " + str(exc.cmd[3:5]) + ". Inspect LAB state.")
