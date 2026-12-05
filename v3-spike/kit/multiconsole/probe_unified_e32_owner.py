"""Read-only E32 dependency import probe for the exact unified owner appliance.

The receiving harness must verify the image lock before use and invoke this over
stdin in a read-only container with no network, no mounts, and no credentials.
No scenario, workflow or Policy/admission function runs.
"""
import hashlib
import importlib
import json
from pathlib import Path
import sys

SOURCE = "8a08bef13c054a7c88418992de5614d6b0b073cf"
FILES = {
    "app/policy/lab_autonomy.py": "04adbcd0553fe52005f992c58792c07cea2206eb2ad68a3cccaf86613aa58381",
    "app/worker/v3_dependency_activity.py": "ef05e7d4e92adca8eba8c79d108729c25673944a8d8c7f8a0ee8284a5b0e1a2a",
    "lab/qa/dependency_product_worker_campaign.py": "18194253600347887572b45161ae2eed8cc260c0a8720da923d11faba6b6d997",
    "lab/vertical/dependency_admission_journal.py": "cef22829ed339023e7b064eb02449d7b3d4eb0b29a97a8bc4961fdb816cc6ed0",
    "lab/vertical/dependency_owner_http.py": "2193bb8c4e03d2334b61277f9097bd7af63840261a87b6551055f39206cf0ac1",
    "lab/vertical/lab_service_dependency_fixtures.py": "6a97ef666b966b2ba879d12773126dbe6e2b47872b08307bbd2ed1096d672d99",
}
MODULES = {
    "dependency_product_worker_campaign": "lab/qa/dependency_product_worker_campaign.py",
    "dependency_owner_http": "lab/vertical/dependency_owner_http.py",
    "dependency_admission_journal": "lab/vertical/dependency_admission_journal.py",
    "lab_service_dependency_fixtures": "lab/vertical/lab_service_dependency_fixtures.py",
    "worker.v3_dependency_activity": "app/worker/v3_dependency_activity.py",
    "policy.lab_autonomy": "app/policy/lab_autonomy.py",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_files(root):
    root = root.resolve()
    marker = root / "lab/source-sha"
    require(marker.is_file() and not marker.is_symlink() and
            marker.resolve().is_relative_to(root) and marker.read_bytes() == (SOURCE+"\n").encode(),
            "foreign marker")
    verified = {}
    for rel, expected in FILES.items():
        path = root / rel
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root),
                f"missing or redirected file: {rel}")
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        require(got == expected, f"content mismatch: {rel}")
        verified[rel] = got
    return verified


def main():
    require(sys.flags.isolated == 1 and sys.dont_write_bytecode, "use python -I -B")
    verified = verify_files(Path("/"))
    sys.path[:0] = ["/lab/qa", "/lab/vertical", "/app"]
    for name, rel in MODULES.items():
        module = importlib.import_module(name)
        require(Path(module.__file__).resolve() == Path("/") / rel, "foreign module: " + name)
    require(callable(sys.modules["dependency_product_worker_campaign"].qualify),
            "owner entry point not found")
    print(json.dumps({"result": "PASS", "classification": "UNIFIED_E32_OWNER_IMPORT_ONLY",
                      "source_sha": SOURCE, "modules": sorted(MODULES), "files": verified,
                      "dependency_target_started": False, "business_campaign_executed": False,
                      "action_authorized": False, "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    main()
