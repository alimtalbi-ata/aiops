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

