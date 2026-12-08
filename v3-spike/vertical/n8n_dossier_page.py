"""Dedicated desktop read-only n8n screen using the existing operator renderer."""
from pathlib import Path
import re

PANEL_START='<section id="n8n-referral-panel"'
PANEL_END='<section id="input">'
SCRIPT_MARK='const by=id=>document.getElementById(id),form=by("n8n-referral-form")'
INPUT_MARK='id="n8n-referral-run" required'
STYLE="""*{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#17283c;font:16px system-ui,sans-serif}
header{background:#10263e;color:white;padding:22px 4vw;display:flex;align-items:center;justify-content:space-between;gap:24px}
header h1{font-size:23px;margin:0}header p{margin:5px 0 0;color:#c5d5e5}
main{max-width:1760px;margin:auto;padding:28px 4vw}
section{min-width:0}#n8n-referral-panel{background:white;border:1px solid #c7d4e0;border-radius:12px;padding:24px;box-shadow:0 6px 24px #17283c0a}
.gamma-workspace-heading{display:flex;align-items:center;justify-content:space-between;gap:16px}
.gamma-eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:1.2px;color:#526b85;font-weight:700}
h2{font-size:26px;margin:5px 0}h3{font-size:17px;margin:0 0 12px}
.gamma-environment{background:#fff1df;color:#884510;border:1px solid #edc48e;padding:8px 12px;border-radius:6px;font-weight:700;white-space:nowrap}
form{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:20px 0}label{font-weight:650}
input,button{font:inherit;border:1px solid #b2c2d2;border-radius:6px;padding:9px 12px}
input{width:24ch;background:#f5f8fb;color:#213951;font-family:ui-monospace,monospace}
button{color:white;background:#225588;border-color:#225588;cursor:pointer;font-weight:600}
button:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #5b9edc;outline-offset:3px}
#n8n-referral-status{background:#e8f0f8;border-left:4px solid #225588;padding:12px 16px}
.gamma-context-summary{font-weight:650;overflow-wrap:anywhere}
.overview-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0}
.grid{display:grid;grid-template-columns:1fr 1fr 1.15fr;gap:16px}
.grid>section{border:1px solid #c7d4e0;border-radius:8px;padding:16px;background:#f8fafc;overflow-wrap:anywhere}
.gamma-ai-cards{display:grid;gap:8px}.gamma-summary-card{background:white;border:1px solid #d5dfe9;border-radius:6px;padding:12px}
.gamma-summary-card p{margin:5px 0;font-size:14px}.overview-kpis .gamma-summary-card p:first-of-type{font-size:20px;font-weight:650}
.gamma-safety{background:#fff1df;color:#884510;border-left:4px solid #c98436;padding:10px;font-weight:650}
details{border-top:1px solid #c7d4e0;padding:12px 0}summary{cursor:pointer;font-weight:650}
pre,li{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}ul{padding-left:22px}
[hidden]{display:none!important}@media(max-width:1100px){.grid{grid-template-columns:1fr 1fr}.overview-kpis{grid-template-columns:repeat(2,1fr)}}
@media(max-width:700px){.grid,.overview-kpis{grid-template-columns:1fr}.gamma-workspace-heading,header{align-items:flex-start;flex-direction:column}main{padding:12px}}
"""


def render_page(run_id, source=None):
    if not isinstance(run_id,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",run_id):
        raise ValueError("canonical Run required")
    if source is None:
        source=Path(__file__).with_name("operator.html").read_text(encoding="utf-8")
    # Keep one renderer: extract the precise, already qualified panel/script.
    # A changed or missing boundary blocks startup rather than serving a generic UI.
    if any(source.count(marker)!=1 for marker in (PANEL_START,PANEL_END,SCRIPT_MARK)):
        raise ValueError("n8n operator renderer boundaries changed")
    start=source.index(PANEL_START)
    end=source.index(PANEL_END)
    pos=source.index(SCRIPT_MARK)
    script_start=source.rfind("<script>",end,pos)
    script_end=source.find("</script>",pos)
    if not start<end<=script_start<pos<script_end:
        raise ValueError("n8n operator renderer unavailable")
    panel=source[start:end]
    if panel.count(INPUT_MARK)!=1 or not panel.rstrip().endswith("</section>"):
        raise ValueError("n8n operator panel changed")
    panel=panel.replace(INPUT_MARK,INPUT_MARK+' readonly value="'+run_id+'"',1)
    script=source[script_start:script_end+len("</script>")]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>GAMMA | Historical incident dossier</title><style>'+STYLE+
            '</style></head><body><header><div><h1>GAMMA / V3 Enterprise</h1>'
            '<p>Operations studio · Historical incident review</p></div>'
            '<strong>Isolated LAB · READ ONLY</strong></header><main>'+panel+
            '</main>'+script+
            '<script>document.getElementById("n8n-referral-form").requestSubmit();</script>'
            '</body></html>').encode("utf-8")
