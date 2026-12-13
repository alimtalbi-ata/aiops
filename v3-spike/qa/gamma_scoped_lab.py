"""Isolated LAB. Real Core/Twin/Evidence and GAMMA, deterministic model providers."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from playwright.sync_api import sync_playwright, expect
from ai_invocation_ledger import InvocationLedger
from core_ingest import create_and_persist
from enterprise_context import Graph, P, ROOT
from enterprise_historical_correlation import historical_preview
from http_demo import server
from lab_context import dynamic_context, get
from novashop_twin_campaign import port
from test_dual_model_advisory import provider
from test_enterprise_correlation import row, T


def check(ok):
    if not ok:
        raise ValueError("unverified scoped decision")


def main():
    check(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
          and os.environ.get("GITHUB_REPOSITORY") == "alimtalbi-ata/aiops"
          and os.environ.get("V3_ROOT") == "/tmp/aiops-v3-proof-index-ci")
    out = Path(os.environ["RUNNER_TEMP"]) / "proof-index"
    out.mkdir()
    cp, tp, ep = port("core",810), port("twin",811), port("evidence",812)
    token = os.environ["V3_LAB_TOKEN"]
    graph = Graph(get(tp,"/api/twin/graph"))
    runs = []
    for signal in [row("wan",P+"WAN",T), row("other",P+"NET-LYO","2026-01-01T09:00:01Z"),
                   row("control",P+"WAN","2026-01-01T10:00:00Z")]:
        result = create_and_persist([signal], cp, token, ep)
        runs.append(result["core"]["run"])
    ids = [r["run_id"] for r in runs]
    check(len(set(ids)) == 3)
    def load(rid):
        return dynamic_context(cp,token,rid,tp,ep,ROOT,include_signals=True,multiasset=True)
    history = historical_preview(ids[:2],120,graph,load)
    check(history["verified_evidence_count"] == 2)
    with tempfile.TemporaryDirectory() as tmp:
        ledger = InvocationLedger(tmp)
        with provider("fixture-a","ANALYST") as (a,_), provider("fixture-c","CRITIC") as (c,_):
            review = ledger.execute(history,a,c)["review_id"]
        # Providers are stopped. Reopen SQLite before any HTTP readback.
        clock = InvocationLedger(tmp).clock
        with server(core_config=(cp,token,ids[0]),context_config=(tp,ep,ROOT,ids[0]),enterprise_clock=clock) as http:
            thread = threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            base = "http://127.0.0.1:%d" % http.server_port
            def post(body):
                req = Request(base+"/api/v1/ai-decision",data=json.dumps(body).encode(),
                              headers={"Origin":base,"Content-Type":"application/json"})
                with urlopen(req,timeout=15) as response:
                    return json.load(response)
            try:
                query = dict(review_id=review,run_ids=ids[:2],selected_run_id=ids[0])
                scopes = []
                for rid in ids[:2]:
                    data = post(dict(query,selected_run_id=rid))
                    scope = data["proof_scope"]
                    core, details = load(rid)
                    check(data["inference_performed"] is False and data["action_authorized"] is False
                          and scope["run_id"] == rid and scope["target"] == details["root"]
                          and scope["incident_id"] == core["run"]["incident_id"]
                          and scope["verified_ids"] == sorted(x["evidence_id"] for x in details["evidence"])
                          and scope["operational_decision"] == "DENY" and not scope["tenant_acl_qualified"])
                    scopes.append(scope)
                check(scopes[0]["verified_ids"] != scopes[1]["verified_ids"])
                for bad in [dict(query,selected_run_id=ids[2]),dict(query,tenant="other")]:
                    try:
                        post(bad)
                    except HTTPError as exc:
                        check(exc.code == 503 and json.load(exc)["policy"] == "DENY")
                    else:
                        raise ValueError("foreign request accepted")
                captures = {}
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={"width":1600,"height":1000})
                    page.goto(base+"/")
                    panel = page.locator("#incident-proof-index")
                    page.fill("#ai-telemetry-runs"," ".join(ids[:2]))
                    page.click("#ai-telemetry-read")
                    button = page.get_by_role("button",name="Read decision "+review,exact=True)
                    for i in [0,1,0]:
                        page.fill("#enterprise-run-id",ids[i])
                        page.click("#enterprise-open-run")
                        expect(panel).to_contain_text(ids[i])
                        expect(panel).not_to_contain_text(review)
                        button.click()
                        expect(panel).to_contain_text(review)
                        panel.locator("summary").click()
                        expect(panel).to_contain_text(scopes[i]["verified_ids"][0])
                        expect(panel).not_to_contain_text(scopes[1-i]["verified_ids"][0])
                        name = "incident-%d.png" % len(captures)
                        captures[name] = hashlib.sha256(panel.screenshot(path=out/name)).hexdigest()
                    browser.close()
                report = dict(source_sha=os.environ["GITHUB_SHA"],result="PASS",runs=runs,scopes=scopes,
                              classification="LAB_GAMMA_SCOPED_READBACK",model_providers="DETERMINISTIC_FIXTURES",
                              review_id=review,decision_sha256=data["decision_sha256"],screenshots=captures,
                              rejected=["UNRELATED_RUN_SAME_TARGET","CLIENT_TENANT"],tenant_acl_qualified=False,
                              production_authorized=False,operational_decision="DENY")
                (out/"report.json").write_text(json.dumps(report,indent=2))
            finally:
                http.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
