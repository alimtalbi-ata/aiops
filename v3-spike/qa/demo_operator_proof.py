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

SOURCE="0064c1c18994c774fa27c459525135b81f362a89"
ARCHIVE_SHA="fa60c822fa4d71d2d4c6c9247d4f6e6a133748d308f7f9106a240a5a98284c3e"
ARCHIVE_SIZE=9065537

def inspect_archive(path):
    require(path.stat().st_size==ARCHIVE_SIZE,"archive size mismatch")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream,"sha256").hexdigest()==ARCHIVE_SHA,"archive identity mismatch")
    with ZipFile(path) as z:
        names=z.namelist()
        require(len(names)==len(set(names))==66 and z.testzip() is None,"archive inventory or CRC")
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
        operator={}
        for row in browser["operator_views"]:
            rid,stage=row["run_id"],row["stage"]
            require(stage in ("context","worker-verify","ai-decision"),"unknown operator stage")
            name=row["screenshot"]
            require(re.fullmatch(r"[a-zA-Z0-9_-]+\.png",name) is not None,"invalid operator screenshot")
            member="capacity-oci-browser/"+name
            raw=z.read(member)
            sha=hashlib.sha256(raw).hexdigest()
            require(raw[:16]==b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    and struct.unpack(">II",raw[16:24])==(1600,1000)
                    and sha==row["screenshot_sha256"] and sha not in hashes,"operator screenshot mismatch")
            case=positive[row["incident_type"]]
            require(rid==case["original_run_id"] and row["review_id"]==case["review"]["review_id"]
                    and (rid,stage) not in operator,"operator Run/review mismatch")
            operator[rid,stage]={"member":member,"sha256":sha}
            hashes.add(sha)
        require(len(operator)==9 and len(hashes)==27,"operator inventory")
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
                              ("recurrence",recur["original_run_id"]))} | {stage:operator[rid,stage] for stage in ("context","worker-verify","ai-decision")}})
        return {"classification":"V3_DEMO_OPERATOR_ARCHIVED_PROOF_ONLY","source_sha":SOURCE,
                "archive_sha256":ARCHIVE_SHA,"result":"PASS_ARCHIVED_PROOF_ONLY","route":route,
                "worker_history":proof,"concurrency":concurrency,"dispatch_lifecycle":lifecycle,
                "navigation":navigation,"screenshot_count":len(hashes),"operator_screenshot_count":len(operator),"runtime_executed":False,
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

def html(report):
    from html import escape
    labels={"context":"1 · Contexte et Evidence","ai-decision":"2 · Décision IA",
            "worker-verify":"3 · Worker et Verify","source":"4 · Learn (Run source)",
            "comparison":"5 · Learn (comparaison)","refused":"6 · Escalade / refus",
            "recurrence":"7 · Récidive"}
    names={"CPU_SATURATION":"Saturation CPU","DISK_CAPACITY":"Saturation disque",
           "DB_CONNECTION_SATURATION":"Saturation SQL"}
    parts=['<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
           '<title>AIOps V3 — carnet de démonstration LAB</title>',
           '<style>body{font:16px system-ui;color:#162338;background:#f4f6fa;margin:0}main{max-width:1260px;margin:auto;padding:32px}header,section,figure{background:white;border:1px solid #dce3ee;border-radius:12px;padding:20px;margin:16px 0}nav a{display:inline-block;margin:8px 18px 8px 0;color:#17549a}img{width:100%;height:auto;border:1px solid #dce3ee}figcaption{font-weight:600;margin-bottom:12px}code{overflow-wrap:anywhere}small{color:#536479}h1,h2{margin-top:0}</style>',
           '<main><header><small>GAMMA / AIOPS V3 · PREUVES HISTORIQUES LAB</small><h1>Parcours de démonstration opérateur</h1>',
           '<p>3 familles · 27 captures vérifiées · 3 récupérations · 3 refus · 3 récidives. Les 21 vues sélectionnées ci-dessous forment le parcours narratif ; les six autres vues restent dans le dossier de preuves.</p>',
           '<p><strong>Lecture historique uniquement. Aucune action, nouvelle inférence ou connexion au runtime.</strong> Production DENY · L4 HOLD · causalité non attestée · MTTD/MTTR non mesurés.</p>',
           '<p>Source <code>'+escape(report["source_sha"])+'</code></p><nav>']
    for row in report["route"]:
        parts.append('<a href="#'+escape(row["incident_type"])+'">'+escape(names[row["incident_type"]])+'</a>')
    parts.append('</nav></header>')
    for row in report["route"]:
        parts.append('<section id="'+escape(row["incident_type"])+'"><h2>'+escape(names[row["incident_type"]])+'</h2><p>Run source : <code>'+escape(row["recovered_run"])+'</code> · Revue : <code>'+escape(row["review_id"])+'</code></p>')
        for key,label in labels.items():
            item=row["screenshots"][key]
            parts.append('<figure><figcaption>'+escape(label)+'</figcaption><a href="'+escape(item["member"],quote=True)+'"><img loading="lazy" src="'+escape(item["member"],quote=True)+'" alt="'+escape(label)+'"></a><p><small>SHA-256 <code>'+escape(item["sha256"])+'</code></small></p></figure>')
        parts.append('</section>')
    parts.append('</main></html>')
    return "".join(parts)

def copy_verified_images(archive,output,proof):
    with ZipFile(archive) as z:
        browser=json.loads(z.read("capacity-oci-browser.json"))
        folder=output/"capacity-oci-browser"
        folder.mkdir()
        rows=browser["views"]+browser["recurrence_views"]+browser["operator_views"]
        require(len(rows)==proof["screenshot_count"]==27,"copy inventory")
        for row in rows:
            name=row["screenshot"]
            require(re.fullmatch(r"[a-zA-Z0-9_-]+[.]png",name) is not None,"unsafe copy path")
            raw=z.read("capacity-oci-browser/"+name)
            require(hashlib.sha256(raw).hexdigest()==row["screenshot_sha256"],"copy digest")
            with (folder/name).open("xb") as f:f.write(raw)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    proof=inspect_archive(a.archive)
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/"operator-itinerary.json").write_text(json.dumps(proof,sort_keys=True,indent=2)+"\n")
    (a.output/"operator-itinerary.md").write_text(markdown(proof),encoding="utf-8")
    (a.output/"index.html").write_text(html(proof),encoding="utf-8")
    copy_verified_images(a.archive,a.output,proof)
