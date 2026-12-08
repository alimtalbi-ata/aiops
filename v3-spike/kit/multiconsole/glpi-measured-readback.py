"""Read back six archived measured dossiers from native disposable GLPI only."""
import hashlib
import json
import os
from pathlib import Path
import sys
from glpi_rest import LabGLPI

def main(source,out):
    assert os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
    native=os.getenv("GITHUB_REF_NAME")=="archive/v3-e32-central-negative-glpi-20261208"
    e32=native or os.getenv("GITHUB_REF_NAME")=="qa/v3-convergence-e32-receipt-20261207"
    assert (e32 or os.getenv("GITHUB_REF_NAME")=="v3-spike/po-shared-runtime-20261204") and os.getuid()!=0
    assert source==Path(os.environ["RUNNER_TEMP"])/"glpi-proof/historical-dossiers.json"
    d=json.loads(source.read_text())
    campaign=os.getenv("V3_GLPI_MEASURED_CAMPAIGN")=="1"
    assert d["classification"]==("V3_E32_NATIVE_NEGATIVE_SIGNED_HISTORICAL_CONSOLE_DOSSIERS" if native else "V3_E32_CACHE_HISTORICAL_CONSOLE_DOSSIERS" if e32 else ("V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS" if campaign else "V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS"))
    if native:
        assert not campaign and d["source_sha"]=="107287a5e85be0cc2aaf7cee838cf4a03210333e" and d["archive_sha256"]=="sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536"
        assert d["cases"][0]["run_id"]=="RUN-DA1D95B8378918DE" and d["cases"][0]["incident_id"]=="INC-CI-INGEST-bde0b81656fbfc00eb36fb25996e3640" and d["cases"][0]["verdict"]=="NOT_RECOVERED" and len(d["cases"][0]["evidence"])==3
        assert d["recorded_core_status"]=="BLOCKED" and d["recorded_core_version"]==4 and d["temporal_run_id"]=="01a25629-0442-72f8-b3b2-67780835bf6e"
    elif e32:
        assert not campaign and d["source_sha"]=="559d6863cefb941b1b184ed08600509214844cbf" and d["archive_sha256"]=="83ff7e474130dbfbe990240577be3a7a901c2933f2d2b428593e049bc21d027a"
        assert d["cases"][0]["run_id"]=="RUN-2EE074F2FDE95DAB" and len(d["cases"][0]["evidence"])==3
    assert d["historical_only"] is True
    if campaign:
        assert d["source_sha"]==os.environ["GITHUB_SHA"] and d["same_campaign_runtime_verified_at_export"] is True
        provenance={k:d[k] for k in ("report_sha256","restart_sha256","binding_sha256","service_ids")}
    else:
        provenance={"archive_sha256":d["archive_sha256"]}
    assert d["live_runtime_bound"] is False and d["production_authorized"] is False
    fixture=json.loads(os.environ["AIOPS_GLPI_FIXTURE"])
    mapping={r["run_id"]:r["ticket_id"] for r in fixture["historical_tickets"]}
    assert len(mapping)==len(set(mapping.values()))==len(d["cases"])==(1 if e32 else 6)
    assert not fixture["modeled_tickets"] and set(mapping)=={r["run_id"] for r in d["cases"]}
    verified=[]
    with LabGLPI(int(os.environ["GLPI_LAB_PORT"]),os.environ["AIOPS_GLPI_APP_TOKEN"],os.environ["AIOPS_GLPI_USER_TOKEN"]) as client:
        for c in d["cases"]:
            tid=mapping[c["run_id"]]
            ticket,followups=client.read_ticket(tid)
            assert ticket["name"]==c["glpi"]["name"] and int(ticket["status"])==6 and not followups
            assert ticket["content"]==c["glpi"]["content"]
            assert hashlib.sha256(ticket["content"].encode()).hexdigest()==c["text_sha256"]
            verified.append({k:c[k] for k in (("run_id","incident_id","incident_type","verdict","evidence","text_sha256") if e32 else ("run_id","incident_id","comparison_run_id","incident_type","verdict","evidence","text_sha256"))} | {
                "ticket_id":tid,"native_ticket_sha256":hashlib.sha256(json.dumps([ticket,followups],sort_keys=True,separators=(",",":")).encode()).hexdigest()})
    with out.open("x") as f:
        json.dump({"classification":"V3_GLPI_NATIVE_HISTORICAL_MEASURED_READBACK","result":"PASS","source_sha":os.environ["GITHUB_SHA"],
                   "historical_source_sha":d["source_sha"],**provenance,"same_campaign_runtime_verified":campaign,"tickets":verified,
                   "historical_only":True,"live_runtime_bound":False,"production_authorized":False,**({"e32_cache_history":True} if e32 else {}),**({"recorded_core_status":d["recorded_core_status"],"recorded_core_version":d["recorded_core_version"],"temporal_run_id":d["temporal_run_id"]} if native else {})},f,sort_keys=True,indent=2)

if __name__=="__main__": main(Path(sys.argv[1]),Path(sys.argv[2]))
