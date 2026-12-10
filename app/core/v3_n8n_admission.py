"""Canonical synthetic n8n handoff, distinct from qualified measured scenarios.

This is read-only admission preparation, NOT evidence, RCA, target selection,
Policy authorization or tenant ACL. Only the exact gateway payload is admitted.
"""
import re

SCENARIO="N8N-SYNTHETIC-INTAKE"
FAMILIES=frozenset(("VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE","NETWORK_PACKET_LOSS"))

def project_admission(rid,row):
    if not isinstance(row,(tuple,list)) or len(row)!=14:
        raise ValueError("canonical row required")
    run_id,iid,mode,scenario,status,version,synthetic,source,severity,external,payload,executions,gates,stages=row
    if (run_id!=rid or not isinstance(rid,str) or not re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
        or mode!="DEMO" or scenario!=SCENARIO or status!="CREATED" or type(version) is not int or version!=1
        or synthetic is not True or source!="n8n-lab" or severity!="P3"
        or not all(type(n) is int and n==0 for n in (executions,gates,stages))
        or type(payload) is not dict or set(payload)!={"tenant","family","event_id"}
        or payload["tenant"]!="synthetic-demo" or type(payload["family"]) is not str
        or payload["family"] not in FAMILIES or type(payload["event_id"]) is not str
        or not re.fullmatch(r"[A-Z0-9]{1,32}",payload["event_id"])):
        raise ValueError("unverified canonical intake")
    expected="N8N-LAB-"+payload["family"]+"-"+payload["event_id"]
    if external!=expected or iid!="INC-"+expected:
        raise ValueError("foreign incident")
    return {"classification":"V3_N8N_CANONICAL_MEASURED_HANDOFF_ONLY",
            "run_id":rid,"incident_id":iid,"scenario_id":SCENARIO,
            "family":payload["family"],"source":"n8n-lab","mode":"DEMO","core_status":"CREATED",
            "version":version,"synthetic":True,"admission":"WAITING_FOR_MEASURED_ADAPTER",
            "root_cause":"UNKNOWN","target_node_id":None,"evidence_ids":[],
            "operational_decision":"DENY","action_authorized":False,"execution_submitted":False,
            "tenant_acl_qualified":False,"production_authorized":False}

def read_admission_row(connection, run_id):
    """Reuse the exact canonical SQL projection across private readers."""
    return connection.execute(
        "select r.run_id,r.incident_id,r.mode,r.scenario_id,r.status,r.version,"
        "i.synthetic,i.source,i.severity,i.external_id,i.payload,"
        "(select count(*) from aiops.execution_receipts e where e.run_id=r.run_id),"
        "(select count(*) from aiops.gates g where g.run_id=r.run_id),"
        "(select count(*) from aiops.run_stage_state s where s.run_id=r.run_id and s.state<>'PENDING') "
        "from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id where r.run_id=%s",
        (run_id,),
    ).fetchone()
