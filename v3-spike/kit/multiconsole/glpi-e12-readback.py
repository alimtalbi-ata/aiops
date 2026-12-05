"""Read back the 16 canonical modeled tickets from the same isolated E12 LAB."""
import json
import hashlib
import os
from pathlib import Path
import sys
from glpi_rest import LabGLPI

def main(source,out):
    assert os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204" and os.getuid()!=0
    assert source==Path(os.environ["RUNNER_TEMP"])/"v3-observability/e12-cases.json"
    d=json.loads(source.read_text())
    assert d["source_sha"]==os.environ["GITHUB_SHA"] and d["production_authorized"] is False
    fixture=json.loads(os.environ["AIOPS_GLPI_FIXTURE"])
    mapping={r["run_id"]:r["ticket_id"] for r in fixture["modeled_tickets"]}
    assert len(mapping)==len(set(mapping.values()))==len(d["cases"])==16
    assert set(mapping)=={r["run_id"] for r in d["cases"]}
    verified=[]
    with LabGLPI(int(os.environ["GLPI_LAB_PORT"]),os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        for case in d["cases"]:
            tid=mapping[case["run_id"]]
            ticket,followups=client.read_ticket(tid)
            assert ticket["name"]=="[SYNTHETIC] "+case["scenario_id"]+" — "+case["run_id"]
            assert int(ticket["status"])==1 and not followups
            for value in (case["run_id"],case["incident_id"],case["scenario_id"],case["resource"],
                          case["family"],case["metric"],"Operational decision: DENY","Observed recovery: UNKNOWN"):
                assert value in ticket["content"],"canonical ticket detail missing"
            # Match the actual canonical values and modeled business scope, not merely identifiers.
            for value in ("1. INCIDENT IDENTITY","2. MODELED TELEMETRY","3. POTENTIAL BUSINESS EXPOSURE",
                          "4. DECISION AND VERIFICATION","5. CANONICAL EVIDENCE",
                          f"Baseline: {case['baseline']:g} {case['unit']}",f"Fault: {case['incident']:g} {case['unit']}",
                          "Scope: "+case["exposure_semantics"],"Observed outage: NOT ESTABLISHED","Root cause: UNKNOWN",
                          f"Reported user references: {len(case['reported_user_ids'])}"):
                assert value in ticket["content"],"canonical ticket context missing"
            for phase in ("log","event"):
                assert case["signals"][phase]["message"] in ticket["content"] and case["signals"][phase]["occurred_at"] in ticket["content"]
            for kind,nodes in case["potential_exposure"].items():
                assert f"Potential {kind}: {len(nodes)}" in ticket["content"]
            for e in case["evidence"]:
                assert e["evidence_id"] in ticket["content"] and e["payload_hash"] in ticket["content"]
            verified.append({"ticket_id":tid,"run_id":case["run_id"],"incident_id":case["incident_id"],
                             "scenario_id":case["scenario_id"],"family":case["family"],"evidence":case["evidence"],
                             "native_ticket_sha256":hashlib.sha256(json.dumps([ticket,followups],sort_keys=True,separators=(",",":")).encode()).hexdigest()})
    with out.open("x") as f:
        json.dump({"classification":"V3_GLPI_SAME_LAB_MODELED_QUEUE_READBACK","source_sha":d["source_sha"],
                   "result":"PASS","tickets":verified,"families":sorted({r["family"] for r in verified}),
                   "native_queue_capture_qualified":False,"observed_recovery_established":False,
                   "production_authorized":False},f,indent=2)

if __name__=="__main__": main(Path(sys.argv[1]),Path(sys.argv[2]))
