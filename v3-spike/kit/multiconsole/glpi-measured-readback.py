"""Read back six archived measured dossiers from native disposable GLPI only."""
import hashlib
import json
import os
from pathlib import Path
import sys
from glpi_rest import LabGLPI

def main(source,out):
    assert os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
    assert os.getenv("GITHUB_REF_NAME") in ("v3-spike/po-shared-runtime-20261204","qa/v3-console-demo-projection-20261206") and os.getuid()!=0
    assert source==Path(os.environ["RUNNER_TEMP"])/"glpi-proof/historical-dossiers.json"
    d=json.loads(source.read_text())
    campaign=os.getenv("V3_GLPI_MEASURED_CAMPAIGN")=="1"
    assert d["classification"]==("V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS" if campaign else "V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS")
    assert d["historical_only"] is True
    if campaign:
        assert d["source_sha"]==os.environ["GITHUB_SHA"] and d["same_campaign_runtime_verified_at_export"] is True
        provenance={k:d[k] for k in ("report_sha256","restart_sha256","binding_sha256","service_ids")}
    else:
        provenance={"archive_sha256":d["archive_sha256"]}
    assert d["live_runtime_bound"] is False and d["production_authorized"] is False
    fixture=json.loads(os.environ["AIOPS_GLPI_FIXTURE"])
    mapping={r["run_id"]:r["ticket_id"] for r in fixture["historical_tickets"]}
    enterprise = not campaign and (d["source_sha"], d.get("archive_sha256"), d.get("campaign_profile")) == (
        "e582cf2cbce253e34354cd3adae120fb8d2079fc", "7bdc2addc03fe38d018be58cb71128a9462e4ccac1d9376811da9026d8437caa", "unified-two")
    profile = d.get("campaign_profile", "historical-six")
    assert profile in ("historical-six", "unified-two")
    enterprise = enterprise or (campaign and profile == "unified-two")
    assert profile != "unified-two" or enterprise
    expected = 2 if enterprise else 6
    if enterprise:
        assert {(c["incident_type"],c["verdict"]) for c in d["cases"]} == {("VCENTER_API_DOWN","RECOVERED"),("NAS_PROTOCOL_UNAVAILABLE","NOT_RECOVERED")}
    assert len(mapping)==len(set(mapping.values()))==len(d["cases"])==expected
    assert not fixture["modeled_tickets"] and set(mapping)=={r["run_id"] for r in d["cases"]}
    verified=[]
    with LabGLPI(int(os.environ["GLPI_LAB_PORT"]),os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        for c in d["cases"]:
            tid=mapping[c["run_id"]]
            ticket,followups=client.read_ticket(tid)
            assert ticket["name"]==c["glpi"]["name"] and int(ticket["status"])==6 and not followups
            assert ticket["content"]==c["glpi"]["content"]
            assert hashlib.sha256(ticket["content"].encode()).hexdigest()==c["text_sha256"]
            verified.append({k:c[k] for k in ("run_id","incident_id","comparison_run_id","incident_type","verdict","evidence","text_sha256")} | {
                "ticket_id":tid,"native_ticket_sha256":hashlib.sha256(json.dumps([ticket,followups],sort_keys=True,separators=(",",":")).encode()).hexdigest()})
    with out.open("x") as f:
        json.dump({"classification":"V3_GLPI_NATIVE_HISTORICAL_MEASURED_READBACK","result":"PASS","source_sha":os.environ["GITHUB_SHA"],
                   "historical_source_sha":d["source_sha"],"campaign_profile":profile,**provenance,"same_campaign_runtime_verified":campaign,"tickets":verified,
                   "historical_only":True,"live_runtime_bound":False,"production_authorized":False},f,sort_keys=True,indent=2)

if __name__=="__main__": main(Path(sys.argv[1]),Path(sys.argv[2]))
