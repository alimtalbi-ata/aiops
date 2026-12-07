"""Pure GLPI lifecycle projection for canonical LAB events.

No network, ticket writes, action authorization or historical replay.
Caller must independently authenticate canonical event provenance before use.
"""
import re

NEW, PROCESSING, PENDING, SOLVED, CLOSED = 1, 2, 4, 5, 6
TRANSITIONS = {
    (NEW, "DIAGNOSIS_STARTED"): PROCESSING,
    (PROCESSING, "HITL_REQUIRED"): PENDING,
    (PENDING, "HITL_DECIDED"): PROCESSING,
    (PROCESSING, "REMEDIATION_STARTED"): PROCESSING,
    (PROCESSING, "VERIFY_NOT_RECOVERED"): PROCESSING,
    (PROCESSING, "VERIFY_RECOVERED"): SOLVED,
    (SOLVED, "CLOSURE_CONFIRMED"): CLOSED,
    (SOLVED, "FAULT_RECURRED"): PROCESSING,
}

def project(events):
    """Return desired ticket state, never permission to execute a write."""
    if not isinstance(events, list) or not events:
        raise ValueError("empty lifecycle")
    status = NEW
    incident = run = None
    for seq, event in enumerate(events, 1):
        if (type(event) is not dict or set(event) != {
            "incident_id", "run_id", "sequence", "kind", "synthetic",
            "tenant", "production_authorized", "evidence_sha256"
        } or type(event["sequence"]) is not int or event["sequence"] != seq
            or type(event["kind"]) is not str
            or event["synthetic"] is not True or event["tenant"] != "synthetic-demo"
            or event["production_authorized"] is not False
            or not isinstance(event["evidence_sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", event["evidence_sha256"])):
            raise ValueError("invalid lifecycle event")
        if seq == 1:
            incident, run = event["incident_id"], event["run_id"]
            if (not isinstance(incident, str) or not re.fullmatch(r"INC-(?:CI-INGEST-[a-f0-9]{32}|(?!CI-INGEST-)[A-Z0-9_-]{1,120})", incident)
                or not isinstance(run, str) or not re.fullmatch(r"RUN-[A-F0-9]{16}", run)
                or event["kind"] != "INCIDENT_CREATED"):
                raise ValueError("invalid incident identity")
        else:
            if (event["incident_id"], event["run_id"]) != (incident, run):
                raise ValueError("foreign lifecycle event")
            key = (status, event["kind"])
            if key not in TRANSITIONS:
                raise ValueError("invalid lifecycle transition")
            status = TRANSITIONS[key]
    return {"classification": "V3_GLPI_LAB_LIFECYCLE_PROJECTION",
            "incident_id": incident, "run_id": run, "desired_status": status,
            "last_sequence": len(events), "source_provenance_verified": False,
            "ticket_write_authorized": False, "production_authorized": False}


def _self_test():
    def events(*kinds):
        return [{"incident_id":"INC-CI-INGEST-"+"a1"*16, "run_id":"RUN-0123456789ABCDEF",
                 "sequence":i, "kind":kind, "synthetic":True,
                 "tenant":"synthetic-demo", "production_authorized":False,
                 "evidence_sha256":"a"*64} for i,kind in enumerate(kinds,1)]
    base=("INCIDENT_CREATED","DIAGNOSIS_STARTED","REMEDIATION_STARTED")
    assert project(events(*base,"VERIFY_NOT_RECOVERED"))["desired_status"] == PROCESSING
    assert project(events(*base,"VERIFY_RECOVERED"))["desired_status"] == SOLVED
    assert project(events(*base,"VERIFY_RECOVERED","CLOSURE_CONFIRMED"))["desired_status"] == CLOSED
    assert project(events("INCIDENT_CREATED","DIAGNOSIS_STARTED","HITL_REQUIRED"))["desired_status"] == PENDING
    invalid=events(*base,"VERIFY_NOT_RECOVERED","CLOSURE_CONFIRMED")
    foreign=events(*base); foreign[-1]["run_id"]="RUN-AAAAAAAAAAAAAAAA"
    replay=events(*base); replay[-1]["sequence"]=2
    malformed=events(*base); malformed[-1]["kind"]=[]
    production=events(*base); production[-1]["production_authorized"]=True
    assert project(events(*base,"VERIFY_RECOVERED","FAULT_RECURRED"))["desired_status"] == PROCESSING
    for case in (invalid,foreign,replay,malformed,production):
        try: project(case)
        except ValueError: pass
        else: raise AssertionError("invalid lifecycle accepted")
    print("10 lifecycle cases PASS")

if __name__ == "__main__":
    _self_test()
