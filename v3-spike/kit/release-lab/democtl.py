"""Demo LAB controller: isolated candidate module lifecycle; no production authority."""
import argparse
import json
import hashlib
import os
from pathlib import Path
import subprocess

MODULES = {
    "storage": {"project": "aiops-demo-lab", "images": 3},
    "novashop": {"project": "aiops-demo-novashop", "images": 8},
}


def docker_environment():
    env = {"PATH": "/usr/bin:/bin"}
    host = os.environ.get("DOCKER_HOST")
    if host is not None:
        expected = f"unix:///run/user/{os.getuid()}/docker.sock"
        if (host != expected or os.getuid() == 0
                or os.environ.get("GITHUB_ACTIONS") != "true"
                or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
            raise ValueError("Unsupported explicit Docker endpoint")
        env["DOCKER_HOST"] = expected
        env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    return env


def inventory():
    return {"classification": "DEMO_LAB_CANDIDATE",
            "modules": MODULES, "enterprise_interop_qualified": False,
            "production_authorized": False}


def status(module, runner=subprocess.run):
    project = MODULES[module]["project"]
    result = runner(["docker", "ps", "-a", "--filter",
                     "label=com.docker.compose.project=" + project,
                     "--format", "{{json .}}"], check=True,
                    capture_output=True, text=True, env=docker_environment())
    return {"module": module, "project": project,
            "containers": [json.loads(line) for line in result.stdout.splitlines()
                           if line.strip()],
            "production_authorized": False}


def status_all(runner=subprocess.run):
    # Reuse project-scoped read-only queries; expose counts, not raw metadata.
    modules = {}
    for module in sorted(MODULES):
        observed = status(module, runner)
        modules[module] = {"project": observed["project"],
                           "containers": len(observed["containers"]),
                           "running": sum(c.get("State") == "running"
                                          for c in observed["containers"])}
    return {"classification": "DEMO_STATUS_ONLY", "modules": modules,
            "runtime_qualified": False, "production_authorized": False}


def recover_plan(destination, runner=subprocess.run):
    # Inspect only; never remove a journal or retry a partial installation.
    root = Path(destination)
    journal = root / "install-state.json"
    states = {"preflight-complete", "storage-starting", "novashop-starting",
              "partial-failure-inspect-before-retry", "both-start-commands-completed"}
    state = "absent"
    if journal.is_symlink():
        raise ValueError("Invalid Demo install journal")
    if journal.exists():
        if not journal.is_file():
            raise ValueError("Invalid Demo install journal")
        with journal.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("Oversized Demo install journal")
        record = json.loads(raw)
        if (not isinstance(record, dict) or record.get("state") not in states
                or record.get("production_authorized") is not False):
            raise ValueError("Invalid Demo install journal state")
        state = record["state"]
    observed = status_all(runner)
    return {"classification": "DEMO_RECOVERY_PLAN_ONLY", "journal_state": state,
            "modules": observed["modules"], "next_action": "MANUAL_INSPECTION",
            "retry_authorized": False, "docker_mutated": False,
            "production_authorized": False}


def prepare_novashop(bundle, destination, source, producer, key_sha):
    # Reuse the authenticated archive and full OCI blob verifier.
    from novashop_demo_layout import prepare
    return prepare(bundle, destination, source, producer, key_sha)


def render_novashop(bundle, destination, source, producer, key_sha, *, loopback=False):
    from novashop_demo_compose import render
    return render(Path(bundle), Path(destination), source, producer, key_sha,
                  loopback=loopback)


def verify_storage(bundle, trusted_key, runner=subprocess.run):
    # Same signature/checksum protocol as addonctl.sh; never execute bundle code.
    bundle = Path(bundle).resolve(strict=True)
    key = Path(trusted_key).resolve(strict=True)
    runner(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin",
            "-inkey", str(key), "-in", "SHA256SUMS", "-sigfile",
            "SHA256SUMS.sig"], cwd=bundle, check=True, capture_output=True)
    runner(["sha256sum", "--strict", "-c", "SHA256SUMS"],
           cwd=bundle, check=True, capture_output=True)
    return {"module": "storage", "signature_and_checksums_verified": True,
            "runtime_qualified": False, "production_authorized": False}


