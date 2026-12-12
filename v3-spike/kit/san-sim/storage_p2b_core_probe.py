"""Fixed Core operations for one synthetic Storage P2b on disposable OCI QA.

This is not a service, production client, or general-purpose Core API proxy.
The trusted signed-kit receiver attaches it to the exact Core container.
It inherits that container's existing internal token and never prints it.
"""
from http.client import HTTPConnection
import json
import os
import sys

from storage_p2b_installed_probe import LIMIT, Refused, _HEX, _RUN, _json, matches, need

_BINDING = {"scenario_id", "sim_run_id", "simulator_instance", "revision",
            "profile", "target", "input_sha256"}


def _request(path, body):
    token = os.environ.get("AIOPS_INTERNAL_TOKEN")
    need(type(token) is str and 0 < len(token) <= 512 and "\r" not in token
         and "\n" not in token, "core_missing_internal_token")
    need(path in ("/api/incidents", "/api/runs"), "core_route_refused")
    connection = HTTPConnection("127.0.0.1", 810, timeout=3)
    try:
        connection.request("POST", path, body=json.dumps(body, separators=(",", ":"), allow_nan=False),
                           headers={"Authorization":"Bearer "+token,
                                    "Accept":"application/json","Content-Type":"application/json"})
        response = connection.getresponse()
        need(response.status == 200 and
             (response.getheader("Content-Type") or "").split(";")[0] == "application/json",
             "core_http_refused")
        return _json(response.read(LIMIT+1))
    finally:
        connection.close()


def _read(rid):
    from core.v3_storage_lab_run_source import read_storage_selection
    return read_storage_selection(rid)


def serve(envelope, request=_request, read=_read):
    op = envelope.get("op")
    if op == "read":
        rid = envelope.get("run_id")
        need(set(envelope) == {"op","run_id"} and matches(rid, _RUN), "core_invalid_read")
        selected = read(rid)
        need(selected.get("run_id") == rid and selected.get("mode") == "DEMO"
             and selected.get("status") == "CREATED" and selected.get("synthetic") is True
             and matches(selected.get("incident_id"), r"INC-CI-STORAGE-OCI-[a-f0-9]{32}"),
             "core_foreign_read")
        return selected

    need(op == "admit" and set(envelope) == {"op","nonce","binding"}, "core_invalid_operation")
    nonce, p = envelope["nonce"], envelope["binding"]
    need(matches(nonce, r"[a-f0-9]{32}") and type(p) is dict and set(p) == _BINDING,
         "core_invalid_binding")
    need(p["scenario_id"] == "SAN_REPLICATION_LAG" and matches(p["sim_run_id"], _RUN)
         and matches(p["input_sha256"], _HEX)
         and matches(p["simulator_instance"], r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
         and p["profile"] == "powermax"
         and type(p["revision"]) is int and 0 < p["revision"] <= 2**53-1
         and p["target"] == "lab-array-01", "core_invalid_binding")
    external_id = "CI-STORAGE-OCI-"+nonce
    accepted = request("/api/incidents", dict(external_id=external_id, title="Synthetic Storage OCI QA",
        severity="P3", source="aiops-storage-sim-lab/v1", synthetic=True,
        payload=dict(p, classification="V3_STORAGE_LAB_CORE_BINDING_V1")))
    iid = "INC-"+external_id
    need(accepted.get("incident_id") == iid and accepted.get("state") == "OPEN"
         and accepted.get("synthetic") is True, "core_foreign_incident")
    created = request("/api/runs", dict(mode="DEMO", scenario_id=p["scenario_id"],
                      incident_id=iid,idempotency_key="ci-storage-oci:"+nonce))
    rid = created.get("run_id")
    need(matches(rid,_RUN) and rid != p["sim_run_id"] and created.get("status") == "CREATED"
         and created.get("mode") == "DEMO" and created.get("version") == 1
         and created.get("scenario_id") == p["scenario_id"], "core_foreign_admission")
    selected = serve({"op":"read","run_id":rid}, request, read)
    need(selected.get("incident_id") == iid and selected.get("version") == 1
         and all(selected.get(k) == v for k,v in p.items()), "core_foreign_admission_read")
    return selected


if __name__ == "__main__":
    try:
        print(json.dumps(serve(_json(sys.stdin.buffer.read(LIMIT+1))), allow_nan=False, separators=(",",":")))
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except Exception:
        print("core_transport_error", file=sys.stderr)
        sys.exit(2)
