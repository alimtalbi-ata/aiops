"""Export the five observed native console images; no product rebuild or runtime replay."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from distribution_manifest import canonical, sha, write_new, DAEMON

LOCK = {
    "glpi": "glpi/glpi@sha256:6bebc8758e2b8dbc1d9d197378ac8b89c2f312ca064f3b28df9d2b3842865900",
    "glpi-db": "mariadb@sha256:aed943ea1f5904cc600bc1459fb25fe09b1a4cf76b6c1ef9a65af57a8b9f1738",
    "mattermost": "mattermost/mattermost-team-edition@sha256:35927b9c535a9eb74f0e45385d3fe5d8308b16e0464031f157a834da8af3ee73",
    "mattermost-db": "postgres@sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d",
    "mattermost-callback": "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89",
}
BASE = {
    "source_sha": "62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3",
    "bom_sha256": "sha256:f00108bf25b4aa0523efb3dfbb661c9966ebb2545043022b51c00cb195aa6c9c",
    "receiver_run": 47923109976,
    "receiver_artifact": 16105599911,
    "receiver_archive_sha256": "sha256:bc8b8b2b2a4b8a6924607d4f3118accd493fcc40965fc693f45c547bbc5ca3e5",
    "convergence_receipt_sha256": "sha256:50d1329a065f910cc279bd4cb1f7c9241286574a7ee20b377aed7f2a0eee52e3",
}
OBSERVED = {
    "glpi": {"run": 47869282399, "artifact": 16082168227,
             "archive_sha256": "sha256:b208fcc9e22fad2146242653c74cbbb3375c8f9f5a3d9af212db4232f07ddc7c"},
    "mattermost": {"run": 47914008104, "artifact": 16102338464,
                  "archive_sha256": "sha256:44041bc674bf277f21fbc3f430a435b2a45d471550ee569099ace4ba7924f9b1"},
}
ROOT = Path("/tmp/aiops-v3-rootless-ci")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()


def file_digest(path):
    with path.open("rb") as f:
        return "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()


def export(out):
    e = os.environ
    require(e.get("GITHUB_ACTIONS") == "true" and e.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and e.get("GITHUB_REF_NAME") == "qa/v3-console-demo-projection-20261206"
            and os.getuid() != 0 and e.get("V3_ROOT") == str(ROOT), "disposable producer")
    require(e["DOCKER_HOST"] == f"unix:///run/user/{os.getuid()}/docker.sock"
            and docker("info", "--format", "{{.DockerRootDir}}") == str(ROOT / "docker-data")
            and "name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"),
            "dedicated rootless daemon")
    require(not docker("image", "ls", "-aq") and not docker("ps", "-aq"), "empty producer daemon")
    source = e["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}", source)
            and subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == source,
            "exact producer checkout")
    daemon = docker("info", "--format", "{{.ID}}")
    require(DAEMON.fullmatch(daemon), "producer daemon identity")
    require(out == Path(e["RUNNER_TEMP"]) / "native-console-companion" and not out.exists()
            and out.parent.resolve() == out.parent, "new private output")
    os.umask(0o077)
    out.mkdir(mode=0o700)
    images = {}
    for name, reference in sorted(LOCK.items()):
        subprocess.run(["docker", "pull", "--platform", "linux/amd64", reference], check=True, timeout=420)
        row, = json.loads(docker("image", "inspect", reference))
        require(row["Os"] == "linux" and row["Architecture"] == "amd64"
                and reference in row["RepoDigests"] and re.fullmatch(r"sha256:[a-f0-9]{64}", row["Id"]),
                "exact image identity: " + name)
        tag = "v3-native-console/" + name + ":ci"
        subprocess.run(["docker", "tag", reference, tag], check=True, timeout=60)
        require(docker("image", "inspect", "--format", "{{.Id}}", tag) == row["Id"], "tag identity")
        images[name] = {"reference": reference, "tag": tag, "image_id": row["Id"]}
    archive = out / "images.tar.gz"
    with archive.open("xb") as target:
        with gzip.GzipFile(filename="", fileobj=target, mode="wb", compresslevel=1, mtime=0) as compressed:
            with subprocess.Popen(["docker", "save", *[row["tag"] for row in images.values()]],
                                  stdout=subprocess.PIPE) as process:
                shutil.copyfileobj(process.stdout, compressed, length=1024 * 1024)
                require(process.wait() == 0, "docker export failed")
    manifest = {"schema_version": 1, "classification": "V3_NATIVE_CONSOLE_COMPANION_SIGNED_IMAGE_EXPORT_ONLY",
                "platform": "linux/amd64", "producer_checkout_sha": source, "producer_run": int(e["GITHUB_RUN_ID"]),
                "producer_daemon": daemon, "base_target": BASE, "observed_reference_evidence": OBSERVED,
                "images": images, "archive_sha256": file_digest(archive),
                "callback_support_embedded": False, "cold_load_qualified": False,
                "native_runtime_qualified": False, "same_runtime_convergence_qualified_by_export": False,
                "signature_scope": "EPHEMERAL_LAB", "production_authorized": False}
    write_new(out / "manifest.json", canonical(manifest))
    with tempfile.TemporaryDirectory(prefix="v3-native-console-sign-") as temp:
        private = Path(temp) / "key.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)], check=True)
        subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-outform", "DER",
                        "-out", str(out / "public.der")], check=True)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(private),
                        "-in", str(out / "manifest.json"), "-out", str(out / "manifest.sig")], check=True)
    subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                    "-inkey", str(out / "public.der"), "-rawin", "-in", str(out / "manifest.json"),
                    "-sigfile", str(out / "manifest.sig")], check=True)
    require((out / "public.der").stat().st_size == 44 and (out / "manifest.sig").stat().st_size == 64,
            "Ed25519 lengths")
    print(json.dumps({"result": "PASS", "producer_checkout_sha": source, "producer_daemon": daemon,
                      "manifest_sha256": file_digest(out / "manifest.json"),
                      "public_key_sha256": file_digest(out / "public.der"),
                      "archive_sha256": manifest["archive_sha256"], "images": images,
                      "cold_load_qualified": False, "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    require(len(sys.argv) == 2, "export-native-console-companion.py NEW_OUTPUT_DIRECTORY")
    export(Path(sys.argv[1]))
