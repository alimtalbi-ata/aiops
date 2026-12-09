"""Private owned E17 ingestion using the canonical existing publication tail.

The tenant is a trusted LAB provisioner setting, not the signal tenant label,
a browser field or a session claim. No new HTTP route or grant is issued.
"""
import hashlib
import json
from core.v3_e17_lab_ownership import provision, read_tenant
from core_ingest import _persist_publication
from core_read import read_run
from ingestion_demo import ingest


def publish_owned(records, *, tenant, core_port, token, evidence_port):
    # Reject invalid transport before the atomic Core write.
    if (any(type(port) is not int or not 1024<=port<=65535 or port in (7770,7777,7790)
            for port in (core_port,evidence_port))
            or type(token) is not str or not 32<=len(token)<=256
            or any(not 33<=ord(c)<=126 for c in token)):
        raise ValueError("invalid private LAB transport")
    checked=ingest(records)
    if len(checked["incidents"])!=1 or not 1<=len(checked["incidents"][0]["evidence"])<=20:
        raise ValueError("one bounded correlated incident required")
    incident=checked["incidents"][0]
    batch=hashlib.sha256(json.dumps(incident,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    rid=provision(tenant=tenant,batch_sha256=batch,
                  severity="P1" if incident["severity"]=="critical" else "P3")
    iid="INC-CI-INGEST-"+batch[:32]
    verified=read_run(core_port,token,rid,include_ingestion_scenario=True)
    if (verified["run"]["incident_id"]!=iid or verified["run"]["mode"]!="DEMO"
            or read_tenant(iid,rid)!=tenant):
        raise ValueError("unverified owned ingestion")
    # Keep the legacy result shape and subsequent Evidence/Policy validation.
    verified["run"].pop("scenario_id")
    result={"core":verified,"correlation":checked,"production_authorized":False}
    result=_persist_publication(records,core_port,token,evidence_port,result)
    if read_tenant(iid,rid)!=tenant:
        raise ValueError("changed ingestion ownership")
    return result
