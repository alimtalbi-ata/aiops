"""Demo LAB controller: inventory, status and NovaShop preparation; no installation authority."""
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


def prepare_novashop(bundle, destination, source, producer, key_sha):
    # Reuse the authenticated archive and full OCI blob verifier.
    from novashop_demo_layout import prepare
    return prepare(bundle, destination, source, producer, key_sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory")
    p = commands.add_parser("status")
    p.add_argument("module", choices=sorted(MODULES))
    p = commands.add_parser("prepare-novashop")
    p.add_argument("bundle", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("source")
    p.add_argument("producer")
    p.add_argument("trusted_key_sha")
    args = parser.parse_args()
    if args.command == "inventory":
        result = inventory()
    elif args.command == "status":
        result = status(args.module)
    else:
        result = prepare_novashop(args.bundle, args.destination, args.source,
                                  args.producer, args.trusted_key_sha)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
