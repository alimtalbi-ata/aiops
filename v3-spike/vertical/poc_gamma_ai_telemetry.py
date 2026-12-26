"""Actual Chromium + loopback HTTP + persistent synthetic fixture ledger."""
import os,tempfile,threading
from playwright.sync_api import sync_playwright,expect
from ai_invocation_ledger import InvocationLedger
from test_gamma_ai_telemetry import fixture
from http_demo import server

with tempfile.TemporaryDirectory() as root:
    ledger=InvocationLedger(root)
    ids,review=fixture(ledger)
    with server(enterprise_clock=ledger.clock) as http:
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                try:
                    page=browser.new_page()
                    page.goto("http://127.0.0.1:%d"%http.server_port)
                    menu=page.locator("header details")
                    if menu.count() and not menu.evaluate("(el) => el.open"):
                        menu.locator("summary").click()
                    expect(page.locator("#ai-telemetry-runs")).to_be_visible()
                    page.locator("#ai-telemetry-runs").fill(" ".join(ids))
                    page.locator("#ai-telemetry-read").click()
                    result=page.locator("#ai-telemetry-result")
                    for text in (review,"Invocations: 2","Tokens IN 10","Total 15","Total unavailable","Cost unavailable","Policy DENY"):
                        expect(result).to_contain_text(text,timeout=10000)
                    held=[]
                    def hold(route):held.append((route,route.fetch()))
                    page.route("**/api/v1/ai-telemetry",hold)
                    page.locator("#ai-telemetry-read").click()
                    for _ in range(50):
                        if held:break
                        page.wait_for_timeout(100)
                    assert len(held)==1
                    page.locator("#ai-telemetry-runs").fill(ids[0])
                    held[0][0].fulfill(response=held[0][1])
                    page.unroute("**/api/v1/ai-telemetry",hold)
                    page.wait_for_timeout(250)
                    expect(result).to_be_empty()
                    page.locator("#ai-telemetry-read").click()
                    expect(page.locator("#ai-telemetry-state")).to_have_text("NO_RECEIPTS / DENY")
                    print("E26 GAMMA actual browser persisted synthetic telemetry scope and stale response PASS")
                finally:browser.close()
        finally:http.shutdown();t.join(5)


# SRE storage fixture: no actual model invocation or production authority.
import json
from contextlib import closing
from datetime import datetime, timezone
from enterprise_context import digest
from sre_skill_candidate import candidate

