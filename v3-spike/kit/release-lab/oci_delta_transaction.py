"""Atomic selection of an authenticated LAB QA image."""

import argparse
import fcntl
import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path

from distribution_manifest import (
    canonical, read_regular, require, sha,
)
from oci_transport import parse
from oci_delta_admission import admit
from oci_qualification_verify import verify_qualification

ROLE = "enterprise-browser"

PREFIX = "127.0.0.1:15083/aiops-v3/" + ROLE + "@"

BASE_TRUST = (
    "sha256:a93f06fe908187d73a35d5a9d41f0caa0"
    "a7118a4d68e7d0cea3a1fb1a57f62ec"
)

DELTA_TRUST = (
    "sha256:0a198580a3653e67ef90c023b9a46bce0"
    "663cfd5a8506c7bff4524cf3405d956"
)


def atomic_write(root, document):
    fd, name = tempfile.mkstemp(
        prefix=".selection-", dir=root
    )

    try:
        with os.fdopen(fd, "wb") as f:
            f.write(canonical(document))
            f.flush()
            os.fsync(f.fileno())

        os.replace(name, root / "active-selection.json")

        directory = os.open(root, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    finally:
        if os.path.exists(name):
            os.unlink(name)


def inspect_image(row):
    ref = PREFIX + row["manifest_digest"]

    docker = ["docker", "--context", "rootless"]

    options = json.loads(subprocess.check_output(
        docker + [
            "info", "--format",
            "{{json .SecurityOptions}}",
        ],
        timeout=30,
    ))

    require(
        "name=rootless" in options,
        "rootless daemon required",
    )

    image, = json.loads(subprocess.check_output(
        docker + ["image", "inspect", ref],
        timeout=30,
    ))

    require(
        ref in image["RepoDigests"]
        and image["Id"] == row["engine_image_id"]
        and image["Os"] == "linux"
        and image["Architecture"] == "amd64",
        "local image identity mismatch",
    )

    return ref


def transaction(operation, config_path, proof_dir, root):
    require(os.getuid() != 0, "non-root required")

    require(
        operation in ("apply", "rollback", "status"),
        "unsupported transaction",
    )

    root = Path(root)
    proof_dir = Path(proof_dir)

    root.mkdir(mode=0o700, exist_ok=True)

    st = root.lstat()

    require(
        stat.S_ISDIR(st.st_mode)
        and st.st_uid == os.getuid()
        and not st.st_mode & 0o077,
        "private transaction directory required",
    )

    fd = os.open(
        root / ".lock",
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
        0o600,
    )

    with os.fdopen(fd, "r+b") as lock:
        require(
            stat.S_ISREG(os.fstat(lock.fileno()).st_mode),
            "invalid lock",
        )

        fcntl.flock(lock, fcntl.LOCK_EX)

        config = parse(
            read_regular(config_path, 64 * 1024)
        )

        require(
            config["base_trust"] == BASE_TRUST
            and config["delta_trust"] == DELTA_TRUST,
            "untrusted LAB signing identity",
        )

        admission = admit(**config)

        require(
            admission["replaced_roles"] == [ROLE],
            "unsupported transaction scope",
        )

        base_raw = read_regular(
            config["base_bom"], 1024**2
        )

        partial_raw = read_regular(
            config["partial_bom"], 1024**2
        )

        require(
            sha(base_raw) == admission["base_bom_sha256"]
            and sha(partial_raw)
                == admission["partial_bom_sha256"],
            "BOM changed after admission",
        )

        base = parse(base_raw)["images"][ROLE]
        candidate = parse(partial_raw)["images"][ROLE]

        proof = verify_qualification(
            proof_dir / "qualification-receipt.json",
            proof_dir / "qualification-receipt.sig",
            config["delta_public"],
            DELTA_TRUST,
            proof_dir / "qualification-receipt.log",
            admission,
            candidate["manifest_digest"],
        )

        previous_ref = inspect_image(base)
        candidate_ref = inspect_image(candidate)

        binding = {
            "schema_version": 1,
            "classification": "V3_LAB_QA_SELECTION",
            "component": ROLE,
            "base_bom_sha256": admission["base_bom_sha256"],
            "partial_bom_sha256":
                admission["partial_bom_sha256"],
            "qualification_receipt_sha256":
                proof["qualification_receipt_sha256"],
            "original_reference": previous_ref,
            "candidate_reference": candidate_ref,
            "preserved_images": 23,
            "services_restarted": 0,
            "runtime_activated": False,
            "installation_authorized": False,
            "production_authorized": False,
        }

        path = root / "active-selection.json"

        if path.exists() or path.is_symlink():
            state = parse(read_regular(path, 64 * 1024))

            require(
                set(state) == set(binding) | {
                    "selected_reference", "generation",
                },
                "invalid transaction state",
            )

            require(
                all(state[k] == v for k, v in binding.items()),
                "foreign transaction state",
            )

            require(
                state["selected_reference"] in (
                    previous_ref, candidate_ref,
                )
                and type(state["generation"]) is int
                and state["generation"] >= 0,
                "invalid selection",
            )
        else:
            state = {
                **binding,
                "selected_reference": previous_ref,
                "generation": 0,
            }

        desired = {
            "apply": candidate_ref,
            "rollback": previous_ref,
            "status": state["selected_reference"],
        }[operation]

        changed = desired != state["selected_reference"]

        if changed:
            state["selected_reference"] = desired
            state["generation"] += 1
            atomic_write(root, state)

        return {
            **state,
            "result": "LAB_QA_SELECTION_PASS",
            "operation": operation,
            "changed": changed,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "operation",
        choices=("apply", "rollback", "status"),
    )

    parser.add_argument("configuration")
    parser.add_argument("proof_directory")
    parser.add_argument("state_directory")

    args = parser.parse_args()

    print(json.dumps(transaction(
        args.operation,
        args.configuration,
        args.proof_directory,
        args.state_directory,
    ), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
