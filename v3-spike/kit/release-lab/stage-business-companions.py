"""Stage the three Compose projects for one disposable AIOPS LAB.

No command starts a service, creates credentials, imports workflows or registers
ChatOps. The technical input must have been verified against the signed archive.
"""
from importlib import import_module
import json
from pathlib import Path
import re
import shutil
import sys

glpi = import_module("assemble-glpi-companion")
n8n = import_module("assemble-n8n-companion")
mattermost = import_module("assemble-mattermost-companion")
require, read, sha = glpi.require, glpi.read, glpi.sha

def stage(base, out, lab):
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", lab) is not None, "invalid LAB identifier")
    require(base.is_dir() and not base.is_symlink(), "expected technical base directory")
    base = base.resolve(strict=True)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir(), "expected new staging directory")
    out = out.resolve()
    require(base != out and base not in out.parents, "output cannot be inside the base")
    glpi.check_base(base)
    out.mkdir(mode=0o700)
    try:
        g = glpi.assemble(base, out / "glpi")
        n = n8n.assemble(base, out / "technical")
        m = mattermost.assemble(base, out / "mattermost")
        glpi.check_base(base)
        projects = {
            "technical": {
                "project_name": f"aiops-{lab}-technical",
                "dir": "technical",
                "compose": n["compose_order"],
                "profiles": n["profiles"],
                "requires_external_env": ["V3_DB_PASSWORD", "V3_LAB_TOKEN", "V3_GRAFANA_PASSWORD",
                                          "V3_N8N_INTAKE_TOKEN", "V3_N8N_ENCRYPTION_KEY"],
            },
            "glpi": {
                "project_name": f"aiops-{lab}-glpi",
                "dir": "glpi",
                "compose": ["compose.glpi.yml"],
                "profiles": [],
                "requires_external_env": ["GLPI_LAB_DB_PASSWORD", "GLPI_LAB_ROOT_PASSWORD", "GLPI_LAB_PORT"],
            },
            "mattermost": {
                "project_name": f"aiops-{lab}-mattermost",
                "dir": "mattermost",
                "compose": ["compose.mattermost.yml"],
                "profiles": [],
                "requires_external_env": ["MM_DB_PASSWORD", "MM_LAB_PORT", "MM_LAB_BINDING_DIR"],
            },
        }
        receipt = {
            "classification": "V3_OCI_BUSINESS_COMPANIONS_STAGED_ONLY",
            "source_technical_receiver_run": 47427815921,
            "source_technical_manifest_sha256": glpi.BASE_MANIFEST,
            "projects": projects,
            "companions": {
                "glpi": {"classification": g["classification"], "images": g["images"]},
                "n8n": {"classification": n["classification"], "images": n["observed_images"]},
                "mattermost": {"classification": m["classification"], "images": m["images"]},
            },
            "files": {p.relative_to(out).as_posix(): sha(read(p))
                      for p in sorted(out.rglob("*")) if p.is_file()},
            "requires_preloaded_exact_images": True,
            "private_host_relay_required": True,
            "runtime_qualified": False,
            "production_authorized": False,
        }
        with (out / "business-stage.json").open("x", encoding="utf-8") as file:
            file.write(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    except (OSError, ValueError):
        shutil.rmtree(out)
        raise
    return receipt

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("stage-business-companions.py VERIFIED_TECHNICAL_BUNDLE NEW_STAGE_DIR LAB_ID")
    try:
        print(json.dumps(stage(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), sort_keys=True))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Business companions refused: {exc}") from exc
