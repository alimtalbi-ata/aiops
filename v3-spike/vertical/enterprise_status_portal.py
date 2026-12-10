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

def with_link(operator):
    if operator.count(b"</header>") != 1:
        raise ValueError("operator header mismatch")
    return operator.replace(b"</header>", LINK + b"</header>", 1)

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
        rows = "".join("<tr><th>" + escape(name) + "</th><td>" + escape(row["state"])
                       + "</td></tr>" for name,row in sorted(doc["modules"].items()))
        links = "".join('<li><a href="' + escape(row["url"], quote=True) + '">' + escape(name)
                        + "</a> — HTTP non vérifié</li>" for name,row in sorted(doc["consoles"].items()))
        html = ("<!doctype html><html lang='fr'><meta charset='utf-8'><title>GAMMA Enterprise</title>"
                "<h1>Administration Enterprise</h1><a href='/'>Operations Studio</a>"
                "<p>LAB isolé — photographie horodatée, qualification métier non établie.</p><p>"
                + escape(doc["project"]) + " · " + escape(doc["collected_at"])
                + "</p><table>" + rows + "</table><h2>Consoles locales</h2><ul>" + links + "</ul></html>")
        handler.reply(200, html.encode(), "text/html; charset=utf-8")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        handler.reply(503, b'{"error":"ENTERPRISE_STATUS_UNVERIFIED","production_authorized":false}')
    return True
