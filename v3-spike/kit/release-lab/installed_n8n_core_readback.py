"""Authenticated, read-only n8n admission check inside the installed LAB Core."""
import json
import re

from installed_n8n_evidence_admission import admit_installed_receipt, require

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
            "action_authorized": False, "production_authorized": False,
            "evidence_written": False, "worker_executions": 0}