def validate_storage_lifecycle_inputs(bundle, trusted_key, runner=subprocess.run):
    bundle = Path(bundle).resolve(strict=True)
    key = Path(trusted_key).resolve(strict=True)
    if key.is_relative_to(bundle):
        raise ValueError("Trusted key must be supplied outside the bundle")
    if (bundle / ".env").exists() or (bundle / ".env").is_symlink():
        raise ValueError("Unexpected Compose .env in Storage bundle")
    verify_storage(bundle, key, runner)
    # Require signed coverage of every executable lifecycle input.
    required = {"addonctl.sh", "compose.yml", "compose.mock.yml",
                "compose.observer.yml", "compose.offline.yml",
                "images.tar", "image-ids.txt"}
    entries = {}
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if name in entries:
            raise ValueError("Duplicate manifest entry")
        entries[name] = digest
    for name in required:
        path = bundle / name
        if (name not in entries or path.is_symlink() or not path.is_file()
                ):
            raise ValueError("Missing or invalid signed lifecycle input: " + name)
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != entries[name]:
                raise ValueError("Invalid signed lifecycle digest: " + name)
    return bundle, key


def storage_lifecycle(action, bundle, trusted_key, runner=subprocess.run):
    if action not in ("install", "stop", "remove"):
        raise ValueError("Unsupported storage action")
    bundle, key = validate_storage_lifecycle_inputs(bundle, trusted_key, runner)
    # Use a minimal environment; do not inherit Compose project overrides.
    try:
        runner(["bash", str(bundle / "addonctl.sh"), action], cwd=bundle,
               env={**docker_environment(), "DEMO_TRUSTED_PUBLIC_KEY": str(key)},
               check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        # Publish only fixed diagnostic labels, never captured command output.
        stderr = (exc.stderr or "").lower()
        stdout = (exc.stdout or "").lower()
        categories = (
            ("conflicting addon image:", "IMAGE_TAG_CONFLICT"),
            ("no space left on device", "DISK_EXHAUSTED"),
            ("permission denied", "PERMISSION_DENIED"),
            ("cannot connect to the docker daemon", "DOCKER_UNREACHABLE"),
            ("is not a docker command", "DOCKER_COMMAND_UNAVAILABLE"),
            ("address already in use", "ADDRESS_IN_USE"),
            ("unhealthy", "UNHEALTHY"),
        )
        matches = [label for marker, label in categories if marker in stderr]
        # GNU diff emits normal-format change headers on stdout, not stderr.
        # Report only the fixed category; never publish image IDs or raw output.
        import re
        if re.search(r"(?m)^\d+(?:,\d+)?[acd]\d+(?:,\d+)?$", stdout):
            matches.append("IMAGE_READBACK_DIFF")
        loaded = "loaded image:" in stdout
        verified = "signature verified successfully" in stdout
        raise RuntimeError(
            f"Storage {action} failed: exit={exc.returncode}; "
            f"diagnostics={','.join(matches) or 'UNCLASSIFIED'}; "
            f"signature_message={verified}; image_load_message={loaded}"
        ) from None
    return {"module": "storage", "action": action,
            "runtime_qualified": False, "production_authorized": False}


def install_novashop(bundle, destination, source, producer, key_sha, runner=subprocess.run):
    # Candidate installation on a disposable LAB receiver only.
    import os
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise ValueError("NovaShop installation requires disposable GitHub-hosted LAB")
    bundle = Path(bundle).resolve(strict=True)
    root = Path(destination).resolve()
    if status("novashop", runner)["containers"]:
        raise ValueError("Existing NovaShop project; refusing fresh installation")
    root.mkdir(mode=0o700)
    layout = root / "layout"
    compose = root / "compose"
    proof = root / "proof"
    prepare_novashop(bundle, layout, source, producer, key_sha)
    render_novashop(bundle, compose, source, producer, key_sha)
    return start_prepared_novashop(root, runner)


def start_prepared_novashop(root, runner=subprocess.run):
    layout, compose, proof = root / "layout", root / "compose", root / "proof"
    if status("novashop", runner)["containers"]:
        raise ValueError("Existing NovaShop project")
    # Validate the authenticated render receipt before importing images or starting containers.
    for name in ("compose.json", ".env", "receipt.json"):
        item = compose / name
        if item.is_symlink() or not item.is_file():
            raise ValueError("Missing regular lifecycle input: " + name)
    receipt = json.loads((compose / "receipt.json").read_text())
    compose_raw = (compose / "compose.json").read_bytes()
    if receipt.get("project") != MODULES["novashop"]["project"] or receipt.get("compose_sha256") != "sha256:" + hashlib.sha256(compose_raw).hexdigest():
        raise ValueError("Compose receipt mismatch")
    if receipt.get("env_sha256") != "sha256:" + hashlib.sha256((compose / ".env").read_bytes()).hexdigest():
        raise ValueError("Environment receipt mismatch")
    # The receipt binds bytes, but the rendered Compose must also target the
    # isolated Demo project before any authenticated OCI image is imported.
    if json.loads(compose_raw).get("name") != MODULES["novashop"]["project"]:
        raise ValueError("Unexpected NovaShop Compose project")
    env = docker_environment()
    importer = Path(__file__).resolve().with_name("novashop_demo_import.sh")
    runner(["bash", str(importer), str(layout), str(proof)], cwd=root,
           env=env, check=True)
    command = ["docker", "compose", "-p", "aiops-demo-novashop",
               "-f", str(compose / "compose.json"), "--env-file",
               str(compose / ".env")]
    runner(command + ["config", "--quiet"], cwd=compose, env=env, check=True)
    try:
        runner(command + ["up", "-d", "--no-build", "--pull", "never",
                          "--wait", "--wait-timeout", "200"],
               cwd=compose, env=env, check=True)
    except subprocess.CalledProcessError:
        # Preserve evidence and volumes; never automatically delete images.
        runner(command + ["stop"], cwd=compose, env=env, check=False)
        raise
    return {"module": "novashop", "compose_start_completed": True,
            "runtime_qualified": False, "enterprise_interop_qualified": False,
            "production_authorized": False}


def validate_novashop_lifecycle_inputs(destination):
    import os
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise ValueError("NovaShop lifecycle requires disposable GitHub-hosted LAB")
    compose = Path(destination).resolve(strict=True) / "compose"
    for name in ("compose.json", ".env", "receipt.json"):
        path = compose / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing regular lifecycle input: " + name)
    receipt = json.loads((compose / "receipt.json").read_text())
    raw = (compose / "compose.json").read_bytes()
    if receipt["project"] != MODULES["novashop"]["project"] or receipt["compose_sha256"] != "sha256:" + hashlib.sha256(raw).hexdigest():
        raise ValueError("Compose receipt mismatch")
    env_path = compose / ".env"
    if receipt.get("env_sha256") != "sha256:" + hashlib.sha256(env_path.read_bytes()).hexdigest():
        raise ValueError("Environment receipt mismatch")
    model = json.loads(raw)
    if model["name"] != MODULES["novashop"]["project"]:
        raise ValueError("Unexpected project")
    return compose


def novashop_lifecycle(action, destination, runner=subprocess.run):
    if action not in ("stop", "remove"):
        raise ValueError("Unsupported NovaShop action")
    compose = validate_novashop_lifecycle_inputs(destination)
    command = ["docker", "compose", "-p", MODULES["novashop"]["project"],
               "-f", str(compose / "compose.json"), "--env-file", str(compose / ".env")]
    runner(command + ["stop" if action == "stop" else "down"],
           cwd=compose, env=docker_environment(), check=True)
    return {"module": "novashop", "action": action,
            "volumes_deleted": False, "production_authorized": False}


def lifecycle_all(action, storage_bundle, storage_key, destination, runner=subprocess.run):
    if action not in ("stop", "remove"):
        raise ValueError("Unsupported combined lifecycle action")
    # Validate both modules before the first mutation.
    validate_novashop_lifecycle_inputs(destination)
    validate_storage_lifecycle_inputs(storage_bundle, storage_key, runner)
    novashop_lifecycle(action, destination, runner)
    storage_lifecycle(action, storage_bundle, storage_key, runner)
    observed = status_all(runner)
    return {"classification": "DEMO_LIFECYCLE_COMMANDS_COMPLETED",
            "action": action, "modules": observed["modules"],
            "volumes_deleted": False, "runtime_qualified": False,
            "production_authorized": False}


def preflight_all(storage_bundle, storage_key, nova_bundle, destination,
                  source, producer, key_sha, runner=subprocess.run):
    # Read-only Docker checks and authenticated preparation; no image import.
    import os
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise ValueError("Combined preflight requires disposable GitHub-hosted LAB")
    storage_bundle = Path(storage_bundle).resolve(strict=True)
    storage_key = Path(storage_key).resolve(strict=True)
    if storage_key.is_relative_to(storage_bundle):
        raise ValueError("Storage trust key must be external")
    if (storage_bundle / ".env").exists() or (storage_bundle / ".env").is_symlink():
        raise ValueError("Unexpected Storage .env")
    for module in MODULES:
        if status(module, runner)["containers"]:
            raise ValueError("Existing Demo project: " + module)
    validate_storage_lifecycle_inputs(storage_bundle, storage_key, runner)
    storage = {"module": "storage", "signature_and_checksums_verified": True,
               "lifecycle_inputs_verified": True, "production_authorized": False}
    root = Path(destination).resolve()
    root.mkdir(mode=0o700)
    nova = prepare_novashop(Path(nova_bundle), root / "layout", source, producer, key_sha)
    rendered = render_novashop(Path(nova_bundle), root / "compose", source, producer, key_sha)
    compose = root / "compose"
    # Reject an authenticated but foreign Compose project during preflight,
    # before the combined installer can start Storage or import OCI images.
    for name in ("compose.json", ".env", "receipt.json"):
        item = compose / name
        if item.is_symlink() or not item.is_file():
            raise ValueError("Missing regular lifecycle input: " + name)
    compose_raw = (compose / "compose.json").read_bytes()
    receipt = json.loads((compose / "receipt.json").read_text())
    if (receipt.get("project") != MODULES["novashop"]["project"]
            or receipt.get("compose_sha256") != "sha256:" + hashlib.sha256(compose_raw).hexdigest()
            or receipt.get("env_sha256") != "sha256:" + hashlib.sha256((compose / ".env").read_bytes()).hexdigest()):
        raise ValueError("NovaShop preflight receipt mismatch")
    compose_model = json.loads(compose_raw)
    if compose_model.get("name") != MODULES["novashop"]["project"]:
        raise ValueError("Unexpected NovaShop Compose project")
    runner(["docker", "compose", "-p", MODULES["novashop"]["project"],
            "-f", str(compose / "compose.json"), "--env-file", str(compose / ".env"),
            "config", "--quiet"], cwd=compose, env=docker_environment(), check=True)
    return {"classification": "DEMO_PREFLIGHT_ONLY", "storage": storage,
            "novashop": nova, "novashop_compose": rendered, "docker_mutated": False,
            "runtime_qualified": False, "production_authorized": False}


def install_all(storage_bundle, storage_key, nova_bundle, destination,
                source, producer, key_sha, runner=subprocess.run, *, enterprise_contract):
    compatibility = check_enterprise_contract(enterprise_contract)
    root = Path(destination).resolve()
    # Never overwrite an earlier partial install journal: it requires inspection.
    # Refuse before preflight can create or modify any destination files.
    if (root / "install-state.json").exists() or (root / "install-state.json").is_symlink():
        raise ValueError("Existing Demo install journal; inspect before retry")
    preflight_all(storage_bundle, storage_key, nova_bundle, root,
                  source, producer, key_sha, runner)
    journal = root / "install-state.json"
    # Exclusive creation closes the race between the initial check and preflight.
    # Existing or symlinked journals must never be truncated.
    with journal.open("x") as stream:
        # Keep the original file open; never reopen a replaceable pathname
        # for writes after external lifecycle commands have run.
        original = os.fstat(stream.fileno())
        def check_identity():
            try:
                current = journal.lstat()
            except FileNotFoundError:
                raise ValueError("Demo install journal identity changed") from None
            if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
                raise ValueError("Demo install journal identity changed")
        def record(state):
            check_identity()
            stream.seek(0)
            stream.write(json.dumps({"state": state, "production_authorized": False}))
            stream.truncate()
            stream.flush()
            os.fsync(stream.fileno())
            check_identity()
        record("preflight-complete")
        try:
            if status("storage", runner)["containers"]:
                raise ValueError("Existing Storage project")
            record("storage-starting")
            storage_lifecycle("install", storage_bundle, storage_key, runner)
            record("novashop-starting")
            start_prepared_novashop(root, runner)
        except Exception:
            record("partial-failure-inspect-before-retry")
            raise
        record("both-start-commands-completed")
    return {"modules": sorted(MODULES), "compatibility": compatibility, "runtime_qualified": False,
            "enterprise_interop_qualified": False, "production_authorized": False}


def check_enterprise_contract(document):
    # Reuse the sibling Demo contract without importing an Enterprise runtime.
    import importlib.util
    path = Path(__file__).resolve().parent.parent / "san-sim" / "enterprise_compat.py"
    spec = importlib.util.spec_from_file_location("demo_enterprise_compat", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Path(document).open() as stream:
        return module.negotiate(json.load(stream))


def serve_catalog(bundle, port=18083, runner=subprocess.run):
    import sys
    root = Path(bundle).resolve(strict=True)
    viewer = root / "serve_storage_catalog.py"
    if not viewer.is_file():
        raise ValueError("Storage catalog unavailable in this bundle")
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid catalog port")
    return runner([sys.executable, str(viewer), "--directory", str(root),
                   "--port", str(port)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory")
    p = commands.add_parser("catalog", help="Open the local Storage scenario viewer")
    p.add_argument("module", choices=["storage"])
    p.add_argument("bundle", type=Path)
    p.add_argument("--port", type=int, default=18083)
    commands.add_parser("status-all")
    p = commands.add_parser("recover-plan")
    p.add_argument("destination", type=Path)
    p = commands.add_parser("check-enterprise")
    p.add_argument("document", type=Path)
    p = commands.add_parser("status")
    p.add_argument("module", choices=sorted(MODULES))
    p = commands.add_parser("prepare-novashop")
    p.add_argument("bundle", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("source")
    p.add_argument("producer")
    p.add_argument("trusted_key_sha")
    p = commands.add_parser("render-novashop")
    p.add_argument("bundle", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("source")
    p.add_argument("producer")
    p.add_argument("trusted_key_sha")
    p.add_argument("--loopback-gateway", action="store_true")
    p = commands.add_parser("verify-storage")
    p.add_argument("bundle", type=Path)
    p.add_argument("trusted_key", type=Path)
    for action in ("install", "stop", "remove"):
        p = commands.add_parser(action)
        p.add_argument("module", choices=["storage"])
        p.add_argument("bundle", type=Path)
        p.add_argument("trusted_key", type=Path)
    p = commands.add_parser("install-novashop")
    p.add_argument("bundle", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("source")
    p.add_argument("producer")
    p.add_argument("trusted_key_sha")
    for action in ("stop-novashop", "remove-novashop"):
        p = commands.add_parser(action)
        p.add_argument("destination", type=Path)
    for action in ("stop-all", "remove-all"):
        p = commands.add_parser(action)
        p.add_argument("storage_bundle", type=Path)
        p.add_argument("storage_key", type=Path)
        p.add_argument("destination", type=Path)
    for action in ("preflight-all", "install-all"):
        p = commands.add_parser(action)
        p.add_argument("storage_bundle", type=Path)
        p.add_argument("storage_key", type=Path)
        p.add_argument("nova_bundle", type=Path)
        p.add_argument("destination", type=Path)
        p.add_argument("source")
        p.add_argument("producer")
        p.add_argument("trusted_key_sha")
        p.add_argument("--enterprise-contract", type=Path, required=(action == "install-all"))
    args = parser.parse_args()
    if args.command == "catalog":
        serve_catalog(args.bundle, args.port)
        return
    if args.command == "inventory":
        result = inventory()
    elif args.command == "recover-plan":
        result = recover_plan(args.destination)
    elif args.command == "status-all":
        result = status_all()
    elif args.command == "check-enterprise":
        result = check_enterprise_contract(args.document)
    elif args.command == "status":
        result = status(args.module)
    elif args.command in ("stop-novashop", "remove-novashop"):
        result = novashop_lifecycle(args.command.split("-")[0], args.destination)
    elif args.command in ("stop-all", "remove-all"):
        result = lifecycle_all(args.command.split("-")[0], args.storage_bundle,
                               args.storage_key, args.destination)
    elif args.command == "install-all":
        result = install_all(args.storage_bundle, args.storage_key, args.nova_bundle,
                             args.destination, args.source, args.producer, args.trusted_key_sha,
                             enterprise_contract=args.enterprise_contract)
    elif args.command == "preflight-all":
        if args.enterprise_contract:
            check_enterprise_contract(args.enterprise_contract)
        result = preflight_all(args.storage_bundle, args.storage_key, args.nova_bundle,
                               args.destination, args.source, args.producer, args.trusted_key_sha)
    elif args.command == "install-novashop":
        result = install_novashop(args.bundle, args.destination, args.source,
                                  args.producer, args.trusted_key_sha)
    elif args.command == "render-novashop":
        result = render_novashop(args.bundle, args.destination, args.source,
                                 args.producer, args.trusted_key_sha,
                                 loopback=args.loopback_gateway)
    elif args.command == "verify-storage":
        result = verify_storage(args.bundle, args.trusted_key)
    elif args.command in ("install", "stop", "remove"):
        result = storage_lifecycle(args.command, args.bundle, args.trusted_key)
    else:
        result = prepare_novashop(args.bundle, args.destination, args.source,
                                  args.producer, args.trusted_key_sha)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
