"""Chromium readback of actual learned references, without provider calls."""
import hashlib,json,os,sys
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler
from capacity_navigation_contract import navigation_plan,validate_navigation

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def visit_operator_stage(page, stage, target):
    """Use the operator's step controls, allowing flat pages from older OCI builds."""
    step=page.locator(f'.gamma-journey button[data-ux="{stage}"]')
    if step.count():
        step.click()
    page.locator(target).wait_for(state="visible")


def open_telemetry(page):
    target=page.locator("#ai-telemetry-read")
    if not target.is_visible():
        menu=page.locator("header details")
        if menu.count() and not menu.evaluate("(el)=>el.open"):
            menu.locator(":scope > summary").click()
    target.wait_for(state="visible")


def readback_views(report,clock,call,origin,out,*,catalog_reader=None,read_only_network=False):
    """Reuse the actual desktop journey against either qualified launcher."""
    from playwright.sync_api import sync_playwright, expect
    if catalog_reader is None:
        from autonomous_resolution_memory import catalog_for_run
        catalog_reader=lambda rid:catalog_for_run(clock,rid)
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    operator_views=[]
    # Verify the same exact decision is visible in the default GAMMA store.
    for case in report["cases"]+report["negative_cases"]:
        review=case["review"]
        decision=call("/api/v1/ai-decision",{"review_id":review["review_id"],"run_ids":review["run_ids"]})
        assert decision["decision_sha256"]==review["handoff"]["decision_sha256"]
        assert decision["decision"]==review["handoff"]["decision"]
        assert decision["inference_performed"] is False
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport={"width":1600,"height":1000},service_workers="block")
        blocked=[]
        if read_only_network:
            def fence(route):
                request=route.request
                allowed=request.url.startswith(origin+"/") and (
                    request.method=="GET" or (request.method=="POST" and request.url in
                    (origin+"/api/v1/ai-decision",origin+"/api/v1/ai-telemetry")))
                if allowed:route.continue_()
                else:blocked.append((request.method,request.url));route.abort()
            page.route("**/*",fence)
        page.goto(origin+"/")
        page.locator("#overview-persisted-refresh").click()
        page.wait_for_function("document.querySelector('#overview-persisted-status').textContent.includes('persisted DEMO runs')")
        selected=page.locator("#overview-persisted")
        for case in report["cases"]+report["negative_cases"]:
            runs=[case["original_run_id"]]
            if case["status"]=="RECOVERED":runs.append(case["comparison_run_id"])
            if "fresh_observation" in case:runs.append(case["fresh_observation"]["run_id"])
            for rid in runs:
                expected=catalog_reader(rid)
                with build_opener(ProxyHandler({}),NoRedirect()).open(origin+"/api/v1/resolution-memory?run_id="+rid,timeout=10) as res:
                    assert json.load(res)==expected
                positive=case["status"]=="RECOVERED" and rid in (case["original_run_id"],case["comparison_run_id"])
                if positive:
                    learned=case["learn"]["record"]
                    assert expected["cases"]==[{"case":learned,"case_sha256":digest(learned)}]
                else:assert expected["cases"]==[]
                visit_operator_stage(page,0,"#overview-persisted")
                selected.select_option(rid)
                page.locator("#overview-persisted-open").click()
                page.wait_for_function("(rid)=>!document.querySelector('#overview-content').hidden && document.querySelector('#overview-identity').textContent.includes(rid)",arg=rid)
                visit_operator_stage(page,3,"#overview-autonomy-read")
                expect(page.locator("#overview-autonomy-read")).to_be_visible()
                page.locator("#overview-autonomy-read").click()
                progress_state=page.locator("#overview-autonomy-state")
                journal=case.get("dispatch_journal") if rid==case["original_run_id"] else None
                progress_target="Persisted capacity RECOVERED" if journal else "Historical RECOVERED" if positive else "No local autonomous dispatch"
                if journal:
                    with build_opener(ProxyHandler({}),NoRedirect()).open(origin+"/api/v1/autonomous-progress?run_id="+rid,timeout=10) as res:
                        projected=json.load(res)
                    assert projected["journal"]==journal and projected["journal_sha256"]==digest(journal)
                    assert projected["retry_authorized"] is False and projected["reconciliation_required"] is False
                page.wait_for_function("(t)=>document.querySelector('#overview-autonomy-state').textContent.includes(t)",arg=progress_target)
                if positive:
                    assert rid in progress_state.inner_text() and "not live execution" in progress_state.inner_text()
                    progress_cards=page.locator("#overview-autonomy-cards")
                    assert learned["case_id"] in progress_cards.inner_text() and learned["review_id"] in progress_cards.inner_text()
                    assert progress_cards.locator("div").count()==5
                if read_only_network and journal:
                    # Same selected Run on installed GAMMA; never trigger inference or action.
                    learned=case["learn"]["record"]
                    identity=page.locator("#overview-identity").inner_text()
                    evidence=page.locator("#overview-evidence").text_content()
                    assert rid in identity
                    assert int(page.locator("#overview-evidence-count").inner_text())==len(learned["original_evidence"])
                    assert all(e["evidence_id"] in evidence and e["payload_hash"] in evidence
                               for e in learned["original_evidence"])
                    def operator_capture(stage,selector):
                        page.locator(selector).evaluate("(e)=>e.scrollIntoView({block:'start'})")
                        shot=out/("operator-"+stage+"-"+case["incident_type"]+"-"+rid+".png")
                        page.screenshot(path=str(shot),animations="disabled",scale="css")
                        operator_views.append({"run_id":rid,"incident_type":case["incident_type"],
                            "review_id":case["review"]["review_id"],"stage":stage,"screenshot":shot.name,
                            "screenshot_sha256":hashlib.sha256(shot.read_bytes()).hexdigest()})
                    visit_operator_stage(page,1,"#overview-context-summary")
                    operator_capture("context","#overview-context-summary")
                    progress=page.locator("#overview-autonomy-cards")
                    assert all(v in progress.inner_text() for v in (case["review"]["review_id"],
                        case["receipt_sha256"],case["comparison_run_id"],learned["case_id"]))
                    visit_operator_stage(page,3,"#overview-autonomy-read")
                    operator_capture("worker-verify","#overview-autonomy-cards")
                    review=case["review"]
                    open_telemetry(page)
                    page.locator("#ai-telemetry-runs").fill("\n".join(review["run_ids"]))
                    page.locator("#ai-telemetry-read").click()
                    page.get_by_role("button",name="Read decision "+review["review_id"],exact=True).click()
                    page.wait_for_function("document.querySelector('#ai-decision-state').textContent.includes('Persisted decision verified')")
                    shown=page.locator("#ai-decision-result").inner_text()
                    assert all(v in shown for v in (review["review_id"],rid,review["handoff"]["decision_sha256"]))
                    operator_capture("ai-decision","#ai-decision-result")
                    assert rid in page.locator("#overview-identity").inner_text()
                progress_text=progress_state.text_content()
                visit_operator_stage(page,4,"#overview-memory-read")
                expect(page.locator("#overview-memory-read")).to_be_visible()
                page.locator("#overview-memory-read").click()
                state=page.locator("#overview-memory-state")
                target="local historical reference(s)" if positive else "No local measured resolution reference"
                page.wait_for_function("(t)=>document.querySelector('#overview-memory-state').textContent.includes(t)",arg=target)
                cards=page.locator("#overview-memory-cases")
                assert rid in state.inner_text()
                if positive:
                    assert cards.locator(".gamma-memory-selected").inner_text()==("Selected "+("source" if rid==case["original_run_id"] else "comparison")+" Run: "+rid)
                    assert "RECOVERED" in cards.inner_text()
                    assert learned["scope"] in cards.inner_text()
                    cards.locator("summary").click()
                    assert learned["case_id"] in cards.inner_text() and learned["review_id"] in cards.inner_text()
                else:assert cards.locator("div").count()==0
                state.scroll_into_view_if_needed()
                shot=out/("learn-"+case["incident_type"]+"-"+rid+".png")
                page.screenshot(path=str(shot),animations="disabled")
                records.append({"run_id":rid,"incident_type":case["incident_type"],"learned_reference_present":positive,
                    "state":state.inner_text(),"autonomous_progress":progress_text,"screenshot":shot.name,"screenshot_sha256":hashlib.sha256(shot.read_bytes()).hexdigest()})
        # Revisit both recovered and refused Runs, then return to the first.
        navigation_views=[]
        for record in navigation_plan(report):
            rid=record["run_id"]
            visit_operator_stage(page,0,"#overview-persisted")
            previous=selected.input_value()
            selected.select_option(rid)
            if previous!=rid:
                # Selection invalidation is synchronous, before opening the next Run.
                assert page.locator("#overview-content").is_hidden()
                for selector in ("#overview-ai-cards","#overview-autonomy-cards","#overview-memory-cases"):
                    assert page.locator(selector).evaluate("(e)=>e.childElementCount===0 && e.hidden"),selector
                for selector in ("#overview-context-summary","#overview-ai-result","#ai-runtime-result","#e17-op-receipt"):
                    assert page.locator(selector).text_content()=="",selector
                for selector in ("#e17-op-request","#e17-op-approve","#e17-op-deny","#e17-op-submit"):
                    assert page.locator(selector).is_disabled(),selector
            page.locator("#overview-persisted-open").click()
            page.wait_for_function("(rid)=>!document.querySelector('#overview-content').hidden && document.querySelector('#overview-identity').textContent.includes(rid)",arg=rid)
            visit_operator_stage(page,4,"#overview-memory-read")
            expect(page.locator("#overview-memory-read")).to_be_visible()
            page.locator("#overview-memory-read").click()
            state=page.locator("#overview-memory-state")
            target="local historical reference(s)" if record["learned_reference_present"] else "No local measured resolution reference"
            page.wait_for_function("([rid,t])=>{const s=document.querySelector('#overview-memory-state').textContent;return s.includes(rid)&&s.includes(t)}",arg=[rid,target])
            cards=page.locator("#overview-memory-cases")
            with build_opener(ProxyHandler({}),NoRedirect()).open(origin+"/api/v1/resolution-memory?run_id="+rid,timeout=10) as res:
                observed=json.load(res)
            assert observed==catalog_reader(rid) and digest(observed)==record["catalog_sha256"]
            case_id=None
            if record["learned_reference_present"]:
                assert len(observed["cases"])==1
                assert rid in cards.locator(".gamma-memory-selected").inner_text()
                summary=cards.locator("summary")
                if not summary.evaluate("(e)=>e.parentElement.open"):
                    summary.click()
                case_id=observed["cases"][0]["case"]["case_id"]
                assert case_id in cards.inner_text()
            else:
                assert observed["cases"]==[] and cards.locator("div").count()==0
            navigation_views.append({"run_id":rid,"incident_type":record["incident_type"],
                "learned_reference_present":bool(observed["cases"]),"case_id":case_id,"catalog_sha256":digest(observed)})
        assert navigation_views[0]==navigation_views[-1],"return to initial Run changed catalog"
        recurrence_views=[]
        for case in report.get("recurrences",[]):
            review=case["review"]
            expected=review["learned_context"]
            response=call("/api/v1/ai-decision",{"review_id":review["review_id"],"run_ids":review["run_ids"]})
            assert response["decision_sha256"]==review["handoff"]["decision_sha256"]
            assert response["inference_performed"] is False and response["action_authorized"] is False
            refs=response["decision"]["learned_references"]
            assert len(refs)==len(expected["references"])==1
            ref=refs[0];prior=expected["references"][0]
            assert all(ref[k]==prior[k] for k in ("citation_id","reference_id","run_id","sha256","resource","version","observed_evidence"))
            assert ref["model_reviews"]=={role:v[ref["citation_id"]] for role,v in expected["model_reviews"].items()}
            assert case["worker_submissions"]==case["action_attempts"]==0 and case["workflow_readback"]=="NOT_FOUND"
            open_telemetry(page)
            page.locator("#ai-telemetry-runs").fill("\n".join(review["run_ids"]))
            page.locator("#ai-telemetry-read").click()
            page.get_by_role("button",name="Read decision "+review["review_id"],exact=True).click()
            page.wait_for_function("document.querySelector('#ai-decision-state').textContent.includes('Persisted decision verified')")
            shown=page.locator("#ai-decision-result").inner_text()
            assert ref["reference_id"] in shown and ref["run_id"] in shown and "Historical Learn (not Evidence)" in shown
            assert all(role+" Learn: "+verdict in shown for role,verdict in ref["model_reviews"].items())
            page.locator("#ai-telemetry").scroll_into_view_if_needed()
            shot=out/("recurrence-"+case["incident_type"]+"-"+case["original_run_id"]+".png")
            page.screenshot(path=str(shot),animations="disabled")
            recurrence_views.append({"run_id":case["original_run_id"],"review_id":review["review_id"],
                "learn_reference":ref["reference_id"],"historical_run_id":ref["run_id"],"model_reviews":ref["model_reviews"],
                "screenshot":shot.name,"screenshot_sha256":hashlib.sha256(shot.read_bytes()).hexdigest()})
        assert len(recurrence_views)==len(report.get("recurrences",[]))
        assert not blocked,"unexpected browser request outside read-only journey"
        browser.close()
    assert len({r["screenshot_sha256"] for r in records})==len(records),"duplicate Run screenshots"
    result={"classification":"V3_CAPACITY_LEARN_BROWSER_READBACK","source_sha":report["source_sha"],
            "result":"PASS","positive_views":sum(r["learned_reference_present"] for r in records),
            "negative_views":sum(not r["learned_reference_present"] for r in records),"views":records,
            "recurrence_views":recurrence_views,"navigation_views":navigation_views,"operator_views":operator_views,"inference_performed":False,"production_authorized":False}
    validate_navigation(report,result,strict=True)
    return result


def main(path):
    from multidomain_capacity_ai import gamma,product_ports
    report=json.loads(Path(path).read_text())
    assert report["source_sha"]==os.environ["GITHUB_SHA"] and report["classification"]=="V3_CAPACITY_REAL_AI_CAMPAIGN"
    root=os.environ["V3_ROOT"]
    assert report["canonical_ledger"] is True
    assert not (Path(root)/"capacity-real-ai"/"enterprise-e2").exists()
    with gamma(None,product_ports()) as (clock,call,origin):
        assert clock.path==Path(root)/"enterprise-e2"/"world.sqlite3"
        return readback_views(report,clock,call,origin,Path(os.environ["CAPACITY_BROWSER_DIR"]))

if __name__=="__main__":print(json.dumps(main(sys.argv[1]),sort_keys=True))
