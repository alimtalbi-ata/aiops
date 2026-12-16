"""Produce a truthful, Run-bound operator shot list from verified E34 captures.

Never invent AI actions, remediation, voiceover claims or screenshots. This is
presentation metadata only, not a new proof of successful remediation.
"""
import argparse
import json
from pathlib import Path
from e34_demo_run_link import validate


def shotlist(s3, gamma, manifest, screenshot_root):
    receipt = validate(s3, gamma, manifest, screenshot_root)
    run_id = receipt["run_id"]
    captions = {
        "BASELINE": "Situation avant l'incident",
        "FAULT": "Incident observé",
        "REFRESH": "Nouvelle mesure après l'incident",
    }
    evidence = [{"role": role, "evidence_id": manifest["evidence"][role],
                 "caption": captions[role]} for role in ("BASELINE", "FAULT", "REFRESH")]
    return {
        "schema": "E34_VERIFIED_SHOTLIST_V1",
        "result": "LINKED",
        "run_id": run_id,
        "source_sha": manifest["source_sha"],
        "operational_decision": "DENY",
        "production_authorized": False,
        "evidence": evidence,
        "screens": [{"file": item["file"], "sha256": item["sha256"],
                     "run_id": run_id} for item in manifest["captures"]],
        "narration_constraints": {
            "human_approval_required_for_denied_action": True,
            "automatic_remediation_proven": False,
            "root_cause_proven": False,
            "learning_proven": False,
            "note": "Do not claim diagnosis, remediation, verification or learning without separate Run-bound receipts.",
        },
    }


def narration_text(result):
    """Narration grounded only in the three validated observation receipts."""
    run = result["run_id"]
    return ("Incident NovaShop " + run + ".\\n"
            "Première mesure : situation de référence enregistrée.\\n"
            "Deuxième mesure : observation de l\u0027incident enregistrée.\\n"
            "Troisième mesure : nouvelle observation enregistrée.\\n"
            "La décision enregistrée est un refus d\u0027action. "
            "Aucune réparation automatique, cause racine ni capitalisation "
            "n\u0027est attestée par ces seules observations.\\n")


def main():
    parser = argparse.ArgumentParser()
    for name in ("s3", "gamma", "manifest", "screenshots", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--narration", type=Path, help="optional truthful French narration; exclusive creation")
    args = parser.parse_args()
    s3 = json.loads(args.s3.read_text(encoding="utf-8"))
    gamma = json.loads(args.gamma.read_text(encoding="utf-8"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    output = shotlist(s3, gamma, manifest, args.screenshots)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")
    if args.narration:
        with args.narration.open("x", encoding="utf-8") as file:
            file.write(narration_text(output))
    print(json.dumps({"result": "LINKED", "run_id": output["run_id"],
                      "screens": len(output["screens"])}, sort_keys=True))


if __name__ == "__main__":
    main()
