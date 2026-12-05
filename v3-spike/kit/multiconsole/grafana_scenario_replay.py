"""Generate a Grafana replay dashboard from a pinned, verified AIOPS LAB archive.

No network, no runtime query, no new incident. This is not a live dashboard.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import zipfile

ARCHIVE = "b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5"
SOURCE = "c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d"
LINK = "https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752"
SCENARIOS = (
    ("RUN-F03281064118977D", "VCENTER_API_DOWN", "RECOVERED", "vCenter indisponible", "proxy HTTP local"),
    ("RUN-681C32A54C6ECEB4", "NAS_PROTOCOL_UNAVAILABLE", "NOT_RECOVERED", "Partage NAS inaccessible", "lecture de partage simulée"),
)
PHASES = (("baseline", "Référence"), ("incident", "Incident"), ("after", "Après l’action de test"))


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(obj):
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(s.encode()).hexdigest()


def read_cases(path):
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == ARCHIVE, "archive historique différente")
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None, "CRC invalide")
        worker = json.loads(z.read("enterprise-runtime/enterprise-worker-report.json"))
        gamma = json.loads(z.read("enterprise-runtime/enterprise-gamma-installed-readback.json"))
    for d in (worker, gamma):
        need(d["source_sha"] == SOURCE and d["production_authorized"] is False, "périmètre étranger")
    by_run = {row["run_id"]: row for row in worker["cases"]}
    by_gamma = {row["run_id"]: row for row in gamma["cases"]}
    need(len(by_run) == len(worker["cases"]) and len(by_gamma) == len(gamma["cases"]), "Run dupliqué")
    for run, family, verdict, title, probe in SCENARIOS:
        row, display = by_run[run], by_gamma[run]
        c = row["comparison"]
        verify = row["verify"]
        v = verify["record"]["verification"]
        need(row["result"] == "PASS" and
             v["incident_type"] == row["incident_type"] == family and
             v["run_id"] == c["original_run_id"] == display["run_id"] == run and
             v["incident_id"] == c["original_incident_id"] and
             c["component_verdict"] == v["component_verdict"] == display["verdict"] == verdict,
             "Run, incident ou verdict incohérent")
        need(digest(verify["record"]) == verify["receipt_sha256"] == c["verify_record_sha256"], "reçu Verify")
        need(digest(row["action"]) == v["action_receipt_sha256"] == c["action_receipt_sha256"]
             and row["action"]["status"] == "FIXTURE_ACTION_COMPLETED", "reçu action")
        need(c["historical_only"] is True and v["causality_established"] is False and
             all(x["production_authorized"] is False and x["operational_decision"] == "DENY"
                 for x in (c, v, row["action"])), "qualification hors LAB")
        learn = row["learn"]["state"]
        need((learn, display["learn_count"]) == (("REFERENCES_ONLY", 1) if verdict == "RECOVERED"
                                               else ("NO_LOCAL_REFERENCE", 0)), "divergence Learn")
        counts = []
        last = None
        for key, label in PHASES:
            batch = v["measurements"][key]
            ts = datetime.fromisoformat(batch["observed_at"].replace("Z", "+00:00"))
            seq = [sample["status"] for sample in batch["samples"]]
            need(ts.utcoffset() is not None and (last is None or ts > last), "ordre des mesures")
            need(len(seq) == 5 and set(seq) <= {"SUCCESS", "UNAVAILABLE"}, "échantillons non comparables")
            counts.append((label, ts.strftime("%H:%M:%S") + " UTC", seq.count("SUCCESS"), len(seq)))
            last = ts
        need([n for _, _, n, _ in counts] == [5, 0, 5 if verdict == "RECOVERED" else 0], "mesure et verdict")
        yield dict(run=run, incident=v["incident_id"], comparison=c["comparison_run_id"], family=family,
                   verdict=verdict, title=title, probe=probe, counts=counts, learn=learn,
                   verify_sha=verify["receipt_sha256"], gamma_sha=display["dossier_sha256"],
                   action=row["action"]["status"])


def panel(pid, x, y, w, h, title, body):
    return {"id": pid, "title": title, "type": "text",
            "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "options": {"mode": "markdown", "content": body}}


def dashboard(rows):
    panels = [panel(1, 0, 0, 24, 4, "Relecture de preuves • 4 décembre 2026",
                    "**LAB historique, pas de télémétrie live.** Mesures Verify d'origine sur des proxies "
                    "synthétiques, alignées sur les mêmes Runs et verdicts que GAMMA. "
                    "Le tableau de bord Prometheus de santé globale reste séparé.")]
    for i, row in enumerate(rows):
        verdict = "RÉCUPÉRÉ" if row["verdict"] == "RECOVERED" else "NON RÉCUPÉRÉ"
        learn = "Référence historique uniquement" if row["learn"] == "REFERENCES_ONLY" else "Aucune référence"
        lines = [f"**{verdict}** · `{row['run']}`", f"Incident : `{row['incident']}`  ",
                 f"Sonde : {row['probe']}.", "",
                 "| Mesure Verify | Heure | Succès |", "| --- | --- | ---: |"]
        lines += [f"| {label} | {time} | **{n}/{total}** |" for label, time, n, total in row["counts"]]
        lines += ["", f"**Learn :** {learn}.",
                  f"**Action :** `{row['action']}`, sans preuve de causalité.",
                  "**Décision hors LAB :** DENY.", f"Run de comparaison : `{row['comparison']}`.",
                  f"Reçus Verify / GAMMA : `{row['verify_sha'][:12]}` / `{row['gamma_sha'][:12]}`."]
        panels.append(panel(i + 2, i * 12, 4, 12, 17, row["title"], "\n".join(lines)))
    panels.append(panel(4, 0, 21, 24, 4, "Comment décider",
        "Une action de test terminée n’est pas une preuve de rétablissement. "
        "Sur NAS, maintenir l’incident ouvert : la sonde reste en échec. "
        f"[Archive GitHub vérifiée]({LINK}) · source `{SOURCE[:8]}`."))
    return {"id": None, "uid": "aiops-v3-scenarios-lab-replay", "schemaVersion": 39, "version": 1,
            "title": "AIOPS V3 LAB — Relecture de deux scénarios", "timezone": "utc", "editable": False,
            "timepicker": {"hidden": True}, "refresh": "", "tags": ["aiops", "lab", "historical-replay"],
            "description": "Relecture statique des reçus Verify et GAMMA d'une campagne LAB historique. Aucune valeur Prometheus en direct.",
            "panels": panels}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    opt = cli.parse_args()
    print(json.dumps(dashboard(list(read_cases(opt.archive))), ensure_ascii=False, indent=2))
