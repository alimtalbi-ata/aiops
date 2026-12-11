#!/usr/bin/env python3
"""Generate isolated build-free Storage Compose modules from the existing LAB contracts."""
import argparse
import importlib.util
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
KIT = HERE.parent
spec = importlib.util.spec_from_file_location("storage_import", HERE / "storage-companion-import.py")
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)

MODULES = {
    "san": ("san-sim", ["compose.yml", "compose.mock.yml", "compose.observer.yml"],
            {"san-sim": "san-sim", "storage-mock-api": "storage-mock-api", "storage-observer": "storage-observer"}),
    "nas": ("nas-wire-lab", ["compose.yml"],
            {"nfs-lab": "nfs-lab", "smb-lab": "smb-lab", "probe": "nas-probe"}),
    "capacity": ("nas-wire-lab", ["compose.capacity.yml"],
                 {"smb-capacity": "smb-capacity", "capacity-client": "storage-capacity-client"}),
}

def materialize(module, source, images, destination):
    folder, files, names = MODULES[module]
    root = KIT / folder
    command = ["docker", "compose", "--project-directory", str(root), "--profile", "*"]
    for filename in files:
        command += ["-f", str(root / filename)]
    config = json.loads(subprocess.check_output(command + ["config", "--format", "json"], text=True))
    if set(config["services"]) != set(names):
        raise ValueError("unexpected service inventory")
    config.pop("name", None)
    if not config.get("networks") or any(
        network.get("internal") is not True or network.get("external")
        for network in config["networks"].values()
    ):
        raise ValueError("unexpected network exposure")
    if config.get("volumes") or config.get("configs"):
        raise ValueError("unexpected volume or config")
    for network in config["networks"].values():
        network.pop("name", None)
    for service, definition in config["services"].items():
        tag = "aiops-storage/" + names[service] + ":" + source
        actual = storage.docker("image", "inspect", "--format", "{{.Id}}", tag).strip()
        if actual != images[tag]:
            raise ValueError("image mismatch: " + tag)
        if (definition.get("user") != "1000:1000" or definition.get("read_only") is not True
                or definition.get("cap_drop") != ["ALL"] or definition.get("privileged")
                or definition.get("ports") or definition.get("volumes")
                or definition.get("network_mode") or definition.get("devices")
                or definition.get("cap_add") or definition.get("pid")
                or definition.get("ipc") or definition.get("extra_hosts")
                or "no-new-privileges:true" not in definition.get("security_opt", [])):
            raise ValueError("unexpected service privileges: " + service)
        definition.pop("build", None)
        definition["image"] = tag
        definition["pull_policy"] = "never"
    expected_secrets = {"sim_observer", "sim_controller", "mock_api_reader"} if module == "san" else set()
    if set(config.get("secrets", {})) != expected_secrets:
        raise ValueError("unexpected secrets")
    for name in expected_secrets:
        config["secrets"][name] = {"file": "./.secrets/" + name}
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    (destination / "compose.json").write_text(json.dumps(config, indent=2) + "\n")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_directory", type=pathlib.Path)
    parser.add_argument("destination", type=pathlib.Path)
    parser.add_argument("--module", choices=MODULES, required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--authorized-lab", action="store_true", required=True)
    args = parser.parse_args()
    _, images = storage.validate(args.archive_directory, args.source, args.manifest_sha256)
    materialize(args.module, args.source, images, args.destination)
    print(json.dumps({"module": args.module, "services": len(MODULES[args.module][2]),
                      "build_free": True, "services_started": False, "production_authorized": False}))

if __name__ == "__main__":
    main()
