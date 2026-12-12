"""Read only an explicitly selected synthetic Core run on an isolated loopback lab."""
import re
from datetime import datetime
from bounded_http_transport import get_json

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,95}")

def read_run(port, token, run_id, *, include_ingestion_scenario=False):
    if type(include_ingestion_scenario) is not bool:
        raise ValueError("invalid scenario projection")
    if type(port) is not int or not 1024 <= port <= 65535 or port in {7770,7777,7790}:
        raise ValueError("invalid isolated lab port")
    if not isinstance(token, str) or not 32 <= len(token) <= 256 or not token.isascii() or any(c.isspace() or ord(c)<33 or ord(c)>126 for c in token):
        raise ValueError("invalid internal token")
    if not isinstance(run_id, str) or not IDENT.fullmatch(run_id):
        raise ValueError("invalid run identity")
    data = get_json(port, token, "/api/noc/runs/" + run_id +
                    ("?include_ingestion_scenario=true" if include_ingestion_scenario else ""))
    return project_run(data,run_id,include_ingestion_scenario=include_ingestion_scenario)


def project_run(data,run_id,*,include_ingestion_scenario=False):
    """Validate the same canonical projection for a trusted private transport."""
    if type(include_ingestion_scenario) is not bool or not isinstance(run_id,str) or not IDENT.fullmatch(run_id):
        raise ValueError("invalid run projection scope")
    run = data.get("run")
    if (type(run) is not dict
        or data.get("data_classification") != "SYNTHETIC_CANONICAL_RUN"
        or data.get("live_remediation_authorized") is not False
        or data.get("tenant_acl_qualified") is not False
        or data.get("runtime_authenticated") is not False
        or run.get("run_id") != run_id
        or run.get("mode") not in ("DEMO","REPLAY","STORY")
        or not isinstance(run.get("incident_id"),str)
        or not IDENT.fullmatch(run["incident_id"])
        or not isinstance(run.get("status"),str) or not run["status"]):
        raise ValueError("unverified synthetic Core run")
    fields=("run_id","incident_id","mode","status")
    if include_ingestion_scenario:
        if (run.get("scenario_id")!="CI-INGEST" or run["mode"]!="DEMO"
                or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",run["incident_id"])):
            raise ValueError("unverified ingestion scenario")
        fields+=("scenario_id",)
    return {"classification":"SYNTHETIC_CANONICAL_RUN",
            "run": {k:run[k] for k in fields},
            "tenant_acl_qualified":False, "policy":"DENY",
            "rca":"UNKNOWN", "production_authorized":False}

def read_catalog(port, token):
    """Read the bounded, synthetic-only catalogue; no payload or free-text title."""
    data = get_json(port, token, "/api/noc/incident-catalog")
    expected = {"classification","items","bounded","limit","truncated",
                "production_authorized","tenant_acl_qualified","operational_decision"}
    if (set(data)!=expected or data["classification"]!="SYNTHETIC_GAMMA_INCIDENT_CATALOG"
        or data["bounded"] is not True or type(data["limit"]) is not int or data["limit"]!=50
        or type(data["truncated"]) is not bool or data["production_authorized"] is not False
        or data["tenant_acl_qualified"] is not False or data["operational_decision"]!="DENY"
        or not isinstance(data["items"],list) or len(data["items"])>50):
        raise ValueError("invalid LAB catalogue")
    seen=set()
    for item in data["items"]:
        if (not isinstance(item,dict) or set(item)!={"run_id","incident_id","mode","status","severity","created_at"}
            or not isinstance(item["run_id"],str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",item["run_id"])
            or item["run_id"] in seen or not isinstance(item["incident_id"],str)
            or not re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",item["incident_id"])
            or item["mode"]!="DEMO" or item["status"] not in
                ("CREATED","RUNNING","WAITING","BLOCKED","RESOLVED","FAILED","CANCELLED")
            or item["severity"] not in ("P1","P2","P3","P4","UNKNOWN")
            or not isinstance(item["created_at"],str) or len(item["created_at"])>40
            or datetime.fromisoformat(item["created_at"]).tzinfo is None):
            raise ValueError("invalid catalogue item")
        seen.add(item["run_id"])
    return data
