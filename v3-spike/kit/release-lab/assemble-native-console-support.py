"""Assemble pinned standalone companion support; no Docker mutation.

The caller supplies the independently qualified cold-load receipt and its digest.
The generated files are unsigned assembly output, not runtime qualification.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import shutil
from importlib import import_module

from distribution_manifest import canonical, read_regular, sha, write_new

producer = import_module("export-native-console-companion")
require = producer.require
SOURCE = Path(__file__).resolve().parents[2]
FILES = {
    "kit/glpi-native.compose.yml": "b2e1ddd66d8dcf7b8fd289f3c4cd57cfa054658f",
    "kit/mattermost-native.compose.yml": "117caf9f9ce6051cee785bca187a32f15ac87063",
    "kit/glpi-native-fixture.php": "f1815a219414a9781ceb324b9e114648cf23a295",
    "kit/mattermost-native-callback.py": "4fb810f69683d228b7189963892b2e160c097c81",
    "vertical/mattermost_demo.py": "d88e1751c28d5ce96489d2a09ebccb5cc96d5cfe",
    "vertical/copilot_context.py": "1a4e613a640a4f5fc843162b5e854c64fd2a9546",
    "vertical/analyst_critic.py": "b805f2d8de8c4f008c45505c7774bd70bd7aa238",
    "vertical/evidence_retrieval.py": "7115b91409d34ab89d47b5ba0d7457a4d434a20d",
    "vertical/document_retrieval.py": "6ed9728a5b3de858489b42461ab657981cdeea71",
}


def source_file(name):
    p = SOURCE / name
    require(p.resolve() == p, "linked support path")
    data = read_regular(p, 2 * 1024 * 1024)
    blob = hashlib.sha1(("blob " + str(len(data)) + "\0").encode() + data).hexdigest()
    require(blob == FILES[name], "unexpected support revision: " + name)
    return data


def pinned_compose(raw, replacements):
    text = raw.decode("utf-8")
    for marker, name in replacements:
        old = "    image: " + marker + "\n"
        require(text.count(old) == 1, "unexpected image declaration: " + name)
        text = text.replace(old, "    image: v3-native-console/" + name + ":ci\n    pull_policy: never\n")
    return text.encode("utf-8")


def assemble(receipt, expected_digest, out):
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", expected_digest), "independent receipt digest")
    raw = read_regular(receipt, 16384)
    require(sha(raw) == expected_digest, "cold-load receipt identity")
    r = json.loads(raw)
    require(r["classification"] == "V3_NATIVE_CONSOLE_COMPANION_COLD_LOAD_ONLY"
            and r["result"] == "PASS" and r["cold_load_qualified"] is True
            and r["base_target"] == producer.BASE and r["producer_daemon"] != r["receiver_daemon"]
            and r["production_authorized"] is False and r["product_runtime_started"] is False,
            "exact cold-load scope")
    require(set(r["images"]) == set(producer.LOCK), "image closure")
    for name, row in r["images"].items():
        require(row["reference"] == producer.LOCK[name] and row["tag"] == "v3-native-console/" + name + ":ci"
                and re.fullmatch(r"sha256:[a-f0-9]{64}", row["image_id"]), "image identity")
    data = {name: source_file(name) for name in FILES}
    data["kit/glpi-native.compose.yml"] = pinned_compose(data["kit/glpi-native.compose.yml"], [
        (producer.LOCK["glpi-db"], "glpi-db"),
        ("${GLPI_LAB_IMAGE:?explicit tested image required}", "glpi"),
    ])
    data["kit/mattermost-native.compose.yml"] = pinned_compose(data["kit/mattermost-native.compose.yml"], [
        ("postgres:16-alpine", "mattermost-db"),
        ("${MM_LAB_IMAGE:?explicit tested image required}", "mattermost"),
        ("python:3.12-alpine", "mattermost-callback"),
    ])
    # Packaged callback support only; the private runtime binding is not distributed.
    # Preserve the existing read-only relative mounts in Compose.
    manifest = {"classification": "V3_NATIVE_CONSOLE_SUPPORT_ASSEMBLED_ONLY",
                "base_target": producer.BASE, "cold_load_receipt_sha256": expected_digest,
                "image_manifest_sha256": r["manifest_sha256"], "images": r["images"],
                "source_git_blobs": FILES, "files": {k: sha(v) for k,v in sorted(data.items())},
                "requires_private_runtime_binding": True, "requires_preloaded_exact_images": True,
                "native_runtime_qualified": False, "signature_qualified": False,
                "production_authorized": False}
    require(out.parent.resolve() == out.parent and not out.exists() and not out.is_symlink(),
            "new support directory")
    out.mkdir(mode=0o700)
    try:
        for name, raw in sorted(data.items()):
            dest = out / name
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_new(dest, raw)
        write_new(out / "support-manifest.json", canonical(manifest))
    except Exception:
        shutil.rmtree(out)
        raise
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    require(len(sys.argv) == 4, "assemble-native-console-support.py COLD_RECEIPT EXPECTED_SHA NEW_SUPPORT_DIR")
    assemble(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
