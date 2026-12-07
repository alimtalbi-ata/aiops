"""Cold-load exactly the five signed native companion images, without registry access.

The trust tuple must be pinned independently from the producer artifact.
This receiver does not start the product or claim native application readiness.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from distribution_manifest import canonical, sha, read_regular, write_new, SPKI_PREFIX
from importlib import import_module

producer = import_module("export-native-console-companion")
require, docker, file_digest = producer.require, producer.docker, producer.file_digest
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")


def verify(root, manifest_sha, key_sha, source, run, producer_daemon):
    require(root.is_dir() and root.resolve() == root
            and {p.name for p in root.iterdir()} == {"manifest.json", "manifest.sig", "public.der", "images.tar.gz"},
            "exact companion archive closure")
    require(all(p.is_file() and not p.is_symlink() for p in root.iterdir()), "regular members only")
    require(DIGEST.fullmatch(manifest_sha) and DIGEST.fullmatch(key_sha), "explicit trust anchors")
    raw = read_regular(root / "manifest.json", 16384)
    sig = read_regular(root / "manifest.sig", 64)
    key = read_regular(root / "public.der", 44)
    require(sha(raw) == manifest_sha and sha(key) == key_sha and len(sig) == 64
            and len(key) == 44 and key.startswith(SPKI_PREFIX), "pinned manifest/key identity")
    with tempfile.TemporaryDirectory(prefix="v3-native-receive-") as tmp:
        p = Path(tmp)
        for name, data in (("manifest", raw), ("sig", sig), ("key", key)):
            write_new(p / name, data)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                        "-inkey", str(p / "key"), "-rawin", "-in", str(p / "manifest"),
                        "-sigfile", str(p / "sig")], check=True, timeout=15)
    m = json.loads(raw)
    require(raw == canonical(m), "canonical signed statement")
    require(m["schema_version"] == 1 and m["classification"] == "V3_NATIVE_CONSOLE_COMPANION_SIGNED_IMAGE_EXPORT_ONLY"
            and m["platform"] == "linux/amd64" and m["producer_checkout_sha"] == source
            and re.fullmatch(r"[a-f0-9]{40}", source) and m["producer_run"] == run
            and producer.DAEMON.fullmatch(producer_daemon) and m["producer_daemon"] == producer_daemon
            and m["base_target"] == producer.BASE and m["observed_reference_evidence"] == producer.OBSERVED
            and m["signature_scope"] == "EPHEMERAL_LAB", "exact producer and base scope")
    require(all(m[k] is False for k in ("callback_support_embedded", "cold_load_qualified",
            "native_runtime_qualified", "same_runtime_convergence_qualified_by_export", "production_authorized")),
            "export-only scope")
    require(set(m["images"]) == set(producer.LOCK), "five-image inventory")
    for name, row in m["images"].items():
        require(set(row) == {"reference", "tag", "image_id"}
                and row["reference"] == producer.LOCK[name]
                and row["tag"] == "v3-native-console/" + name + ":ci"
                and DIGEST.fullmatch(row["image_id"]), "pinned image: " + name)
    require(DIGEST.fullmatch(m["archive_sha256"])
            and file_digest(root / "images.tar.gz") == m["archive_sha256"], "signed image archive digest")
    return m


def receive(root, out, manifest_sha, key_sha, source, run, producer_daemon):
    e = os.environ
    require(e.get("GITHUB_ACTIONS") == "true" and e.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and e.get("GITHUB_REF_NAME") == "qa/v3-console-demo-projection-20261206"
            and os.getuid() != 0 and e.get("V3_ROOT") == str(producer.ROOT), "disposable receiver")
    require(e["DOCKER_HOST"] == f"unix:///run/user/{os.getuid()}/docker.sock"
            and docker("info", "--format", "{{.DockerRootDir}}") == str(producer.ROOT / "docker-data")
            and "name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"), "rootless receiver")
    require(not docker("image", "ls", "-aq") and not docker("ps", "-aq"), "empty receiver daemon")
    daemon = docker("info", "--format", "{{.ID}}")
    require(producer.DAEMON.fullmatch(daemon) and daemon != producer_daemon, "independent receiver daemon")
    require(root == Path(e["RUNNER_TEMP"]) / "native-console-companion"
            and out == Path(e["RUNNER_TEMP"]) / "native-console-cold-proof.json"
            and not out.exists() and not out.is_symlink(), "private receiver paths")
    m = verify(root, manifest_sha, key_sha, source, run, producer_daemon)
    # Docker load consumes the verified local archive only; no pull or build.
    subprocess.run(["docker", "load", "-i", str(root / "images.tar.gz")], check=True, timeout=900)
    tags = {row["tag"] for row in m["images"].values()}
    require(set(docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}").splitlines()) == tags,
            "loaded tag closure")
    require(set(docker("image", "ls", "-aq", "--no-trunc").splitlines()) ==
            {row["image_id"] for row in m["images"].values()}, "loaded image closure")
    for row in m["images"].values():
        actual, = json.loads(docker("image", "inspect", row["tag"]))
        require(actual["Id"] == row["image_id"] and actual["Os"] == "linux"
                and actual["Architecture"] == "amd64", "loaded image identity")
    require(not docker("ps", "-aq"), "no runtime started")
    write_new(out, canonical({"classification": "V3_NATIVE_CONSOLE_COMPANION_COLD_LOAD_ONLY",
              "result": "PASS", "producer_checkout_sha": source, "producer_run": run,
              "producer_daemon": producer_daemon, "receiver_daemon": daemon,
              "qualification_checkout_sha": e["GITHUB_SHA"], "base_target": m["base_target"],
              "manifest_sha256": manifest_sha, "public_key_sha256": key_sha,
              "archive_sha256": m["archive_sha256"], "images": m["images"],
              "cold_load_qualified": True, "native_runtime_qualified": False,
              "product_runtime_started": False, "callback_support_embedded": False,
              "production_authorized": False}))


if __name__ == "__main__":
    require(len(sys.argv) == 8, "receive-native-console-companion.py DIR OUT MANIFEST_SHA KEY_SHA SOURCE RUN PRODUCER_DAEMON")
    root, out, manifest_sha, key_sha, source, run, daemon = sys.argv[1:]
    receive(Path(root), Path(out), manifest_sha, key_sha, source, int(run), daemon)
