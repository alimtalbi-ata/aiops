"""Verify the frozen E17 receipts, then reuse the existing offline GAMMA viewer."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
RECEIVER = "94651868136448a1106e634d03ca03a2c5254b43"
RUN = "RUN-636A6156A9694FCB"
OTHER = "RUN-B635AD8C9FB0D5F6"
RECEIPTS = "cb655ad418500b85c58e18ae6aeab886349f08968735f4a38137993038fad0f2"
CAPTURES = "ddcaafeb61e5de1d54ef39de07e7f1a5e9ac4b5ce59fbfcb81c6a712ed678053"
FILES = ["gamma-context-1920x1080.png","gamma-verify-1920x1080.png","temporal-history-1920x1080.png","gamma-verify-1440x900.png"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(receipts, captures, folder=HERE):
    check(sha256(receipts.read_bytes()).hexdigest() == RECEIPTS, "receipt ZIP")
    check(sha256(captures.read_bytes()).hexdigest() == CAPTURES, "capture ZIP")
    with zipfile.ZipFile(receipts) as records, zipfile.ZipFile(captures) as photos:
        def raw(name):
            return records.read("tmp/aiops-v3-rootless-ci/" + name + ".json")

        for name in ("named-console-capture", "named-signed-console-result"):
            check(raw(name) == photos.read(name + ".json"), "crossed archive")
        ui = json.loads(raw("named-console-capture"))
        final = json.loads(raw("named-current-multiconsole-result"))
        check(final["consoles"] == ["gamma", "temporal-ui", "prometheus", "grafana", "glpi", "n8n"]
              and final["verification"] == "RECOVERED" and final["learn_qualified"] is False,
              "multiconsole scope")
        for name in ("cold-functional", "console-result", "observability-result", "business-consoles"):
            item = json.loads(raw("named-signed-" + name))
            check(item["receiver_sha"] == final["receiver_sha"] == RECEIVER
                  and item["receiver_daemon"] == final["receiver_daemon"]
                  and item["bom_sha256"] == final["bom_sha256"]
                  and item["source_sha"] == final["source_sha"] == ui["source_sha"] == SOURCE
                  and item["producer_run"] == final["producer_run"] == 50549280079
                  and item["run_id"] == final["run_id"] == ui["run_id"] == RUN
                  and item["production_authorized"] is final["production_authorized"] is ui["production_authorized"] is False
                  and item["result"] == final["result"] == ui["result"] == "PASS", name)
            if name == "business-consoles":
                check(item["ticket_id"] == 1 and item["native_n8n_reads"] == 1, "handoff")
            if name == "console-result":
                check(item["captures"] == final["capture_metadata"] == ui["captures"], "metadata")
        check(ui["comparison_run_id"] == OTHER and ui["same_origin_write_attempts"] == 0
              and ui["temporal_run_id"] == "01a293fb-b7a2-74c4-b89d-5e3e81b3ee16"
              and ui["named_operator_browser_qualified"] is False, "browser")
        images = []
        for name in FILES:
            meta, = [c for c in ui["captures"] if c["file"] == name]
            data = (folder / name).read_bytes()
            size = [1440, 900] if "1440x900" in name else [1920, 1080]
            check(meta["run_id"] == RUN and meta["source_sha"] == SOURCE
                  and data == photos.read(name) and sha256(data).hexdigest() == meta["sha256"]
                  and list(struct.unpack(">II", data[16:24])) == meta["viewport"] == size, name)
            images.append("data:image/png;base64," + base64.b64encode(data).decode())
        return images


def build(images):
    # Captions transcribed from this exact set of screenshots. Never import payment-845.json.
    slides = [
        ["Qualifier l’impact", "Diagnostic → Digital Twin → Preuves",
         "Quatre preuves, deux nœuds potentiellement touchés. Les règles confirment le symptôme. Cause inconnue, Policy DENY. Aucun avis de modèle lié au dossier.", images[0]],
        ["Vérifier la reprise", "Outils techniques du LAB → Measured E17 recovery",
         "Référence 10,582 ms. Incident 121,036 ms. Reprise 10,594 ms. Le délai a baissé de 91,2 % sur la cible synthétique. La mesure seule ne prouve pas la cause.", images[1]],
        ["Relire l’activité", "Temporal → Event History",
         "11 événements et une activité terminée. Les reçus associés confirment six consoles, dont GLPI (ticket 1) et n8n (une lecture). Learn persistant reste à qualifier.", images[2]],
    ]
    text = (HERE.parent / "845-50577120353/index.html").read_text()
    old, = [line for line in text.splitlines() if line.startswith("const slides=")]
    text = text.replace(old, "const slides=" + json.dumps(slides) + ";")
    text = text.replace("50577120353 · RUN-91376C7ED0197A8C", f"50640330916 · {RUN} → {OTHER}")
    text = text.replace("Paiement lent", "Lenteur HTTP · Six consoles")
    text = text.replace("1920 × 1080 · Avant redémarrage", '<span id="format">1920 × 1080</span>')
    text = text.replace("<nav ", '<button id="alternate" hidden>Voir en 1440 × 900</button><nav ')
    text = text.replace("let current=0;", "const compact=" + json.dumps(images[3]) + ";" + """
let current=0;
function format(small){
 const toggle=el('alternate');
 toggle.hidden=current!==1;
 toggle.textContent=small?'Revenir en 1920 × 1080':'Voir en 1440 × 900';
 el('format').textContent=small?'1440 × 900':'1920 × 1080';
 el('shot').src=small?compact:slides[current][3];
 frame.style.setProperty('--original',small?'1440px':'1920px');
}
el('alternate').onclick=()=>format(el('shot').src!==compact);
""")
    text = text.replace("el('shot').src=src;", "format(false);")
    text = text.replace(".zoom img{width:1920px", ".zoom img{margin:auto;width:var(--original)")
    check(OTHER in text and "91376C7ED0197A8C" not in text and "format(false)" in text, "template drift")
    (HERE / "GAMMA-six-consoles.html").write_text(text)


if __name__ == "__main__":
    build(verify(Path(sys.argv[1]), Path(sys.argv[2])))
