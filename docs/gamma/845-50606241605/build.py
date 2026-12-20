"""Rebuild the payment presentation using the signed candidate's LAB evidence."""
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
RUN = "RUN-E00A26B303A9E72E"
AFTER = "RUN-5946D1D90A4B532C"
ARCHIVE = "c7f0e153bd45300eae68971742fc4bd4d714991e271cf5000e3d1a94e2e70e97"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def build(path):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ARCHIVE, "archive 17358182218")
    with zipfile.ZipFile(path) as z:
        payment, ui, temporal = (json.loads(z.read(name + ".json")) for name in
                                 ("payment-845", "named-console-capture", "named-temporal-native"))
        for receipt in (payment, ui, temporal):
            require(receipt["source_sha"] == SOURCE and receipt["production_authorized"] is False
                    and receipt["action_receipt_sha256"] == payment["action_receipt_sha256"], "scope")
        for receipt in (payment, ui):
            require(receipt["run_id"] == RUN and receipt["comparison_run_id"] == AFTER, "pair")
        require(payment["job_run"] == "50606241605" and payment["producer_run"] == 50549280079
                and payment["receiver_sha"] == "e195a0d4ee22ee39ae9ba788b5066d01a44ddb7e"
                and payment["verification"] == "RECOVERED" and not payment["learn_qualified"]
                and payment["l4"] == "HOLD", "payment")
        require(ui["result"] == "PASS" and ui["same_origin_write_attempts"] == 0, "browser")
        require(ui["temporal_event_projection_sha256"] == temporal["event_projection_sha256"]
                and ui["temporal_run_id"] == temporal["temporal_run_id"]
                and len(temporal["events"]) == payment["history_events"] == 11, "Temporal")
        m = payment["measurements"]
        values = [str(m[k + "_ms"]).replace(".", ",") for k in ("baseline", "incident", "recovery")]
        slides = [
            ["Examiner le paiement", "Diagnostic → Digital Twin → Preuves",
             "Deux nœuds potentiellement touchés. Quatre références à contrôler. La Policy reste en simulation. Aucun accord IA réel démontré.", "gamma-context"],
            ["Comparer les délais", "Vérification → Comparer les deux Run",
             "Référence, incident, reprise en ms · " + " → ".join(values) +
             ". Mesures HTTP sur cible synthétique après intervention scriptée. La comparaison seule ne prouve pas la causalité.", "gamma-verify"],
            ["Contrôler l’intervention", "Temporal → Historique du workflow",
             "11 événements. Le Worker a exécuté la remise à zéro du délai LAB. Aucune autorisation de production. Learn persistant non qualifié.", "temporal-history"],
        ]
        for slide in slides:
            name = slide[-1] + "-1920x1080.png"
            record, = [c for c in ui["captures"] if c["file"] == name]
            data = (HERE / name).read_bytes()
            require(record["source_sha"] == SOURCE and record["run_id"] == RUN
                    and record["viewport"] == [1920, 1080] and data == z.read(name)
                    and hashlib.sha256(data).hexdigest() == record["sha256"]
                    and struct.unpack(">II", data[16:24]) == (1920, 1080), name)
            slide[-1] = "data:image/png;base64," + base64.b64encode(data).decode()
    template = (HERE.parent / "845-50577120353/index.html").read_text()
    line, = [s for s in template.splitlines() if s.startswith("const slides=")]
    page = template.replace(line, "const slides=" + json.dumps(slides) + ";")
    page = page.replace("Avant redémarrage", "Recette de paiement").replace(
        "50577120353 · RUN-91376C7ED0197A8C", f"50606241605 · {RUN} → {AFTER}")
    require(RUN in page and AFTER in page and "91376C7ED0197A8C" not in page, "footer")
    (HERE / "GAMMA-paiement.html").write_text(page)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
