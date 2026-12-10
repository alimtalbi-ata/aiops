"""Render an actual local status snapshot, without a server or Docker access from the browser."""
import argparse
from datetime import datetime, timezone
from html import escape
import os
from pathlib import Path
import re
from enterprise_status import collect
from runtime_payload import require

def render(data, timestamp):
    require(data["classification"] == "V3_ENTERPRISE_LAB_STATUS_ONLY"
            and data["production_authorized"] is False, "unexpected status contract")
    modules = []
    for name, row in data["modules"].items():
        modules.append("<tr><th>" + escape(name) + "</th><td>" + escape(row["state"]) + "</td></tr>")
    consoles = []
    for name, row in data["consoles"].items():
        url = row["url"]
        require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url)
                and 1 <= int(url.rsplit(":", 1)[1]) <= 65535, "invalid local URL")
        consoles.append('<li><a href="' + escape(url, quote=True) + '">' + escape(name)
                        + "</a> — HTTP non vérifié</li>")
    return """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AIOPS Enterprise — statut local</title>
<style>body{font:16px system-ui,sans-serif;max-width:920px;margin:40px auto;padding:24px;color:#192637;background:#f7f9fc}section{background:white;border:1px solid #ccd5e1;border-radius:12px;padding:24px;margin:20px 0}table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:12px;border-bottom:1px solid #e4e9ef}li{margin:12px 0}a{color:#1454a0}small{color:#526075}</style></head><body>
<h1>AIOPS Enterprise — état des modules</h1>
<p>LAB isolé · photographie locale · aucune autorisation de production</p>
<p>Projet : """ + escape(data["project"]) + """<br>Collecte UTC : """ + escape(timestamp) + """</p>
<section><h2>Modules</h2><table><thead><tr><th>Module</th><th>État observé</th></tr></thead><tbody>""" + "".join(modules) + """</tbody></table></section>
<section><h2>Consoles locales</h2><ul>""" + "".join(consoles) + """</ul><small>Accès depuis le poste LAB uniquement. Un processus actif ne prouve ni disponibilité HTTP ni qualification métier.</small></section>
<p>Document statique : relancer la collecte pour actualiser. Aucun contrôle Docker dans le navigateur.</p></body></html>"""

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receiver", type=Path)
    p.add_argument("project")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    require(a.output.suffix == ".html", "HTML output required")
    data = collect(a.receiver.absolute(), a.project)
    page = render(data, datetime.now(timezone.utc).isoformat())
    fd = os.open(a.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(page)

if __name__ == "__main__":
    main()
