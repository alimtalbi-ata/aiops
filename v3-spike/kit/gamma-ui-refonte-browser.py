"""Read-only Chromium smoke and desktop captures for the GAMMA UI refonte.

This test does not claim that backend, E17 or signed OCI are qualified.
"""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect

source = Path(__file__).resolve().parents[1] / "vertical" / "operator.html"
out = Path(os.environ.get("GAMMA_CAPTURE_DIR", "/tmp/gamma-ui-refonte"))
out.mkdir(parents=True, exist_ok=True)
assert source.is_file()
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    for width, height in ((1920, 1080), (1600, 1000), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.goto(source.as_uri(), wait_until="domcontentloaded")
        expect(page.locator(".gamma-noc-hero")).to_be_visible()
        expect(page.locator("#operator-overview")).to_be_visible()
        expect(page.locator("#overview-content")).to_be_hidden()
        expect(page.locator("#overview-persisted-status")).to_contain_text("UNKNOWN / DENY")
        expect(page.locator("#overview-persisted-open")).to_be_disabled()
        assert page.locator("#overview-evidence").count() == 1
        assert page.locator("#e17-state").count() == 1
        assert page.locator("#timeline-signals").count() == 1
        assert page.get_by_text("Evidence identifiers and SHA-256", exact=True).count() == 1
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal page overflow"
        page.screenshot(path=str(out / f"gamma-noc-{width}x{height}.png"), full_page=True)
        # A clearly marked presentation fixture exercises bounded catalogue
        # counts, filters, state colours and layout without calling the backend.
        expect(page.locator(".gamma-queue-kpi strong").first).to_have_text("—")
        page.evaluate("""() => {
            const rows = [
                ["P1","BLOCKED"],["P1","RUNNING"],["P2","WAITING"],
                ["P3","CREATED"],["P4","RESOLVED"],["UNKNOWN","FAILED"],
                ["P3","CANCELLED"],["P3","RUNNING"]
            ].map(([severity,status],i)=>({
                run_id:"RUN-"+String(i+1).padStart(16,"0"),
                incident_id:"INC-CI-INGEST-"+String(i+1).padStart(32,"0"),
                mode:"DEMO",status,severity,created_at:"2026-01-01T10:0"+i+":00Z"
            }));
            const data=validatedOverviewCatalogue({
                classification:"SYNTHETIC_GAMMA_INCIDENT_CATALOG",items:rows,
                bounded:true,limit:50,truncated:false,production_authorized:false,
                tenant_acl_qualified:false,operational_decision:"DENY"
            });
            for(const [key,value] of data)persistedOverviewRuns.set(key,value);
            queueLoaded=true;refreshDesktopCatalogue();
            document.getElementById("overview-persisted-status").textContent=
                "FIXTURE VISUELLE · 8 Runs fictifs · aucun backend ni incident attesté / DENY";
        }""")
        queue = page.locator("#queue-view")
        expect(queue.locator(".gamma-queue-kpi strong")).to_have_text(["8","3","2","1"])
        expect(queue.locator("tbody tr")).to_have_count(8)
        p1 = queue.locator('[data-filter-field="severity"][data-filter-value="P1"]')
        p1.click()
        expect(p1).to_have_attribute("aria-pressed","true")
        expect(p1).to_be_focused()
        expect(queue.locator("tbody tr")).to_have_count(2)
        expect(queue.locator(".gamma-queue-kpi strong")).to_have_text(["8","3","2","1"])
        p1.click()
        expect(queue.locator("tbody tr")).to_have_count(8)
        blocked = queue.locator('[data-filter-field="status"][data-filter-value="BLOCKED"]')
        blocked.click()
        expect(queue.locator("tbody tr")).to_have_count(1)
        expect(queue.locator("tbody tr")).to_contain_text("BLOCKED")
        blocked.click()
        expect(queue.locator("tbody tr")).to_have_count(8)
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal page overflow with populated dashboard"
        page.locator("#operator-overview").evaluate("(el) => el.scrollIntoView({block:'start'})")
        first_row = queue.locator("tbody tr").first.bounding_box()
        assert first_row is not None, "Populated catalogue row has no layout"
        assert first_row["y"] >= 0 and first_row["y"] + first_row["height"] <= height, (
            f"First incident row must be visible at {width}x{height}: {first_row}"
        )
        expect(page.locator("#operator-overview > .gamma-safety")).to_be_visible()
        page.screenshot(path=str(out / f"gamma-noc-catalogue-fixture-{width}x{height}.png"), full_page=False)
        page.evaluate("clearPersistedOverview()")
        expect(queue.locator(".gamma-queue-kpi strong").first).to_have_text("—")
        expect(p1).to_be_disabled()
        # Presentation-only fixture: expose the selected-case workspace without
        # creating a backend Run, evidence, approval or recovery receipt.
        page.evaluate("""() => {
            document.getElementById("overview-identity").textContent = "RUN-0000000000000000";
            document.getElementById("overview-core-status").textContent = "CREATED";
            document.getElementById("overview-evidence-count").textContent = "0";
            document.getElementById("overview-content").hidden = false;
        }""")
        expect(page.locator("#noc-selected-run")).to_have_text("RUN-0000000000000000")
        expect(page.locator("#noc-selected-state")).to_have_text("CREATED")
        expect(page.locator("#noc-selected-evidence")).to_have_text("0")
        # Exercise only the actual presentation functions after the existing
        # validation of an explicitly fictitious, locally constructed receipt.
        page.evaluate("""() => {
            const nodes = [
                {node_id:"NODE-CI-FIXTURE-ROOT",depth:0},
                {node_id:"NODE-CI-FIXTURE-CACHE",depth:1},
                {node_id:"NODE-CI-FIXTURE-DB",depth:1},
                {node_id:"NODE-CI-FIXTURE-APP",depth:1},
                {node_id:"NODE-CI-FIXTURE-QUEUE",depth:1},
                {node_id:"NODE-CI-FIXTURE-USERS",depth:2}
            ];
            renderTwinScope(nodes,document.getElementById("overview-twin-levels"));
            const list=document.getElementById("overview-impact");
            for(const n of nodes){const li=document.createElement("li");li.textContent=n.node_id+" · depth "+n.depth;list.append(li);}
            document.getElementById("overview-impact-count").textContent=String(nodes.length);
            document.getElementById("overview-identity").textContent="RUN-0000000000000000 · INC-CI-INGEST-00000000000000000000000000000000";
            document.getElementById("overview-context-summary").textContent="FIXTURE VISUELLE · portée Twin et reçus IA fictifs · aucun backend ni diagnostic attesté · DENY";
            document.getElementById("overview-hypothesis").textContent="Rule-based hypothesis: INCIDENT_OBSERVED (fixture)";
            document.getElementById("overview-critic").textContent="Rule-based critic: SUPPORTED (fixture)";
            window.fixtureReview={
                classification:"SYNTHETIC_GAMMA_AI_RUNTIME_E27",production_authorized:false,tenant_acl_qualified:false,
                operational_decision:"DENY",review_id:"AI-"+"1".repeat(32),receipt_sha256:"2".repeat(64),
                run_ids:["RUN-0000000000000000","RUN-0000000000000001"],
                assessment:{classification:"SYNTHETIC_RAG_ADVISORY_E24",production_authorized:false,
                    operational_decision:"DENY",tenant_acl_qualified:false,root_cause:"UNKNOWN",confidence:null,
                    causality_established:false,model_independence_attested:false,context_sha256:"3".repeat(64),
                    rag_sha256:"4".repeat(64),state:"UNKNOWN",invocations:[],reference_reviews:{},
                    analyst:null,critic:null}
            };
            window.drawFixture=()=>{
                verifyAIReview(window.fixtureReview,window.fixtureReview.run_ids);
                renderOverviewAIcards(window.fixtureReview,document.getElementById("overview-ai-cards"));
                document.getElementById("overview-ai-scope").textContent="FIXTURE VISUELLE · reçu fictif, aucune inférence réelle · DENY";
            };
            window.drawFixture();
        }""")
        twin = page.locator("#overview-twin-levels")
        expect(twin.locator(".gamma-twin-metrics strong")).to_have_text(["1","5","2"])
        expect(twin.locator(".gamma-twin-level")).to_have_count(3)
        expect(twin.locator(".gamma-twin-truncated")).to_contain_text("+1")
        expect(page.locator("#overview-impact li")).to_have_count(6)
        cards = page.locator("#overview-ai-cards")
        expect(cards.locator(".gamma-model-state")).to_have_text(["NON INVOQUÉ","NON INVOQUÉ"])
        expect(cards.locator(".gamma-model-measures")).to_have_count(0)
        page.evaluate("""() => {
            const a=window.fixtureReview.assessment;
            const call=(role,model,latency,tokens)=>({
                role,model,latency_ms:latency,status:"VALIDATED",prompt_version:"E27_V1",
                request_count:1,retry_count:0,request_bytes:256,provider_identity_attested:false,
                cost:null,ttft_ms:null,usage_source:tokens?"provider_reported":"unavailable",
                prompt_tokens:tokens?120:null,completion_tokens:tokens?30:null,total_tokens:tokens?150:null
            });
            a.invocations=[call("ANALYST","fixture-analyst",1420,true),call("CRITIC","fixture-critic",803,false)];
            a.analyst={verdict:"SELECT_CANDIDATE",candidate_id:"C001",evidence_ids:["EVD-FIXTURE"],reference_ids:[]};
            a.critic={verdict:"CHALLENGE_CANDIDATE",candidate_id:"C001",evidence_ids:["EVD-FIXTURE"],reference_ids:[]};
            a.reference_reviews={ANALYST:{},CRITIC:{}};a.state="DISPUTED";window.drawFixture();
        }""")
        expect(cards.locator(".gamma-receipt-metrics strong")).to_have_text(["DISPUTED","UNKNOWN","Non disponible","2"])
        expect(cards.locator('[data-role="ANALYST"] .gamma-model-measures dd')).to_have_text(["1.42 s","150","0"])
        expect(cards.locator('[data-role="CRITIC"] .gamma-model-measures dd')).to_have_text(["803 ms","—","0"])
        expect(cards.locator('[data-role="CRITIC"] .gamma-model-verdict')).to_contain_text("CHALLENGE_CANDIDATE")
        page.locator(".gamma-journey [data-ux='1']").click()
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal overflow in investigation"
        page.locator(".gamma-studio-context").screenshot(path=str(out / f"gamma-diagnostic-fixture-{width}x{height}.png"))
        page.locator(".gamma-review-panel").screenshot(path=str(out / f"gamma-ai-review-fixture-{width}x{height}.png"))
        page.evaluate("""() => {
            const a=window.fixtureReview.assessment;
            a.invocations=a.invocations.slice(0,1);a.state="UNKNOWN";a.critic=null;
            a.analyst={verdict:"ABSTAIN",candidate_id:null,evidence_ids:[],reference_ids:[]};
            a.reference_reviews={ANALYST:{}};window.drawFixture();
        }""")
        expect(cards.locator('[data-role="ANALYST"] .gamma-model-verdict')).to_contain_text("Abstention explicite")
        expect(cards.locator('[data-role="CRITIC"] .gamma-model-state')).to_have_text("NON INVOQUÉ")
        expect(cards.locator('[data-role="CRITIC"] .gamma-model-measures')).to_have_count(0)
        page.evaluate("clearOverviewAI()")
        expect(cards).to_be_hidden()
        expect(cards.locator(".gamma-model-card")).to_have_count(0)
        evidence_drawer = page.locator(".gamma-evidence-drawer")
        expect(evidence_drawer).to_be_visible()
        expect(evidence_drawer).not_to_have_attribute("open", "")
        page.locator(".gamma-case-evidence-link").click()
        expect(evidence_drawer).to_have_attribute("open", "")
        menu = page.locator("header details")
        for button, target in (
            ("#overview-timeline-open", "#enterprise-workbench"),
            ("#overview-verify-open", "#e17-recovery"),
            ("#overview-hitl-open", "#dynamic-ingestion"),
        ):
            if button == "#overview-hitl-open":
                page.locator(".gamma-journey [data-ux='2']").click()
            expect(page.locator(target)).to_be_hidden()
            page.locator(button).click()
            expect(menu).to_have_attribute("open", "")
            expect(page.locator(target)).to_be_visible()
            menu.locator("summary").click()
            expect(page.locator(target)).to_be_hidden()
        page.locator(".gamma-journey [data-ux='2']").click()
        decision = page.locator(".gamma-action-panel")
        expect(decision.locator(".gamma-decision-readouts .gamma-action-readout")).to_have_count(3)
        expect(decision.locator("#e17-op-submit")).to_be_disabled()
        expect(decision.locator("#e17-op-approve")).to_be_disabled()
        decision.screenshot(path=str(out / f"gamma-decision-fixture-{width}x{height}.png"))
        page.locator(".gamma-noc-shortcuts a[href='#e17-recovery']").click()
        expect(menu).to_have_attribute("open", "")
        expect(page.locator("#e17-recovery")).to_be_visible()
        # A fictitious receipt passes the unchanged presentation validator,
        # without reading or mutating any backend. Label both rendered verdicts.
        page.evaluate("""() => {
            const a="RUN-0000000000000001",b="RUN-0000000000000002",hash="a".repeat(64),id="ACT-"+"b".repeat(32);
            const ref=n=>({evidence_id:"EVD-FIXTURE-"+n,payload_hash:hash});
            window.verifyFixture={
                classification:"SYNTHETIC_GAMMA_E17_VERIFIED_READBACK",operational_decision:"DENY",
                production_authorized:false,tenant_acl_qualified:false,core_business_stages_qualified:false,
                worker:{classification:"V3_E17_WORKER_RECEIPT_READBACK",run_id:a,operational_decision:"DENY",
                    production_authorized:false,core_business_stages_qualified:false,activities_completed:1,history_events:11,
                    action_receipt_sha256:hash,action_receipt:{classification:"SYNTHETIC_LAB_ACTION_RECEIPT",status:"SIMULATED",
                    operational_decision:"DENY",executed_on_host:false,production_authorized:false,receipt_id:id,
                    completed_at:"2026-01-01T10:00:00Z",binding:{run_id:a,workflow_id:a,context_sha256:hash,receipt_sha256:hash,
                    lab_action:{action:"RESET_LAB_HTTP_DELAY",resource:"NODE-CI-ROOT"}}}},
                verification:{classification:"SYNTHETIC_LAB_VERIFY",original_run_id:a,comparison_run_id:b,
                    action_receipt_id:id,action_receipt_sha256:hash,production_authorized:false,operational_decision:"DENY",
                    causality_established:false,status:"RECOVERED",original_evidence:[ref(1),ref(2)],comparison_evidence:[ref(3)],
                    measurements:{classification:"MEASURED_LAB_RECOVERY_COMPARISON",causality_established:false,
                        production_authorized:false,operational_decision:"DENY",baseline_ms:10,incident_ms:120,
                        recovery_ms:11,within_baseline_tolerance:true}}
            };
            window.drawVerifyFixture=(recovered)=>{
                resetE17();const d=window.verifyFixture,v=d.verification;
                v.status=recovered?"RECOVERED":"NOT_RECOVERED";
                v.measurements.recovery_ms=recovered?11:150;v.measurements.within_baseline_tolerance=recovered;
                document.getElementById("e17-original").value=a;document.getElementById("e17-comparison").value=b;
                renderE17(d,a,b);
                document.getElementById("e17-state").textContent=v.status+" · FIXTURE VISUELLE · aucun backend ni mesure attestée · DENY";
            };
            window.drawVerifyFixture(true);
        }""")
        verify = page.locator("#e17-recovery")
        proof = verify.locator(".gamma-verify-proof")
        expect(verify.locator("#e17-state")).to_have_attribute("data-verdict","RECOVERED")
        expect(verify.locator("#e17-after")).to_have_text("11.000 ms")
        expect(verify.locator(".gamma-verify-deltas dd")).to_have_text(["-109.000 ms","-90.8%","+1.000 ms"])
        expect(proof).to_be_visible()
        expect(proof).not_to_have_attribute("open","")
        expect(verify.locator("#e17-proof")).to_be_hidden()
        expect(verify.locator("#e17-proof")).to_contain_text("EVD-FIXTURE-3")
        proof.locator("summary").click()
        expect(verify.locator("#e17-proof")).to_be_visible()
        proof.locator("summary").click()
        chart = verify.locator("#e17-chart").bounding_box()
        operation = verify.locator("#e17-operation-summary").bounding_box()
        assert chart and operation and abs(chart["y"]-operation["y"]) <= 2 and operation["x"] > chart["x"], "Verify chart and receipt must be aligned on desktop"
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal overflow in Verify"
        verify.screenshot(path=str(out / f"gamma-verify-recovered-fixture-{width}x{height}.png"))
        page.evaluate("window.drawVerifyFixture(false)")
        expect(verify.locator("#e17-state")).to_have_attribute("data-verdict","NOT_RECOVERED")
        expect(verify.locator("#e17-after")).to_have_text("150.000 ms")
        expect(verify.locator(".gamma-verify-deltas dd")).to_have_text(["+30.000 ms","+25.0%","+140.000 ms"])
        verify.screenshot(path=str(out / f"gamma-verify-not-recovered-fixture-{width}x{height}.png"))
        proof.locator("summary").click()
        expect(verify.locator("#e17-proof")).to_be_visible()
        page.locator("#e17-comparison").fill("RUN-0000000000000003")
        expect(proof).to_be_hidden()
        expect(verify.locator("#e17-proof")).to_be_empty()
        expect(verify.locator("#e17-state")).not_to_have_attribute("data-verdict","NOT_RECOVERED")
        expect(verify.locator("#e17-chart")).to_be_hidden()
        expect(verify.locator(".gamma-verify-deltas dd")).to_have_count(0)
        page.evaluate("""() => {
            const d=window.verifyFixture;
            let rejected=false;
            try{renderE17(d,"RUN-0000000000000003",d.verification.comparison_run_id)}catch(_){rejected=true}
            if(!rejected)throw Error("foreign fixture accepted");
            document.getElementById("e17-original").value="";
            document.getElementById("e17-comparison").value="";
            resetE17();
        }""")
        expect(proof).to_be_hidden()
        menu.locator("summary").click()
        # Chronology fixture: genuine renderer + source-provenance validator,
        # no network traffic and no invented event order.
        page.locator("#overview-timeline-open").click()
        timeline = page.locator("#enterprise-timeline")
        page.evaluate("""() => {
            const a=(i,at,extra)=>({event_id:"FIXTURE-"+i,evidence_id:"EVD-FIXTURE-"+i,
                payload_hash:"c".repeat(64),source:"fixture-source",resource:"NODE-CI-FIXTURE",
                ...(at?{occurred_at:at}:{}),...extra});
            renderSignalTimeline({run_id:"RUN-0000000000000000",root:"NODE-CI-FIXTURE",timeline:[
                a(4,null,{message:"Observation synthétique sans horodatage source"}),
                a(3,"2026-01-01T10:02:00Z",{scenario:{classification:"MODEL_GENERATED",scenario_id:"fixture",metric:"latency",unit:"ms",phase:"incident",tick:2,value:120}}),
                a(1,"2026-01-01T10:00:00Z",{measurement:{classification:"MEASURED_SYNTHETIC_LAB"},message:"HTTP fixture"}),
                a(2,"2026-01-01T10:01:00Z",{telemetry:{classification:"MEASURED_ISOLATED_WORKLOAD"},message:"Workload fixture"})
            ]});
            document.getElementById("timeline-state").textContent="FIXTURE VISUELLE · 4 signaux fictifs · aucun backend · DENY";
        }""")
        expect(timeline.locator(".gamma-timeline-summary strong")).to_have_text(["4","1","1","1","1"])
        expect(timeline.locator("#timeline-signals li").first).to_contain_text("2026-01-01T10:00:00Z")
        expect(timeline.locator("#timeline-signals li").last).to_contain_text("Time unspecified")
        modeled=timeline.locator('.gamma-timeline-summary button[data-kind="MODELED SCENARIO"]')
        modeled.click()
        expect(modeled).to_have_attribute("aria-pressed","true")
        expect(modeled).to_be_focused()
        expect(timeline.locator("#timeline-signals li:visible")).to_have_count(1)
        expect(timeline.locator("#timeline-signals li:visible")).to_contain_text("Modeled — not measured")
        expect(timeline.locator(".gamma-timeline-summary strong")).to_have_text(["4","1","1","1","1"])
        timeline.locator('.gamma-timeline-summary button[data-kind=""]').click()
        expect(timeline.locator("#timeline-signals li:visible")).to_have_count(4)
        assert page.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth + 2"), "Horizontal overflow in timeline"
        timeline.screenshot(path=str(out / f"gamma-timeline-fixture-{width}x{height}.png"))
        page.evaluate("resetSignalTimeline()")
        expect(timeline.locator(".gamma-timeline-summary")).to_be_hidden()
        expect(timeline.locator("#timeline-signals li")).to_have_count(0)
        menu.locator("summary").click()
        # Presentation-only archived Learn case, explicitly labelled. Its
        # measurement description uses the existing HTTP reference validator.
        page.locator(".gamma-journey [data-ux='4']").click()
        learn = page.locator(".gamma-learn-panel")
        page.evaluate("""() => {
            const run="RUN-0000000000000000",c={case_id:"LEARN-"+"d".repeat(64),source_run_id:run,
            comparison_run_id:"RUN-0000000000000002",action:"RESET_LAB_HTTP_DELAY",scope:"NODE-CI-FIXTURE",
            measurements:{within_baseline_tolerance:true,recovery_ms:11},original_evidence:[],comparison_evidence:[]};
            const wrap=document.getElementById("overview-memory-cases");
            wrap.replaceChildren(renderLearnReferenceCard({case:c,case_sha256:"e".repeat(64)},describeMeasuredMemory(c),run));
            wrap.hidden=false;
            document.getElementById("overview-memory-state").textContent="FIXTURE VISUELLE · référence fictive, aucun cas appris attesté · DENY";
        }""")
        expect(learn.locator(".gamma-learn-metric")).to_have_text("11.00 ms after action")
        expect(learn.locator('.gamma-learn-runs [data-selected="true"]')).to_contain_text("RUN-0000000000000000")
        expect(learn.locator(".gamma-learn-card details")).not_to_have_attribute("open","")
        learn.locator(".gamma-learn-card summary").click()
        expect(learn.locator(".gamma-learn-card pre")).to_contain_text("LEARN-"+"d"*64)
        learn.locator(".gamma-learn-card summary").click()
        learn.screenshot(path=str(out / f"gamma-learn-fixture-{width}x{height}.png"))
        page.evaluate("""() => {const root=document.getElementById("overview-memory-cases");root.replaceChildren();root.hidden=true;}""")
        expect(learn.locator(".gamma-learn-card")).to_have_count(0)
        # The presentation fixture has not set the real selectedDynamicRun.
        expect(page.locator("#e17-original")).to_have_value("")
        expect(page.locator("#e17-state")).to_contain_text("UNKNOWN / DENY")
        page.evaluate("""() => {
            document.getElementById("overview-content").hidden = true;
        }""")
        expect(page.locator("#noc-selected-run")).to_have_text("À sélectionner")
        expect(page.locator("#noc-selected-evidence")).to_have_text("—")
        page.close()
    browser.close()
print(f"PASS static Chromium GAMMA UI smoke, scoped catalogue, navigation and screenshots: {out}")

