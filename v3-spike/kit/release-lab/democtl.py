"""Demo LAB controller: inventory and status only; no installation authority."""
import argparse
import json
from pathlib import Path
import subprocess

MODULES = {
    "storage": {"project": "aiops-demo-lab", "images": 3},
    "novashop": {"project": "aiops-demo-novashop", "images": 8},
}


def inventory():
    return {"classification": "DEMO_LAB_CANDIDATE",
            "modules": MODULES, "enterprise_interop_qualified": False,
            "production_authorized": False}


def status(module, runner=subprocess.run):
    project = MODULES[module]["project"]
    result = runner(["docker", "ps", "-a", "--filter",
                     "label=com.docker.compose.project=" + project,
                     "--format", "{{json .}}"], check=True,
                    capture_output=True, text=True)
    return {"module": module, "project": project,
            "containers": [json.loads(line) for line in result.stdout.splitlines()
                           if line.strip()],
            "production_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory")
    p = commands.add_parser("status")
    p.add_argument("module", choices=sorted(MODULES))
    args = parser.parse_args()
    result = inventory() if args.command == "inventory" else status(args.module)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
