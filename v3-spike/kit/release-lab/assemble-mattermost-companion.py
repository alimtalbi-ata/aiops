"""Assemble the isolated real-backend Mattermost LAB companion.

No Docker, credentials, command registration or host relay startup is performed.
The private host relay needs the existing GAMMA Python runtime at deployment.
"""
from importlib import import_module
import json
from pathlib import Path
import shutil
import sys

base_contract = import_module("assemble-glpi-companion")
require, read, sha = base_contract.require, base_contract.read, base_contract.sha
ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "kit/mattermost-native.compose.yml": "28f9ca25c8e1c66a2a9acc2365b0934c8c67d073224fe49c66c15272b210aa53",
    "kit/mattermost-native-callback.py": "4381d5a697178d9060be392b2465bdfdd584c9095b57bb531a3a3d0083878eea",
    "kit/mattermost-native-relay.py": "52af629796740f1624cedab8a6a6f2f3469a27590a493922aa45ba59616fd548",
    "vertical/analyst_critic.py": "9c55c71b26666cdb2eb23709f4bfcc824073642cb2189ffd78269055591a55d6",
    "vertical/copilot_context.py": "6b96ed041fbc1bf51bed414a416069505fa0f6f16334f29ed6c90adef223cf75",
    "vertical/document_retrieval.py": "4aadcb949d0350e55c7cebdf794d8e860168d3e1d6775cb808978ee31fddbe56",
    "vertical/evidence_retrieval.py": "b38d7bf45510e7b5b14705fded23fc6c2083bb12c5d6583a90c2c47e8ad63550",
    "vertical/mattermost_demo.py": "2906f297e88bf34e4f275a5e34fcf4509a4c01946e65c2db2733f02ed96d128b",
}
IMAGES = {
    "db": "postgres@sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d",
    "mattermost": "mattermost/mattermost-team-edition@sha256:35927b9c535a9eb74f0e45385d3fe5d8308b16e0464031f157a834da8af3ee73",
    "callback": "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89",
}

def swap(text, old, new):
    require(text.count(old) == 1, "unexpected Mattermost Compose declaration")
    return text.replace(old, new)

def companion_assets():
    raw = {}
    for name, digest in SOURCES.items():
        data = read(ROOT / name)
        require(sha(data) == digest, f"unexpected source asset: {name}")
        raw[name] = data
    text = raw.pop("kit/mattermost-native.compose.yml").decode()
    for service, marker in (
            ("db", "postgres:16-alpine"),
            ("mattermost", "${MM_LAB_IMAGE:?explicit tested image required}"),
            ("callback", "python:3.12-alpine")):
        text = swap(text, f"    image: {marker}\n",
                    f"    image: {IMAGES[service]}\n    platform: linux/amd64\n    pull_policy: never\n")
    text = swap(text, 'MM_LAB_BACKEND_MODE: ${MM_LAB_BACKEND_MODE:-mock}', 'MM_LAB_BACKEND_MODE: "real"')
    text = swap(text, "./mattermost-native-callback.py:/lab/mattermost-native-callback.py:ro",
                "./kit/mattermost-native-callback.py:/lab/mattermost-native-callback.py:ro")
    text = swap(text, "../vertical:/vertical:ro", "./vertical:/vertical:ro")
    text = swap(text, "      - ${MM_LAB_BINDING_DIR:?required}:/binding:ro\n",
                "      - type: bind\n"
                "        source: ${MM_LAB_BINDING_DIR:?private LAB binding directory required}\n"
                "        target: /binding\n"
                "        read_only: true\n"
                "        bind:\n"
                "          create_host_path: false\n")
    raw["compose.mattermost.yml"] = text.encode("utf-8")
    return raw

def assemble(base, out):
    require(base.is_dir() and not base.is_symlink(), "expected technical base directory")
    base = base.resolve(strict=True)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "expected new output")
    out = out.resolve()
    require(base != out and base not in out.parents, "output cannot be inside the base")
    base_contract.check_base(base)
    assets = companion_assets()
    manifest = {
        "classification": "V3_MATTERMOST_COMPANION_ASSEMBLED_ONLY",
        "source_sha": "2ddc2725aff4c5c15754f1d41a737be111b40aa0",
        "technical_base_manifest_sha256": base_contract.BASE_MANIFEST,
        "technical_base_bom_sha256": base_contract.BASE_BOM,
        "technical_base_receiver_run": 47427815921,
        "image_evidence": {"run": 47406041559, "artifact": 15879592774},
        "images": IMAGES,
        "files": {name: sha(data) for name, data in assets.items()},
        "requires_preloaded_exact_images": True,
        "private_binding_required": True,
        "host_relay_requires_gamma_python_runtime": True,
        "mock_backend_permitted": False,
        "runtime_qualified": False,
        "production_authorized": False,
    }
    assets["mattermost-companion.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    out.mkdir(mode=0o700)
    try:
        for name, data in assets.items():
            dest = out / name
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as file:
                file.write(data)
            dest.chmod(0o644)
    except OSError:
        shutil.rmtree(out)
        raise
    return manifest

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("assemble-mattermost-companion.py VERIFIED_TECHNICAL_BUNDLE NEW_COMPANION_DIR")
    try:
        print(json.dumps(assemble(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Mattermost companion refused: {exc}") from exc
