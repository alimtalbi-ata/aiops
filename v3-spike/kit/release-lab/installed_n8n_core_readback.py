"""Authenticated, read-only n8n admission check inside the installed LAB Core."""
import hashlib
import json
import re

from installed_n8n_evidence_admission import FAMILY, admit_installed_receipt, require

# This runs inside the pinned Core container. The bearer never crosses argv or
# stdout; the destination is fixed loopback and no redirect/proxy is followed.
CORE_GET = """import http.client,json,os,re,sys
run=sys.argv[1]
if not re.fullmatch(r'RUN-[A-F0-9]{16}',run):
    raise SystemExit(1)
token=os.environ.get('AIOPS_INTERNAL_TOKEN','')
if not re.fullmatch(r'[0-9a-f]{64}',token):
    raise SystemExit(1)
conn=http.client.HTTPConnection('127.0.0.1',810,timeout=5)
try:
    conn.request('GET','/api/noc/runs/'+run+'/n8n-admission',
                 headers={'Authorization':'Bearer '+token})
    res=conn.getresponse()
    content=res.read(65537)
    if res.status!=200 or not 1<=len(content)<=65536:
        raise SystemExit(1)
    sys.stdout.buffer.write(content)
finally:
    conn.close()
"""


def canonical_sha(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def check_on_receiver(intake, pins, container, core_identity, execute, env):
    """Call Core once, verify the receiver has not changed, return a DENY-only receipt."""
    require(type(container) is str and re.fullmatch(r"[a-f0-9]{64}", container)
            and core_identity() == container, "live Core changed")

    def read(run):
        raw = execute("exec", container, "python", "-c", CORE_GET, run, env=env, timeout=12)
        require(type(raw) is bytes and 1 <= len(raw) <= 65536, "invalid Core body")
        current = json.loads(raw)
        require(type(current) is dict
                and current.get("classification") == "V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY"
                and current.get("source") == "n8n-lab"
                and current.get("admission") == "WAITING_FOR_MEASURED_ADAPTER"
                and "target_node_id" in current and current["target_node_id"] is None,
                "Core admission contract changed")
        return current

    current = admit_installed_receipt(intake, pins, read)
    require(core_identity() == container, "live Core changed")
    return {"classification": "V3_N8N_INSTALLED_CORE_READBACK_ONLY",
            "run_id": current["run_id"], "incident_id": current["incident_id"],
            "core_status": current["core_status"], "operational_decision": "DENY",
            "core_admission_sha256": canonical_sha(current),
            "action_authorized": False, "production_authorized": False,
            "evidence_written": False, "worker_executions": 0}


def check_measurement_on_receiver(intake, pins, container, core_identity, execute, env, measure):
    """Join a fresh diagnostic from the caller-owned proxy, not an archived Run.

    The runner supplies a trusted measure_only closure on the same live receiver.
    The returned binding is historical and never conveys a lease or authorization.
    """
    core = check_on_receiver(intake, pins, container, core_identity, execute, env)
    measured = measure(core["run_id"])
    require(core_identity() == container, "live Core changed")
    require(type(measured) is dict and measured.get("classification") ==
            "V3_N8N_LOCAL_PROXY_MEASURED_HANDOFF_ONLY"
            and measured.get("family") == FAMILY
            and measured.get("measurement_classification") == "LOOPBACK_HTTP_MANAGEMENT_PROXY"
            and measured.get("operational_decision") == "DENY"
            and all(measured.get(k) is False for k in (
                "live_freshness_attested", "vendor_connection", "ai_inference",
                "persisted_evidence", "action_authorized", "execution_submitted",
                "production_authorized"))
            and type(measured.get("worker_executions")) is int
            and measured["worker_executions"] == 0, "unexpected measurement scope")
    require(all(measured.get(k) == core[k] for k in (
        "run_id", "incident_id", "core_admission_sha256")), "foreign measured admission")
    for key, pattern in (("binding_sha256", r"[a-f0-9]{64}"),
                         ("observation_sha256", r"[a-f0-9]{64}"),
                         ("target_id", r"[a-f0-9]{32}")):
        val = measured.get(key)
        require(type(val) is str and re.fullmatch(pattern, val), "invalid measurement identity")
    body = {k: v for k, v in measured.items() if k != "binding_sha256"}
    require(measured["binding_sha256"] == canonical_sha(body), "changed measurement receipt")
    return {"classification": "V3_N8N_INSTALLED_MEASUREMENT_BINDING_ONLY",
            "core_readback": core, "measurement": body,
            "measurement_binding_sha256": measured["binding_sha256"],
            "historical_only": True, "operational_decision": "DENY",
            "action_authorized": False, "production_authorized": False}
