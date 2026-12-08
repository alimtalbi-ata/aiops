"""Assemble the synthetic intake companion; no service start or workflow import.

Verify the Enterprise archive and signature separately; supply independent pins.
Stage a copy, never append to the original release. The resulting copy is NOT a
signed distribution: the original manifest covers only the original files.
"""
import hashlib
import re
import json
from pathlib import Path
import shutil
import sys
import tempfile

KIT = Path(__file__).resolve().parents[1]
REPO = KIT.parents[1]
SOURCE_SHA = "eb5ec2b349ae451f3036e96611d946a3363d806f"
SOURCES = {
    KIT / "n8n/compose.yml": "d95d506b7f04e055c448b2c7e5acd9f4363fe68c272f09d06d358aa123912869",
    REPO / "integration/n8n/v3/gateway.py": "2bed61fc62a03c4974dac9612d6acf1d05f5e5fdfd0d9c5e6d40b2103c600a1e",
    REPO / "integration/n8n/v3/incident-to-run.json": "73cd405d9c50afaa62dbe894d715e1570b55da20908527f70e4f882603d253b5",
}
IMAGES = {
    "n8n-intake": "python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7",
    "n8n": "n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c",
}
def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16*1024*1024,
            "bounded regular support file required")
    return path.read_bytes()

def check_base(base, source, manifest_sha, bom_sha):
    from oci_transport import read_bom
    require(re.fullmatch(r"[a-f0-9]{40}",source) is not None
            and all(re.fullmatch(r"sha256:[a-f0-9]{64}",x) for x in (manifest_sha,bom_sha)),
            "independently verified base pins required")
    path=base/"console-distribution-manifest.json"
    raw=read(path)
    require("sha256:"+sha(raw)==manifest_sha,"foreign support manifest")
    manifest=json.loads(raw)
    require(manifest["classification"]=="V3_ENTERPRISE_CONSOLE_BUNDLE_CONTENT"
            and manifest["source_sha"]==source and manifest["production_authorized"] is False,
            "foreign Enterprise base")
    actual={}
    for p in base.rglob("*"):
        require(not p.is_symlink(),"symlink in base")
        if not p.is_dir() and p!=path:
            actual[p.relative_to(base).as_posix()]=sha(read(p))
    require(actual==manifest["files"],"support file closure mismatch")
    raw=read(base/"enterprise-console-bom.json")
    require("sha256:"+sha(raw)==bom_sha,"foreign Enterprise BOM")
    bom=read_bom(raw)
    require(bom["source_sha"]==source
            and bom["classification"]=="DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM"
            and len(bom["images"])==17 and not set(IMAGES)&set(bom["images"]),
            "expected original seventeen-image Enterprise BOM")
    return actual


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

def assemble(base, out, *, base_source, manifest_sha, bom_sha):
    require(base.is_dir() and not base.is_symlink(), "expected Enterprise base directory")
    base = base.resolve(strict=True)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "expected new output")
    out = out.resolve()
    require(base != out and base not in out.parents, "output cannot be inside the base")
    original=check_base(base,base_source,manifest_sha,bom_sha)
    assets = companion_assets()
    require(not (set(assets)|{"n8n-companion.json"}) & set(original),"companion collision")
    require(not (base/"n8n-companion").exists(),"companion directory collision")
    manifest = {
        "classification": "V3_N8N_SYNTHETIC_INTAKE_COMPANION_ASSEMBLED_ONLY",
        "source_sha": SOURCE_SHA,
        "base_source_sha":base_source,
        "base_manifest_sha256":manifest_sha,
        "base_bom_sha256":bom_sha,
        "source_evidence":{"run":48109241081,"artifact":16189067611,"sha256":"934c763d6b6c950f63ccf754bcee516808b080be6b727679cb0e00db6d0d20e6"},
        "base_signature_verified_by_assembler":False,
        "companion_signed":False,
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
            require(check_base(clone,base_source,manifest_sha,bom_sha)==original,"copied base changed")
            for entry in clone.iterdir():
                entry.rename(out / entry.name)
        for name, data in assets.items():
            dest = out / name
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as file:
                file.write(data)
            dest.chmod(0o644)
        require(check_base(base,base_source,manifest_sha,bom_sha)==original,"original base changed")
    except (OSError, ValueError, KeyError, TypeError):
        shutil.rmtree(out)
        raise
    return manifest

if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("assemble-n8n-companion.py VERIFIED_ENTERPRISE_BUNDLE NEW_STAGING_DIR BASE_SOURCE BASE_MANIFEST_SHA256 BASE_BOM_SHA256")
    try:
        print(json.dumps(assemble(Path(sys.argv[1]), Path(sys.argv[2]), base_source=sys.argv[3], manifest_sha=sys.argv[4], bom_sha=sys.argv[5]), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"n8n companion refused: {exc}") from exc
