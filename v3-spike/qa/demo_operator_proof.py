"""Build a read-only operator itinerary from exact archived OCI evidence.

Not a live demonstration, not a launch command, and not a new autonomy engine.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile
from audit_worker_history import audit, audit_dispatch_checkpoints, verify_concurrent_report, require, digest
from capacity_navigation_contract import FAMILIES, validate_navigation
from capacity_oci_browser import expected_catalogs

SOURCE="869700a524c342e593a4e074d8c3a289fa20d5fc"
ARCHIVE_SHA="d955090f119296e3dd4a3b252c39d1de075cfdb0f85356c50e4a527af398aeca"
ARCHIVE_SIZE=6907429

def inspect_archive(path):
    require(path.stat().st_size==ARCHIVE_SIZE,"archive size mismatch")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream,"sha256").hexdigest()==ARCHIVE_SHA,"archive identity mismatch")
    with ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names))==57 and z.testzip() is None,"archive inventory or CRC")
        report=json.loads(z.read("capacity-oci-real-ai.json"))
        readback=json.loads(z.read("capacity-oci-real-ai-readback.json"))
        browser=json.loads(z.read("capacity-oci-browser.json"))
        proof=audit(report,readback,SOURCE,strict=True,strict_detection=True)
        concurrency=verify_concurrent_report(report,readback)
        lifecycle=audit_dispatch_checkpoints(report,readback)
        navigation=validate_navigation(report,browser,strict=True)
        catalogs=expected_catalogs(report,readback,SOURCE)
        require(browser["target"]=="INSTALLED_OCI_GAMMA" and browser["result"]=="PASS"
                and browser["read_only_network"] is True and browser["positive_views"]==6
                and browser["negative_views"]==9 and len(browser["views"])==15
                and len(browser["recurrence_views"])==3,"incomplete browser proof")
        screenshots={}
        hashes=set()
        for row in browser["views"]+browser["recurrence_views"]:
            name=row["screenshot"]
            require(re.fullmatch(r"[a-zA-Z0-9_-]+\.png",name) is not None,"invalid screenshot name")
            member="capacity-oci-browser/"+name
            raw=z.read(member)
            sha=hashlib.sha256(raw).hexdigest()
            require(raw[:16]==b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    and struct.unpack(">II",raw[16:24])==(1600,1000)
                    and sha==row["screenshot_sha256"] and sha not in hashes,"screenshot mismatch")
            require(row["run_id"] not in screenshots,"duplicate browser Run")
            screenshots[row["run_id"]]={"member":member,"sha256":sha}
            hashes.add(sha)
        require(set(catalogs)=={r["run_id"] for r in browser["views"]},"browser inventory mismatch")
        for row in browser["views"]:
            require(type(row["learned_reference_present"]) is bool
                    and row["learned_reference_present"] is bool(catalogs[row["run_id"]]["cases"]),
                    "browser Learn state mismatch")
        positive={c["incident_type"]:c for c in report["cases"]}
        negative={c["incident_type"]:c for c in report["negative_cases"]}
        recurrence={c["incident_type"]:c for c in report["recurrences"]}
        require(set(positive)==set(negative)==set(recurrence)==set(FAMILIES),"family inventory")
        route=[]
        for kind in FAMILIES:
            good,bad,recur=positive[kind],negative[kind],recurrence[kind]
            rid=good["original_run_id"]
            compare=good["comparison_run_id"]
            case=good["learn"]["record"]
            require(compare==case["comparison_run_id"] and rid!=compare,"comparison identity")
            require(bad["status"]=="ESCALATED" and bad["worker_submissions"]==bad["action_attempts"]==0,
                    "negative case not refused")
            require(recur["worker_submissions"]==recur["action_attempts"]==0
                    and recur["workflow_readback"]=="NOT_FOUND","recurrence submitted action")
            route.append({"incident_type":kind,"recovered_run":rid,"comparison_run":compare,
                          "review_id":good["review"]["review_id"],"review_run_ids":good["review"]["run_ids"],
                          "worker_workflow_id":good["temporal"]["workflow_id"],"worker_receipt_sha256":good["receipt_sha256"],
                          "verify_sha256":digest(good["verification"]),"learn_case_id":case["case_id"],
                          "refused_run":bad["original_run_id"],"refused_review_id":bad["review"]["review_id"],
                          "recurrence_run":recur["original_run_id"],"recurrence_review_id":recur["review"]["review_id"],
                          "screenshots":{label:screenshots[value] for label,value in (
                              ("source",rid),("comparison",compare),("refused",bad["original_run_id"]),
                              ("recurrence",recur["original_run_id"]))}})
        return {"classification":"V3_DEMO_OPERATOR_ARCHIVED_PROOF_ONLY","source_sha":SOURCE,
                "archive_sha256":ARCHIVE_SHA,"result":"PASS_ARCHIVED_PROOF_ONLY","route":route,
                "worker_history":proof,"concurrency":concurrency,"dispatch_lifecycle":lifecycle,
                "navigation":navigation,"screenshot_count":len(hashes),"runtime_executed":False,
                "browser_triggered_action_qualified":False,"production_authorized":False,"l4_ready":False}

def markdown(report):
    lines=["# AIOps V3 — carnet opérateur (preuves historiques LAB)","",
           "Ces identifiants sont ceux de la campagne archivée, pas ceux d'une nouvelle installation.",
           "Ne jamais les injecter dans un autre runtime. Le lancement de la campagne depuis GAMMA n'est pas qualifié.",
           "", "Source : "+report["source_sha"],""]
    for row in report["route"]:
        lines += ["## "+row["incident_type"],"",
          "1. Catalogue persisté : ouvrir "+row["recovered_run"]+" ; consulter contexte, Twin et Evidence.",
          "2. Télémétrie IA : renseigner la portée "+", ".join(row["review_run_ids"])+" ; lire la décision "+row["review_id"]+".",
          "3. Revenir au Run source ; lire la progression autonome persistée, le reçu Worker et Verify.",
          "4. Comparaison : ouvrir "+row["comparison_run"]+" ; consulter Learn "+row["learn_case_id"]+".",
          "5. Refus : ouvrir "+row["refused_run"]+" ; aucun Worker ni Learn attendu.",
          "6. Récidive : lire la décision "+row["recurrence_review_id"]+" pour "+row["recurrence_run"]+
          " ; référence Learn historique, aucune nouvelle soumission.",
          "7. Revenir au Run source ; contrôler la stabilité de la référence et des identités.",
          "", "Historique Temporal : "+row["worker_workflow_id"],"Reçu Worker SHA-256 : "+row["worker_receipt_sha256"],""]
        lines += ["- "+label+" : "+item["member"]+" — SHA-256 "+item["sha256"]
                  for label,item in row["screenshots"].items()]
        lines.append("")
    lines += ["## Limites","",
              "Relecture de preuves uniquement. Aucune action, nouvelle inférence ou exécution runtime.",
              "Pas de preuve d'identité indépendante du Worker ni de causalité.",
              "MTTD/MTTR non mesurés. Production DENY. L4 HOLD.",""]
    return "\n".join(lines)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    proof=inspect_archive(a.archive)
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/"operator-itinerary.json").write_text(json.dumps(proof,sort_keys=True,indent=2)+"\n")
    (a.output/"operator-itinerary.md").write_text(markdown(proof))
