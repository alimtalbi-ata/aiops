"""Read-only deployment-owned Enterprise status inside synthetic GAMMA."""
from datetime import datetime, timezone
from html import escape
import json
import os
import re
import stat

ROUTE = "/enterprise/status"
FILE = "/audit/enterprise-status.json"
LINK = b'<nav aria-label="Enterprise administration"><a href="/enterprise/status">Administration Enterprise</a></nav>'
MODULES = {"core", "observability", "n8n", "glpi", "mattermost"}
CONSOLES = {"gamma", "grafana", "prometheus", "alertmanager", "temporal-ui", "glpi", "mattermost"}
STATES = {"HEALTHY", "NOT_READY", "NOT_ENABLED", "UNVERIFIED", "UNVERIFIED_RESOURCES",
          "RUNNING_UNVERIFIED_HTTP", "RUNNING_UNVERIFIED_WORKFLOW"}

def read_snapshot():
    fd = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not (stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
                and not st.st_mode & 0o077 and st.st_nlink == 1 and 0 < st.st_size <= 16384):
            raise ValueError("private status required")
        raw = f.read(16385)
        if len(raw) != st.st_size:
            raise ValueError("snapshot changed")
    def unique(items):
        result = {}
        for key, val in items:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = val
        return result
    doc = json.loads(raw, object_pairs_hook=unique)
    if (doc["classification"] != "V3_ENTERPRISE_LAB_STATUS_ONLY"
            or doc["production_authorized"] is not False
            or doc["functional_qualification"] is not False
            or set(doc["modules"]) != MODULES or not set(doc["consoles"]) <= CONSOLES
            or not re.fullmatch(r"v3-lab-[a-z0-9][a-z0-9-]{0,40}", doc["project"])):
        raise ValueError("invalid status contract")
    stamp = datetime.fromisoformat(doc["collected_at"])
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    if not 0 <= age <= 300:
        raise ValueError("snapshot expired")
    for row in doc["modules"].values():
        if row["state"] not in STATES:
            raise ValueError("unknown module state")
    for row in doc["consoles"].values():
        url = row["url"]
        if (not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url)
                or not 1 <= int(url.rsplit(":", 1)[1]) <= 65535
                or row["http_verified"] is not False):
            raise ValueError("unverified local console required")
    return doc

MODULE_LABELS = {"core":"Socle AIOPS","observability":"Observabilité","n8n":"n8n",
                 "glpi":"GLPI","mattermost":"Mattermost"}
STATUS_LABELS = {"HEALTHY":"Conteneurs sains","NOT_READY":"Pas prêt","NOT_ENABLED":"Non activé",
                 "UNVERIFIED":"État ou accès non confirmé","UNVERIFIED_RESOURCES":"Ressources non vérifiées",
                 "RUNNING_UNVERIFIED_HTTP":"Actif · HTTP non vérifié",
                 "RUNNING_UNVERIFIED_WORKFLOW":"Actif · workflows non vérifiés"}
CONSOLE_LABELS = {"gamma":"GAMMA","grafana":"Grafana","prometheus":"Prometheus","alertmanager":"Alertmanager",
                  "temporal-ui":"Temporal","glpi":"GLPI","mattermost":"Mattermost"}
PAGE_START = ("<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
              "<meta name='viewport' content='width=device-width, initial-scale=1'>"
              "<title>GAMMA Enterprise</title></head><body><main>"
              "<h1>Administration Enterprise</h1><p><a href='/'>Retour à Operations Studio</a></p>")
PAGE_END = "</main></body></html>"
HTML = "text/html; charset=utf-8"


def wants_html(header):
    for part in header.lower().split(","):
        media, *params = part.split(";")
        if media.strip() == "text/html":
            try:
                quality = next((p.strip()[2:] for p in params if p.strip().startswith("q=")), "1")
                return 0 < float(quality) <= 1
            except ValueError:
                return False
    return False


def with_link(operator):
    head = b"</nav>"
    tail = b"<details><summary>Outils techniques du LAB</summary>"
    anchor = head + tail
    if operator.count(anchor) != 1:
        raise ValueError("operator navigation anchor mismatch")
    return operator.replace(anchor, head + LINK + tail, 1)

def dispatch(handler):
    if handler.path != ROUTE:
        return False
    if not getattr(handler.server, "enterprise_status_enabled", False):
        handler.reply(404, b'{"error":"NOT_FOUND"}')
        return True
    if (handler.headers.get("Content-Length", "0") != "0"
            or handler.headers.get("Transfer-Encoding") is not None):
        handler.reply(403, b'{"policy":"DENY"}')
        return True
    try:
        doc = read_snapshot()
        rows = "".join("<tr><th scope='row'>" + MODULE_LABELS[name] + "</th><td>"
                       + STATUS_LABELS[row["state"]] + "</td></tr>" for name,row in sorted(doc["modules"].items()))
        links = "".join('<li><a href="' + escape(row["url"], quote=True) + '">' + CONSOLE_LABELS[name]
                        + "</a> · HTTP non vérifié</li>" for name,row in sorted(doc["consoles"].items()))
        listed = "<ul>" + links + "</ul>" if links else "<p>Aucune adresse locale confirmée.</p>"
        html = (PAGE_START + "<p>LAB isolé · qualification métier non établie.</p><p>"
                + escape(doc["project"]) + " · Collecté le "
                + "<time datetime='" + escape(doc["collected_at"], quote=True) + "'>"
                + escape(doc["collected_at"]) + "</time></p>"
                + "<table><caption>État des modules</caption><thead><tr>"
                + "<th scope='col'>Module</th><th scope='col'>État</th></tr></thead><tbody>"
                + rows + "</tbody></table><h2>Consoles locales</h2>"
                + "<p>Ces liens s’ouvrent depuis le poste LAB. Un lien absent ne justifie pas un redémarrage.</p>"
                + listed + PAGE_END)
        handler.reply(200, html.encode(), HTML)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        if wants_html(handler.headers.get("Accept", "")):
            page = (PAGE_START + "<p>Le statut des modules n’est pas disponible ou a expiré.</p>"
                    "<p>Depuis le poste LAB, effectuer une nouvelle collecte du statut Enterprise avant "
                    "d’utiliser un lien de console. Aucun service n’a été redémarré.</p>" + PAGE_END)
            handler.reply(503, page.encode(), HTML)
        else:
            handler.reply(503, b'{"error":"ENTERPRISE_STATUS_UNVERIFIED","production_authorized":false}')
    return True
