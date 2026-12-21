"""Verify the frozen E17 receipts, then reuse the existing offline GAMMA viewer."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = "7b3b9c0b1d9d72a3209e8c60ccc960030e2e4c94"
RECEIVER = "94587778dbae3e2b3cf088bc2607ee0281f60030"
RUN = "RUN-21CCEB0A51E95EA3"
OTHER = "RUN-C464880C2E2A9051"
RECEIPTS = "1749a2cac58e874521080bb63f34bc79d9fbf18aac28bbb84698d0f6c234d150"
CAPTURES = "267ea2bb5220f78af423b56d118a6999784400e1a7dd4e59c82a7f69f8ed69d5"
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
        installed = json.loads(raw("named-installed-result"))
        final = json.loads(raw("named-signed-cold-functional"))
        signed = json.loads(raw("named-signed-console-result"))
        check(installed["learn_qualified"] is installed["browser_qualified"] is False
              and installed["verification"] == final["verification"] == "RECOVERED"
              and final["product_build"] is False, "installed scope")
        for item in (installed, final, signed, ui):
            check(item["source_sha"] == SOURCE and item["run_id"] == RUN
                  and item["production_authorized"] is False and item["result"] == "PASS", "identity")
        check(final["receiver_sha"] == signed["receiver_sha"] == RECEIVER
              and final["receiver_daemon"] == signed["receiver_daemon"]
              and final["bom_sha256"] == signed["bom_sha256"]
              and final["producer_run"] == signed["producer_run"] == 50677159799
              and signed["captures"] == ui["captures"] and len(ui["captures"]) == 4
              and ui["action_receipt_sha256"] == "55d8e8f26a70a9ebd7b1f04370cd811bffa49af510b6f227cd79c3b1b4af9357"
              and all(ui["console_results"][k]["result"] == "PASS" for k in ("gamma","temporal")),
              "signed two-console receipt")
        check(ui["comparison_run_id"] == OTHER and ui["same_origin_write_attempts"] == 0
              and ui["temporal_run_id"] == "01a295e7-fd07-7c44-a6ed-981295d0cdc9"
              and ui["named_operator_browser_qualified"] is False, "browser")
        images = []
        for name in FILES:
            meta, = [c for c in ui["captures"] if c["file"] == name]
            data = photos.read(name)
            size = [1440, 900] if "1440x900" in name else [1920, 1080]
            check(meta["run_id"] == RUN and meta["source_sha"] == SOURCE
                  and sha256(data).hexdigest() == meta["sha256"]
                  and list(struct.unpack(">II", data[16:24])) == meta["viewport"] == size, name)
            (folder / name).write_bytes(data)
            images.append("data:image/png;base64," + base64.b64encode(data).decode())
        return images


def build(images):
    # Captions transcribed from this exact set of screenshots. Never import payment-845.json.
    slides = [
        ["Évaluer l’impact", "Diagnostic → Digital Twin → Preuves",
         "Quatre références annoncées, trois visibles. Deux nœuds potentiellement touchés. Les règles confirment le symptôme. Cause inconnue, Policy DENY. Aucun avis IA lié.", images[0]],
        ["Mesurer la reprise", "Vérification → Vérifier le rétablissement mesuré",
         "De 10,507 ms à 120,890 ms, puis retour à 10,548 ms. La baisse de 91,3 % sur la cible synthétique ne démontre pas la cause.", images[1]],
        ["Lire l’historique", "Temporal → Event History",
         "Suivre le même dossier dans Temporal. Le contrôle Grafana a échoué ensuite. Les six consoles et la persistance de Learn restent à qualifier.", images[2]],
    ]
    text = (HERE / "template.html").read_text()
    text = text.replace("const slides=[];", "const slides=" + json.dumps(slides) + ";")
    text = text.replace("@RUN@", f"{RUN} → {OTHER}")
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
    check(OTHER in text and "91376C7ED0197A8C" not in text and "format(false)" in text, "template drift")
    (HERE / "GAMMA-1140.html").write_text(text)


if __name__ == "__main__":
    build(verify(Path(sys.argv[1]), Path(sys.argv[2])))
