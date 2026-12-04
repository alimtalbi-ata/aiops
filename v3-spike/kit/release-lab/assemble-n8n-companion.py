"""Assemble the synthetic intake companion; no service start or workflow import.

Verify the official technical archive and signature separately. Stage a copy, never
append to the original release. This is not the five-application handoff profile.
"""
from importlib import import_module
import json
from pathlib import Path
import shutil
import sys
import tempfile

base_contract = import_module("assemble-glpi-companion")
KIT = Path(__file__).resolve().parents[1]
REPO = KIT.parents[1]
SOURCE_SHA = "d88f37272df4b1ce78294ac8dae19f80641034af"
SOURCES = {
    KIT / "n8n/compose.yml": "d95d506b7f04e055c448b2c7e5acd9f4363fe68c272f09d06d358aa123912869",
    REPO / "integration/n8n/v3/gateway.py": "2bed61fc62a03c4974dac9612d6acf1d05f5e5fdfd0d9c5e6d40b2103c600a1e",
    REPO / "integration/n8n/v3/incident-to-run.json": "73cd405d9c50afaa62dbe894d715e1570b55da20908527f70e4f882603d253b5",
}
IMAGES = {
    "n8n-intake": "python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7",
    "n8n": "n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c",
}
require, read, sha = base_contract.require, base_contract.read, base_contract.sha

def replace_once(text, old, new):
    require(text.count(old) == 1, "unexpected n8n Compose declaration")
    return text.replace(old, new)

def companion_assets():
    raw = []
    for path, digest in SOURCES.items():
        data = read(path)
        require(sha(data) == digest, f"unexpected source asset: {path.name}")
        raw.append(data)
    compose, gateway, workflow = raw
    text = compose.decode("utf-8")
    for marker, service in (
            ("${V3_N8N_GATEWAY_IMAGE:?verified digest required}", "n8n-intake"),
            ("${V3_N8N_IMAGE:?verified digest required}", "n8n")):
        text = replace_once(text, f"    image: {marker}\n",
                            f"    image: {IMAGES[service]}\n    platform: linux/amd64\n    pull_policy: never\n")
    text = replace_once(text, "../../integration/n8n/v3/gateway.py:/lab/gateway.py:ro",
                        "./n8n-companion/gateway.py:/lab/gateway.py:ro")
    return {
        "compose.n8n.yml": text.encode("utf-8"),
        "n8n-companion/gateway.py": gateway,
        "n8n-companion/incident-to-run.json": workflow,
    }

def assemble(base, out):
    require(base.is_dir() and not base.is_symlink(), "expected technical base directory")
    base = base.resolve(strict=True)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "expected new output")
    out = out.resolve()
    require(base != out and base not in out.parents, "output cannot be inside the base")
    base_contract.check_base(base)
    assets = companion_assets()
    manifest = {
        "classification": "V3_N8N_SYNTHETIC_INTAKE_COMPANION_ASSEMBLED_ONLY",
        "source_sha": SOURCE_SHA,
        "technical_base_manifest_sha256": base_contract.BASE_MANIFEST,
        "technical_base_bom_sha256": base_contract.BASE_BOM,
        "technical_base_receiver_run": 47427815921,
        "source_evidence": {"run": 47385062406, "artifact": 15867701130},
        "compose_order": ["compose.yml", "compose.consoles.yml", "compose.n8n.yml"],
        "profiles": ["n8n-lab"],
        "observed_images": IMAGES,
        "files": {name: sha(data) for name, data in assets.items()},
        "requires_preloaded_exact_images": True,
        "workflow_imported": False,
        "runtime_qualified": False,
        "execution_authorized": False,
        "production_authorized": False,
    }
    assets["n8n-companion.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    # Reserve the destination atomically; failed staging cannot alter the base.
    out.mkdir(mode=0o700)
    try:
        # Keep a private root, but allow the unprivileged container to read the
        # bind-mounted synthetic gateway file (contains no credentials).
        with tempfile.TemporaryDirectory(dir=out.parent) as temp:
            clone = Path(temp) / "technical"
            shutil.copytree(base, clone, symlinks=True)
            base_contract.check_base(clone)
            for original in clone.iterdir():
                original.rename(out / original.name)
        for name, data in assets.items():
            dest = out / name
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as file:
                file.write(data)
            dest.chmod(0o644)
    except (OSError, ValueError):
        shutil.rmtree(out)
        raise
    return manifest

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("assemble-n8n-companion.py VERIFIED_TECHNICAL_BUNDLE NEW_STAGING_DIR")
    try:
        print(json.dumps(assemble(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"n8n companion refused: {exc}") from exc
