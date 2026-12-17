"""Produce a truthful, Run-bound operator shot list from verified E34 captures.

Never invent AI actions, remediation, voiceover claims or screenshots. This is
presentation metadata only, not a new proof of successful remediation.
"""
import argparse
import json
from pathlib import Path
from e34_demo_run_link import require, validate


def shotlist(s3, gamma, manifest, screenshot_root):
    receipt = validate(s3, gamma, manifest, screenshot_root)
    run_id = receipt["run_id"]
    captions = {
        "BASELINE": "Situation avant l'incident",
        "FAULT": "Incident observé",
        "REFRESH": "Nouvelle observation du service",
    }
    evidence = [{"role": role, "evidence_id": manifest["evidence"][role],
                 "caption": captions[role]} for role in ("BASELINE", "FAULT", "REFRESH")]
    result = {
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
            "human_approval_proven": False,
            "automatic_remediation_proven": False,
            "root_cause_proven": False,
            "learning_proven": False,
            "note": "Do not claim diagnosis, remediation, verification or learning without separate Run-bound receipts.",
        },
    }

    if s3.get("classification") == "E34_INDEPENDENT_SAMPLE_LAB":
        fault = s3["snapshot"]["observations"]["FAULT"]
        require(s3.get("action_owner") == "LAB_TEST_CLEANUP"
                and fault["s3"]["scenario_id"] == "NOVASHOP_S3_DOWN"
                and fault["s3"]["triggered"] is True, "unexpected S3 scenario or cleanup owner")
        timeline = {}
        for phase, rows, status in (("before", s3["before"], 200),
                                    ("fault", fault["media"], 503), ("after", s3["after"], 200)):
            require(isinstance(rows, list) and len(rows) == 3
                    and all(type(row.get("status")) is int and row["status"] == status for row in rows),
                    "unexpected media response during " + phase)
            timeline[phase] = [row["status"] for row in rows]
        result["media_http"] = timeline
    return result


def narration_text(result):
    """Narration grounded only in the three validated observation receipts."""
    run = result["run_id"]
    if "media_http" in result:
        return (f"Incident NovaShop {run}.\n"
                "Avant la panne, les trois médias répondent en HTTP 200.\n"
                "Pendant la panne S3, les trois requêtes échouent en HTTP 503.\n"
                "Une nouvelle observation est enregistrée. La décision reste un refus d’action.\n"
                "Le test LAB remet le service en route. Les trois médias répondent à nouveau "
                "en HTTP 200. Aucune réparation automatique par AIOps n’est attestée.\n")
    return ("Incident NovaShop " + run + ".\n"
            "Première mesure : situation de référence enregistrée.\n"
            "Deuxième mesure : observation de l\u0027incident enregistrée.\n"
            "Troisième mesure : nouvelle observation enregistrée.\n"
            "La décision enregistrée est un refus d\u0027action. "
            "Aucune réparation automatique, cause racine ni capitalisation "
            "n\u0027est attestée par ces seules observations.\n")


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
