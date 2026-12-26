"""Real DGX synthetic SRE inference followed by actual GAMMA HTTP/browser readback.
No Core service publication, production data or action authority.
"""
import tempfile,threading
from playwright.sync_api import sync_playwright,expect
from ai_invocation_ledger import InvocationLedger
from ai_runtime import provider_pair
from dual_model_advisory import DGX_ENDPOINT,DGX_MODEL
from poc_real_rag import seed
from http_demo import server

def main():
    with tempfile.TemporaryDirectory(prefix="dgx-gamma-") as root:
        ledger=InvocationLedger(root)
        history,context=seed(ledger,sre=True)
        provider={"endpoint":DGX_ENDPOINT,"model":DGX_MODEL}
        result=ledger.execute_rag(history,*provider_pair(dict(analyst=provider,critic=provider)),
                                  timeout_seconds=120,include_sre=True)
        review=result["review_id"]
        record=ledger.read(review)["record"]
        ids=record["run_ids"]
        out=result["assessment"]
        assert out["state"]=="DISPUTED" and out["operational_decision"]=="DENY"
        assert len(out["invocations"])==2 and all(i["status"]=="VALIDATED" for i in out["invocations"])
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
                            telemetry=page.locator("#ai-telemetry-result")
                            for value in (review,"Invocations: 2","Policy DENY"):
                                expect(telemetry).to_contain_text(value)
                            page.get_by_role("button",name="Read decision "+review,exact=True).click()
                            decision=page.locator("#ai-decision-result")
                            for value in ("SRE knowledge (not Evidence): SRE-K8S-TRIAGE-001","NODE-CI-ENT-K8S-PAR","NODE-CI-ENT-POD-PAY","ANALYST SRE:","CRITIC SRE:","no action authority"):
                                expect(decision).to_contain_text(value)
                            expect(page.locator("#ai-decision-state")).to_have_text("Persisted decision verified / no new inference / DENY")
                            assert ledger.read(review)["record"]==record
                            page.close()
                            print("DGX SRE GAMMA real inference persisted readback PASS %dx%d"%(width,height))
                    finally:browser.close()
            finally:http.shutdown();t.join(5)

if __name__=="__main__":
    main()