with tempfile.TemporaryDirectory() as root:
    ledger=InvocationLedger(root)
    ids=["RUN-"+"A"*16,"RUN-"+"B"*16]
    review="AI-"+"a"*32
    resource="NODE-CI-ENT-K8S-PAR"
    doc=candidate(resource)
    cid="REF-"+digest({"run_id":ids[0],"reference_id":doc["id"],"sha256":doc["sha256"]})
    record={"classification":"SYNTHETIC_AI_INVOCATION_LEDGER_E23","review_id":review,
            "recorded_at":datetime.now(timezone.utc).isoformat(),"run_ids":ids,
            "correlation_sha256":"a"*64,"context_sha256":"b"*64,"state":"UNKNOWN",
            "invocations":[],"production_authorized":False,"operational_decision":"DENY"}
    ref={"citation_id":cid,"reference_id":doc["id"],"run_id":ids[0],"resource":resource,
         "sha256":doc["sha256"],"version":1,"observed_evidence":False,
         "model_reviews":{"ANALYST":"APPLICABLE_CHECK","CRITIC":"NOT_APPLICABLE"}}
    decision={"classification":"SYNTHETIC_AI_DECISION_HANDOFF","review_id":review,
              "receipt_sha256":digest(record),"run_ids":ids,"context_sha256":record["context_sha256"],
              "state":"UNKNOWN","analyst":{"candidate_id":"C1","verdict":"SELECT_CANDIDATE","evidence_ids":[],"reference_ids":[cid]},
              "critic":{"candidate_id":"C1","verdict":"CHALLENGE_CANDIDATE","evidence_ids":[],"reference_ids":[]},
              "observed_evidence":[],"action_authorized":False,"production_authorized":False,
              "operational_decision":"DENY","sre_references":[ref]}
    ledger._store(record,decision)
    with server(enterprise_clock=ledger.clock) as http:
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                try:
                    for width,height in ((1920,1080),(1440,900)):
                        page=browser.new_page(viewport={"width":width,"height":height})
                        page.goto("http://127.0.0.1:%d"%http.server_port)
                        menu=page.locator("header details")
                        if menu.count() and not menu.evaluate("(el) => el.open"):
                            menu.locator("summary").click()
                        page.locator("#ai-telemetry-runs").fill(" ".join(ids))
                        page.locator("#ai-telemetry-read").click()
                        button=page.get_by_role("button",name="Read decision "+review,exact=True)
                        button.click()
                        result=page.locator("#ai-decision-result")
                        for value in ("SRE knowledge (not Evidence): SRE-K8S-TRIAGE-001","ANALYST SRE: APPLICABLE_CHECK","CRITIC SRE: NOT_APPLICABLE","no action authority"):
                            expect(result).to_contain_text(value)
                        expect(page.locator("#ai-decision-state")).to_have_text("Persisted decision verified / no new inference / DENY")
                        expect(result).to_contain_text("LAB · SRE advisory only · Production DENY")
                        if width==1920 and os.environ.get("SRE_HD_CAPTURE"):
                            result.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
                            page.screenshot(path=os.environ["SRE_HD_CAPTURE"],animations="disabled")
                        # Missing non-citing review is not an abstention.
                        def edit_review(route,verdict):
                            response=route.fetch()
                            assert response.status==200
                            body=response.json()
                            reviews=body["decision"]["sre_references"][0]["model_reviews"]
                            if verdict is None:
                                del reviews["CRITIC"]
                            else:
                                reviews["CRITIC"]=verdict
                            body["decision_sha256"]=digest(body["decision"])
                            route.fulfill(response=response,json=body)
                        page.route("**/api/v1/ai-decision",lambda route:edit_review(route,"UNCERTAIN"),times=1)
                        button.click()
                        expect(result).to_contain_text("CRITIC SRE: UNCERTAIN")
                        page.route("**/api/v1/ai-decision",lambda route:edit_review(route,None),times=1)
                        button.click()
                        expect(page.locator("#ai-decision-state")).to_have_text("UNKNOWN / DENY — decision unavailable or unverified")
                        expect(result).to_be_empty()
                        button.click()
                        expect(result).to_contain_text("CRITIC SRE: NOT_APPLICABLE")
                        # Alter only the client response, preserving the valid SQLite source.
                        def swap_scope(route):
                            response=route.fetch()
                            assert response.status==200
                            body=response.json()
                            body["decision"]["sre_references"][0]["resource"]="NODE-CI-ENT-POD-PAY"
                            body["decision_sha256"]=digest(body["decision"])
                            route.fulfill(response=response,json=body)
                        page.route("**/api/v1/ai-decision",swap_scope,times=1)
                        button.click()
                        expect(page.locator("#ai-decision-state")).to_have_text("UNKNOWN / DENY — decision unavailable or unverified")
                        expect(result).to_be_empty()
                        button.click()
                        expect(result).to_contain_text("ANALYST SRE: APPLICABLE_CHECK")
                        ref["observed_evidence"]=True
                        with closing(ledger.clock.connect()) as db,db:
                            db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",(json.dumps(decision),digest(decision),review))
                        button.click()
                        expect(page.locator("#ai-decision-state")).to_have_text("UNKNOWN / DENY — decision unavailable or unverified")
                        expect(result).to_be_empty()
                        ref["observed_evidence"]=False
                        with closing(ledger.clock.connect()) as db,db:
                            db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",(json.dumps(decision),digest(decision),review))
                        button.click()
                        expect(result).to_contain_text("ANALYST SRE: APPLICABLE_CHECK")
                        page.route("**/api/v1/ai-decision",lambda route:route.fulfill(status=403),times=1)
                        button.click()
                        expect(page.locator("#ai-telemetry-state")).to_have_text("Access refused / DENY")
                        expect(page.locator("#ai-decision-list")).to_be_empty()
                        expect(result).to_be_empty()
                        page.close()
                        print("SRE synthetic persisted readback and tamper rejection PASS %dx%d"%(width,height))
                finally:browser.close()
        finally:http.shutdown();t.join(5)
