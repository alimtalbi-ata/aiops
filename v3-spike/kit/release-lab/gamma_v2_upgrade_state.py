"""Validate the existing Enterprise LAB state without exporting secrets."""
import json
import os
import re
import stat
from runtime_payload import read_regular

LAYOUT = {
    "gamma": ("gamma-audit", "/audit"),
    "postgres": ("postgres-data", "/var/lib/postgresql/data"),
    "temporal-postgres": ("temporal-data", "/var/lib/postgresql/data"),
    "grafana": ("v3-grafana-data", "/var/lib/grafana"),
    "alertmanager": ("v3-alertmanager-data", "/alertmanager"),
    "prometheus": ("v3-prometheus-data", "/prometheus"),
    "n8n": ("v3-n8n-data", "/home/node/.n8n"),
    "glpi": (None, "/var/glpi"),
    "glpi-db": (None, "/var/lib/mysql"),
}

def validate_layout(snapshot):
    rows = snapshot["services"]
    if {s for s in rows if rows[s]["volumes"]} != set(LAYOUT):
        raise ValueError("unexpected volume owners")
    for service, (suffix, dest) in LAYOUT.items():
        mount, = rows[service]["volumes"]
        name = mount["name"]
        valid = (name == snapshot["project"] + "_" + suffix if suffix
                 else re.fullmatch("[0-9a-f]{64}", name))
        if not valid or mount["destination"] != dest or mount["rw"] is not True:
            raise ValueError("unexpected mount: " + service)

def private(path, directory=False):
    st = path.lstat()
    mode = stat.S_IFDIR | 0o700 if directory else stat.S_IFREG | 0o600
    if st.st_uid != os.getuid() or st.st_mode != mode or (not directory and st.st_nlink != 1):
        raise ValueError("unsafe private state: " + path.name)
    if not directory:
        return read_regular(path, 8192)

def validate_state(root, live, source, bom):
    project = live["project"]
    base = root / ("base-" + project)
    glpi = root / ("business-" + project + "-glpi")
    for folder in (root, base, glpi):
        private(folder, True)
    identity = dict(project=project, daemon=live["daemon"], source_sha=source, bom_sha256=bom)
    business = dict(identity, project=project + "-glpi", base_project=project, port=18081)
    for folder, expected in ((base, identity), (glpi, business)):
        if json.loads(private(folder / "binding.json")) != expected:
            raise ValueError("foreign project binding")
    schemas = {
        base / "lab.env": {"V3_DB_PASSWORD": 48, "V3_LAB_TOKEN": 64},
        base / "observability.env": {"V3_GRAFANA_PASSWORD": 64},
        base / "n8n.env": {"V3_N8N_ENCRYPTION_KEY": 64, "V3_N8N_INTAKE_TOKEN": 64},
        glpi / "glpi.env": {"GLPI_LAB_DB_PASSWORD": 48, "GLPI_LAB_ROOT_PASSWORD": 48,
                            "GLPI_LAB_PORT": None},
    }
    for path, fields in schemas.items():
        for line in private(path).splitlines():
            key, sep, value = line.partition(b"=")
            key = key.decode("ascii", "replace")
            if not sep or key not in fields:
                raise ValueError("unexpected private field in " + path.name)
            size = fields.pop(key)
            if not (re.fullmatch(b"[a-f0-9]{%d}" % size, value) if size else value == b"18081"):
                raise ValueError("invalid private value in " + path.name)
        if fields:
            raise ValueError("incomplete private file: " + path.name)
