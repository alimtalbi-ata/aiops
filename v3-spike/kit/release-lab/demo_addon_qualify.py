"""Run trusted local GAMMA scripts against an active LAB configuration."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import demo_addon as addon
import demo_addon_install as store


def verify(root, expected, names):
    with store.locked(root) as state:
        addon.require(state["active"] == expected != store.NONE, "stale active digest")
        with store.verified_layout(root, expected) as (layout, _):
            payloads = {}
            addon.validate(layout, payloads=payloads)
            for name in names:
                row = payloads.get("qualification-" + name, {})
                addon.require(row.get("kind") == "qualification" and
                              addon.encode(row["data"]) == addon.encode(addon.qualification(name)),
                              "missing or incompatible qualification module: " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--only", choices=addon.QUALIFICATION)
    parser.add_argument("--live-lab", action="store_true")
    args = parser.parse_args()
    names = [args.only] if args.only else list(addon.QUALIFICATION)
    sha = os.environ.get("GITHUB_SHA", "")
    addon.require(re.fullmatch("[0-9a-f]{40}", sha), "GITHUB_SHA required")
    verify(args.store, args.expected, names)
    out = args.output.resolve()
    addon.require(args.store not in out.parents and out != args.store, "separate output required")
    out.mkdir(mode=0o700)
    vertical = addon.ROOT / "v3-spike/vertical"
    candidate = str(args.candidate.resolve(strict=True))
    dashboard = [sys.executable, "-E", "-s", str(vertical / "gamma_dashboard.py")]
    incomplete = []
    for name in names:
        verify(args.store, args.expected, names)
        folder = out / name
        command = [sys.executable, "-I", str(vertical / "gamma_collect.py"), candidate,
                   str(folder), "--" + name]
        if args.live_lab:
            command.append("--live-lab")
        code = subprocess.run(command).returncode
        path = folder / (name + ".json")
        if code == 2 and args.live_lab and path.is_file():
            incomplete.append(name)
        elif code:
            raise SystemExit(code)
        dashboard.extend(["--" + name, str(path)])
    if not args.live_lab:
        for option, script, extra in [
            ("advisory", "gamma_advisory_score.py", []), ("rag", "gamma_rag_score.py", []),
            ("e25", "gamma_rag_bridge.py", [candidate])]:
            path = out / (option + ".json")
            path.write_bytes(subprocess.check_output([sys.executable, "-E", "-s", str(vertical / script), *extra]))
            dashboard.extend(["--" + option, str(path)])
    report = json.loads(subprocess.check_output(dashboard))
    verify(args.store, args.expected, names)
    report["addon"] = dict(active=args.expected, campaigns=names, live_requested=args.live_lab,
                           incomplete=incomplete, revision=sha)
    (out / "dashboard.json").write_bytes(addon.encode(report))
    return 2 if incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
