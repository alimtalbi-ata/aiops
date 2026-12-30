"""Browser regression for persisted E35 SRE readback; no live inference."""
from pathlib import Path
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "Install Playwright in the test venv")
class GammaSreBrowserTests(unittest.TestCase):
    def test_full_gamma_routing_page(self):
        from http_demo import server
        from threading import Thread
        from playwright.sync_api import expect
        with server() as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    try:
                        for width, height in ((1920, 1080), (1440, 900)):
                            page = browser.new_page(viewport={"width": width, "height": height})
                            errors = []
                            page.on("pageerror", lambda error: errors.append(str(error)))
                            try:
                                page.goto("http://127.0.0.1:%d/" % http.server_port)
                                # The operator workspace intentionally hides technical panels.
                                # Open the existing disclosure through the normal user interaction.
                                page.locator("header details > summary").first.click()
                                panel = page.locator("#dgx-routing-state")
                                expect(panel).to_be_visible()
                                expect(panel).to_have_text("Routage DGX désactivé.")
                                with page.expect_response(lambda response:
                                        response.url.endswith("/api/v1/ai-runtime/status")
                                        and response.status == 200):
                                    page.locator("#dgx-routing-refresh").click()
                                expect(panel).to_have_text("Routage DGX désactivé.")
                                expect(page.locator("#ai-runtime-review")).to_be_disabled()
                                self.assertFalse(errors, errors)
                                self.assertTrue(page.evaluate(
                                    "document.documentElement.scrollWidth <= innerWidth"))
                            finally:
                                page.close()
                    finally:
                        browser.close()
            finally:
                http.shutdown()
                thread.join(3)

    def test_dgx_fallback_receipts(self):
        html = Path(__file__).with_name("operator.html").read_text()
        start = html.index("function invocationDetails")
        end = html.index("function verifyAIReview", start)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                page.add_script_tag(content=html[start:end])
                page.evaluate("""() => {
                    const primary="nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4";
                    const base={role:"ANALYST",model:primary,prompt_version:"E25_V5",
                        status:"UNAVAILABLE_OR_INVALID",request_count:null,
                        request_bytes:null,latency_ms:null,retry_count:0,cost:null,
                        ttft_ms:null,provider_identity_attested:false,usage_source:"unavailable",
                        prompt_tokens:null,completion_tokens:null,total_tokens:null,
                        reason:"CALLER_DEADLINE_OR_BUSY"};
                    const {reason,...normal}=base;
                    const final={...normal,model:"qwen2.5:0.5b-instruct",
                        status:"VALIDATED",request_count:1,request_bytes:128,latency_ms:25};
                    const routed={...final,dgx_attempt:base};
                    const output=invocationDetails(routed).join(" ");
                    if(!output.includes(primary)||!output.includes(final.model)||
                       !output.includes("CALLER_DEADLINE_OR_BUSY")||
                       !output.includes("indisponibles")||!output.includes("25 ms"))
                        throw Error("fallback trace missing");
                    invocationDetails({...base,model:final.model,dgx_attempt:base});
                    if(!invocationDetails({...final,dgx_attempt:null}).join(" ").includes("Aucune tentative"))
                        throw Error("missing primary");
                    invocationDetails(final);
                    // Shared Qwen is allowed for each distinct role, including offline replay.
                    for(const role of ["ANALYST","CRITIC"]){
                        const shared={...final,role,model:"qwen3.5:9b"};
                        const attempt={...base,role};
                        for(const primary of [attempt,null]){
                            const text=invocationDetails({...shared,dgx_attempt:primary}).join(" ");
                            if(!text.includes(role)||!text.includes(shared.model))
                                throw Error("shared Qwen fallback trace missing");
                        }
                    }
                    const reject=value=>{
                        let rejected=false;
                        try{invocationDetails(value);}catch(e){rejected=true;}
                        if(!rejected)throw Error("invalid receipt accepted");
                    };
                    reject(base);
                    reject({...routed,model:"qwen2.5:7b-instruct"});
                    reject({...routed,model:"qwen3.5:9b-other"});
                    reject({...routed,model:"qwen3.5:9b",role:"OTHER"});
                    reject({...base,model:"qwen3.5:9b",role:"constructor",dgx_attempt:null});
                    reject({...routed,model:"qwen3.5:9b",prompt_version:"E25_V4"});
                    reject({...routed,model:"qwen3.5:9b",dgx_attempt:{...base,role:"CRITIC"}});
                    reject({...routed,dgx_attempt:{...base,role:"CRITIC"}});
                    reject({...routed,dgx_attempt:{...base,status:"VALIDATED"}});
                    reject({...routed,dgx_attempt:{...base,latency_ms:0}});
                    reject({...routed,dgx_attempt:{...base,reason:"OTHER"}});
                }""")
            finally:
                browser.close()

    def test_dgx_routing_panel(self):
        html = Path(__file__).with_name("operator.html").read_text()
        start = html.index("function renderDgxRouting")
        end = html.index('$("dgx-routing-refresh").addEventListener', start)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                page.set_content('<p id="dgx-routing-state"></p>')
                page.evaluate("window.$ = id => document.getElementById(id)")
                page.add_script_tag(content=html[start:end])
                page.evaluate("""() => {
                    const d={enabled:true,dgx_routing:{enabled:true,
                        breaker:{state:"CLOSED",consecutive_failures:0,in_flight:false},
                        policy:{timeout_seconds:60,failure_threshold:3,recovery_seconds:60}}};
                    const output=()=>$("dgx-routing-state").textContent;
                    for(const state of ["CLOSED","OPEN","HALF_OPEN"]){
                        d.dgx_routing.breaker.state=state;
                        d.dgx_routing.breaker.consecutive_failures=state==="CLOSED"?0:3;
                        d.dgx_routing.breaker.in_flight=state==="HALF_OPEN";
                        renderDgxRouting(d);
                        if(!output().startsWith(state+" ·") ||
                           !output().includes("en cours : "+(state==="HALF_OPEN"?"oui":"non")))
                            throw Error("routing state");
                    }
                    const reject = value => {
                        let rejected=false;
                        try {renderDgxRouting(value);} catch(e){rejected=true;}
                        if(!rejected || output()!=="État non renseigné.")
                            throw Error("invalid routing accepted");
                    };
                    reject({...d,enabled:false});
                    reject({...d,dgx_routing:{...d.dgx_routing,
                        breaker:{state:"OPEN",consecutive_failures:0,in_flight:false}}});
                    reject({...d,dgx_routing:{...d.dgx_routing,
                        policy:{...d.dgx_routing.policy,timeout_seconds:1}}});
                    renderDgxRouting({enabled:true});
                    if(output()!=="État non renseigné.")throw Error("legacy");
                    renderDgxRouting({enabled:true,dgx_routing:{
                        enabled:false,breaker:null,policy:null}});
                    if(output()!=="Routage DGX désactivé.")throw Error("disabled");
                }""")
            finally:
                browser.close()

    def test_dgx_telemetry_attempts(self):
        html = Path(__file__).with_name("operator.html").read_text()
        start = html.index("function renderTelemetry")
        end = html.index('$("ai-telemetry-read").addEventListener', start)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                page.set_content('<div id="ai-telemetry-result"></div>'
                                 '<div id="ai-decision-list"></div>'
                                 '<div id="ai-telemetry-state"></div>')
                page.evaluate("""() => {
                    window.$ = id => document.getElementById(id);
                    window.assessmentHash = x => /^[a-f0-9]{64}$/.test(x);
                }""")
                page.add_script_tag(content=html[start:end])
                page.evaluate("""() => {
                    const ids=["RUN-AAAAAAAAAAAAAAAA","RUN-BBBBBBBBBBBBBBBB"];
                    const hash="a".repeat(64);
                    const group=(role,model,validated)=>({
                        role,model,prompt_version:"E24_V1",invocations:1,
                        validated,usage_reported_count:0,latency_p50_ms:60,
                        latency_p95_ms:60,cost:null,ttft_ms:null,
                        prompt_tokens:null,completion_tokens:null,total_tokens:null,
                        reported_partial_total_tokens:null});
                    const d={classification:"SYNTHETIC_GAMMA_AI_TELEMETRY_E26",
                        production_authorized:false,operational_decision:"DENY",
                        tenant_acl_qualified:false,run_ids:ids,review_count:1,
                        invocation_count:4,state:"AVAILABLE",
                        reviews:[{review_id:"AI-"+"a".repeat(32),run_ids:ids,
                            state:"DISPUTED",context_sha256:hash,receipt_sha256:hash,
                            recorded_at:"2026-12-27T00:00:00Z"}],
                        groups:[group("ANALYST","dgx",0),group("ANALYST","llama-a",1),
                            group("CRITIC","dgx",0),group("CRITIC","llama-c",1)]};
                    renderTelemetry(d,ids);
                    const panel=$("ai-telemetry-result");
                    const cards=[...panel.querySelectorAll("article")];
                    if(cards.length!==4 || !cards.every((card,i)=>
                        card.querySelector("h4").textContent===
                        d.groups[i].role+" · "+d.groups[i].model))
                        throw Error("model card identity");
                    if(!panel.querySelector("details pre").textContent.includes("Invocations: 4")
                        || !panel.textContent.includes("circuit breaker non renseignés"))
                        throw Error("historical trace or scope missing");

                    if(!$("ai-telemetry-result").textContent.includes("Invocations: 4")
                        || !$("ai-telemetry-state").textContent.includes("DENY"))
                        throw Error("four attempts not rendered");
                    const reject = value => {
                        let rejected=false;
                        try {renderTelemetry(value,ids);} catch (_) {rejected=true;}
                        if(!rejected) throw Error("invalid telemetry accepted");
                    };
                    reject({...d,invocation_count:3});
                    reject({...d,invocation_count:5,groups:[...d.groups,
                        group("CRITIC","unexpected",0)]});
                    reject({...d,production_authorized:true});
                    reject({...d,groups:[d.groups[0],d.groups[0],...d.groups.slice(2)]});
                    const unavailable={...d.groups[0],latency_p50_ms:null,latency_p95_ms:null,
                        status_counts:{VALIDATED:0,REJECTED:0,UNAVAILABLE_OR_INVALID:1}};
                    const replace=g=>({...d,groups:[g,...d.groups.slice(1)]});
                    renderTelemetry(replace(unavailable),ids);
                    if(!panel.textContent.includes("P50 : indisponible") ||
                        !panel.textContent.includes("P95 : indisponible") || panel.textContent.includes("null ms"))
                        throw Error("unmeasured latency");
                    reject(replace({...unavailable,latency_p95_ms:10}));
                    reject(replace({...unavailable,validated:1}));
                    reject(replace({...unavailable,status_counts:undefined}));
                    reject(replace({...unavailable,status_counts:{VALIDATED:0,REJECTED:1,UNAVAILABLE_OR_INVALID:0}}));
                }""")
            finally:
                browser.close()

    def test_operator_decision_hd(self):
        """Real HTTP legacy and restored SRE reads before client-only fixtures."""
        from contextlib import ExitStack
        import os
        import tempfile
        from threading import Thread
        from ai_invocation_ledger import InvocationLedger
        from enterprise_context import digest
        from http_demo import server
        from playwright.sync_api import expect
        from sre_skill_candidate import candidate
        from test_e35_sre_readback import scenario_fixture, seed_scope

        with tempfile.TemporaryDirectory() as root:
            ledger = InvocationLedger(root)
            ids, review_id = scenario_fixture(ledger)
            with server(enterprise_clock=ledger.clock) as http, sync_playwright() as pw, ExitStack() as cleanup:
                thread = Thread(target=http.serve_forever, daemon=True)
                thread.start()
                cleanup.callback(thread.join, 5)
                cleanup.callback(http.shutdown)
                browser = pw.chromium.launch()
                try:
                    page = browser.new_page(viewport={"width": 1920, "height": 1080})
                    base = "http://127.0.0.1:%d" % http.server_port
                    page.goto(base + "/")
                    page.locator("header details > summary").first.click()
                    page.locator("#ai-telemetry-runs").fill(",".join(ids))
                    telemetry_url = base + "/api/v1/ai-telemetry"
                    with page.expect_response(telemetry_url) as telemetry:
                        page.locator("#ai-telemetry-read").click()
                    self.assertEqual(telemetry.value.status, 200)
                    snapshot = telemetry.value.json()
                    read = page.get_by_role("button", name="Read decision " + review_id, exact=True)
                    result = page.locator("#ai-decision-result")
                    state = page.locator("#ai-decision-state")
                    url = base + "/api/v1/ai-decision"
                    with page.expect_response(url) as legacy:
                        read.click()
                    self.assertEqual(legacy.value.status, 200)
                    expect(result).to_contain_text("avis historique")

                    # Prepare the synthetic projection for both HTTP and client checks.
                    reply = legacy.value.json()
                    decision = reply["decision"]
                    resource = "NODE-CI-ENT-K8S-PAR"
                    doc = candidate(resource)
                    binding = dict(run_id=ids[0], reference_id=doc["id"], sha256=doc["sha256"])
                    cid = "REF-" + digest(binding)
                    decision["analyst"]["reference_ids"] = [cid]
                    decision["sre_references"] = [dict(
                        binding, citation_id=cid, resource=resource, version=1, observed_evidence=False,
                        model_reviews={"ANALYST": "APPLICABLE_CHECK", "CRITIC": "UNCERTAIN"})]
                    reply["decision_sha256"] = digest(decision)
                    # No route interception here. Restore a synthetic SQLite handoff,
                    # then remove its projection while keeping the pinned citation.
                    from contextlib import closing
                    import json
                    with tempfile.TemporaryDirectory() as staging, closing(ledger.clock.connect()) as db:
                        staged = InvocationLedger(staging)
                        with closing(staged.clock.connect()) as src:
                            db.backup(src)
                            self.assertEqual(seed_scope(staged.clock, order="dependency_first")["run_ids"], ids)
                            update = "UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?"
                            src.execute(update, (json.dumps(decision), digest(decision), review_id))
                            src.commit()
                            src.backup(db)
                        with page.expect_response(url) as stored:
                            read.click()
                        self.assertEqual(stored.value.status, 200)
                        self.assertEqual(stored.value.json()["decision"], decision)
                        expect(result.locator(".decision-sre")).to_contain_text("UNCERTAIN")
                        damaged = dict(decision)
                        del damaged["sre_references"]
                        db.execute(update, (json.dumps(damaged), digest(damaged), review_id))
                        db.commit()
                        before = list(db.iterdump())
                        page.evaluate("""() => {
                            window.__e35Refusal = null;
                            const original = window.fetch;
                            window.fetch = async (...args) => {
                                const response = await original(...args);
                                if (response.url.endsWith("/api/v1/ai-decision")
                                    && response.status === 503) {
                                    window.__e35Refusal = await response.clone().json();
                                    window.fetch = original;
                                }
                                return response;
                            };
                        }""")
                        with page.expect_response(url) as refused:
                            read.click()
                        self.assertEqual(refused.value.status, 503)
                        page.wait_for_function(
                            "window.__e35Refusal !== null", timeout=5000)
                        self.assertEqual(
                            page.evaluate("window.__e35Refusal.policy"), "DENY")
                        expect(state).to_contain_text("UNKNOWN / DENY")
                        expect(result).to_be_empty()
                        self.assertEqual(list(db.iterdump()), before)
                        if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("V3_ROOT"):
                            out = Path(os.environ["V3_ROOT"]) / "bom" / "navigation"
                            if out.is_dir():
                                state.evaluate("el => el.scrollIntoView({block:'center'})")
                                page.screenshot(path=out / "e35-sre-http-deny-1920x1080.png")

                    # Isolate the existing client guards from backend refusal.
                    page.route(url, lambda route: route.fulfill(json=reply))
                    read.click()
                    expect(result.locator(".decision-sre")).to_contain_text("UNCERTAIN")
                    expect(result.locator(".decision-evidence")).not_to_contain_text(doc["id"])
                    expect(result.locator("button")).to_have_count(0)
                    state.evaluate("el => el.scrollIntoView({block:'start'})")
                    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("V3_ROOT"):
                        out = Path(os.environ["V3_ROOT"]) / "bom" / "navigation"
                        if out.is_dir():
                            page.screenshot(path=out / "e35-sre-fixture-1920x1080.png")
                    decision["critic"]["candidate_id"] = "HC-" + "f"*24
                    reply["decision_sha256"] = digest(decision)
                    read.click()
                    expect(state).to_contain_text("UNKNOWN / DENY")
                    expect(result).to_be_empty()

                    # Match the selected review state too, so the envelope guard
                    # cannot mask a missing Critic. All following replies are fixtures.
                    self.assertEqual(snapshot["reviews"][0]["review_id"], review_id)
                    snapshot["reviews"][0]["state"] = decision["state"] = "DISPUTED"
                    page.route(telemetry_url, lambda route: route.fulfill(json=snapshot))
                    page.locator("#ai-telemetry-read").click()
                    expect(page.locator("#ai-telemetry-result")).to_contain_text("DISPUTED")
                    critic = decision["critic"]
                    critic["candidate_id"] = decision["analyst"]["candidate_id"]
                    reviews = decision["sre_references"][0]["model_reviews"]
                    abstain = dict(verdict="ABSTAIN", candidate_id=None, evidence_ids=[], reference_ids=[])
                    for verdict, invalid in (("AGREE_CANDIDATE", None), ("CHALLENGE_CANDIDATE", abstain)):
                        decision["critic"] = dict(critic, verdict=verdict)
                        reviews["CRITIC"] = "NOT_APPLICABLE"
                        reply["decision_sha256"] = digest(decision)
                        read.click()
                        expect(result.locator(".decision-summary")).to_contain_text("DISPUTED")
                        expect(result.locator(".decision-role").nth(1)).to_contain_text(verdict)
                        expect(result.locator(".decision-sre")).to_contain_text("NOT_APPLICABLE")
                        decision["critic"] = invalid
                        del reviews["CRITIC"]
                        reply["decision_sha256"] = digest(decision)
                        read.click()
                        expect(state).to_contain_text("UNKNOWN / DENY")
                        expect(result).to_be_empty()
                    # A server refusal must clear a previously visible decision.
                    decision["critic"] = critic
                    reviews["CRITIC"] = "NOT_APPLICABLE"
                    reply["decision_sha256"] = digest(decision)
                    read.click()
                    expect(result.locator(".decision-sre")).to_contain_text("NOT_APPLICABLE")
                    page.unroute(url)
                    page.route(url, lambda route: route.fulfill(status=503, body=""))
                    with page.expect_response(url) as denied:
                        read.click()
                    self.assertEqual(denied.value.status, 503)
                    expect(state).to_contain_text("UNKNOWN / DENY")
                    expect(result).to_be_empty()
                finally:
                    browser.close()

    def test_readback(self):
        html = Path(__file__).with_name("operator.html").read_text()
        start = html.index("let telemetryGeneration=0,decisionGeneration=0;")
        end = html.index("function renderTelemetry", start)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for width, height in [(1920, 1080), (1440, 900)]:
                    with self.subTest(width=width, height=height):
                        page = browser.new_page(viewport=dict(width=width, height=height))
                        try:
                            # A secure browser context for Web Crypto, with no external traffic.
                            page.route("https://gamma.invalid/**",
                                       lambda route: route.fulfill(content_type="text/html", body="<html></html>"))
                            page.goto("https://gamma.invalid/")
                            page.set_content("""
                            <div id="ai-decision-state"></div>
                            <div id="ai-decision-result"></div>
                            <div id="ai-telemetry-result"></div>
                            <div id="ai-telemetry-state"></div>
                            <div id="ai-decision-list"></div>
                            <input id="ai-telemetry-runs">
                            <input id="assessment-runs">
                            <button id="clear"></button>
                            <button id="ai-telemetry-use-assessment"></button>
                            """)
                            page.evaluate("""() => {
                              window.$ = id => document.getElementById(id);
                              window.assessmentHash = x =>
                                typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
                              window.validString = x =>
                                typeof x === "string" && x.length > 0;
                            }""")
                            page.add_script_tag(content=html[start:end])
                            page.evaluate("""async () => {
                              const hash = "a".repeat(64), cid = "REF-4091d1c18660d5b897de7cf55a1513a336503a20d7c1faa74f837247af766933";
                              const pinned = "dc2c23998bda7ce4d7d3ab9d257b818638328a47d65eb0a17c4fc5497c3187cc";
                              const review = {
                                review_id: "AI-" + "a".repeat(32),
                                receipt_sha256: hash, context_sha256: hash,
                                state: "UNKNOWN",
                                run_ids: ["RUN-AAAAAAAAAAAAAAAA", "RUN-BBBBBBBBBBBBBBBB"]
                              };
                              const safety = {production_authorized:false,
                                action_authorized:false, operational_decision:"DENY"};
                              const decision = {...review, ...safety,
                                classification:"SYNTHETIC_AI_DECISION_HANDOFF",
                                observed_evidence:[],
                                analyst:{verdict:"SELECT_CANDIDATE",candidate_id:"C1",
                                  evidence_ids:[],reference_ids:[]},
                                critic:{verdict:"CHALLENGE_CANDIDATE",candidate_id:"C1",
                                  evidence_ids:[],reference_ids:[]}};
                              const ref = {citation_id:cid,reference_id:"SRE-K8S-TRIAGE-001",
                                run_id:review.run_ids[0],resource:"NODE-CI-ENT-K8S-PAR",
                                sha256:pinned,version:1,observed_evidence:false,
                                model_reviews:{ANALYST:"APPLICABLE_CHECK",CRITIC:"UNCERTAIN"}};
                              const calls = [];
                              window.fetch = async (url, options) => {
                                calls.push([url,options.method]);
                                return {ok:true,json:async()=>({...review,...safety,
                                  classification:"SYNTHETIC_GAMMA_AI_DECISION_READBACK",
                                  decision_sha256:hash,inference_performed:false,
                                  tenant_acl_qualified:false,decision})};
                              };
                              const check = (ok,label) => {if(!ok)throw Error(label);};
                              const output = () => $("ai-decision-result").textContent;
                              const state = () => $("ai-decision-state").textContent;
                              await readPersistedDecision(review);
                              check(output().includes("avis historique"),"legacy");
                              check(state().includes("no new inference"),"legacy state");
                              decision.sre_references=[];
                              await readPersistedDecision(review);
                              check(output().includes("Aucune référence SRE enregistrée"),"empty");
                              decision.analyst.reference_ids=[cid];
                              decision.sre_references=[ref];
                              await readPersistedDecision(review);
                              check(output().includes("SRE-K8S-TRIAGE-001"),"SRE identity");
                              const panel=$("ai-decision-result");
                              for(const selector of [".decision-evidence",".decision-sre",".decision-learn"]){
                                check(panel.querySelectorAll(selector).length===1,selector);
                              }
                              check(panel.querySelectorAll(".decision-sre article").length===1,"SRE card");

                              check(output().includes("ANALYST SRE: APPLICABLE_CHECK"),"Analyst");
                              check(output().includes("CRITIC SRE: UNCERTAIN"),"Critic");
                              check(state().includes("no new inference"),"readback");
                              ref.observed_evidence=true;
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"evidence");
                              ref.observed_evidence=false;
                              ref.model_reviews.ANALYST="UNCERTAIN";
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"verdict");
                              ref.model_reviews.ANALYST="APPLICABLE_CHECK";
                              decision.sre_references=[ref,ref];
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"duplicate");
                              check(calls.length===6 && calls.every(c =>
                                c[0]==="/api/v1/ai-decision" && c[1]==="POST"),"network");
                              decision.sre_references=[ref];
                              delete ref.model_reviews.CRITIC;
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"missing Critic review");
                              ref.model_reviews.CRITIC="NOT_APPLICABLE";
                              await readPersistedDecision(review);
                              check(output().includes("CRITIC SRE: NOT_APPLICABLE"),"explicit negative");
                              delete ref.model_reviews.CRITIC;
                              decision.critic={verdict:"ABSTAIN",candidate_id:null,evidence_ids:[],reference_ids:[]};
                              await readPersistedDecision(review);
                              check(output().includes("CRITIC: ABSTAIN") && output().includes("Policy DENY"),"abstention");
                              check(calls.length===9 && calls.every(c =>
                                c[0]==="/api/v1/ai-decision" && c[1]==="POST"),"read only");
                              ref.sha256="c".repeat(64);
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"scope digest");
                              ref.sha256=pinned;
                              ref.citation_id="REF-"+hash;
                              decision.analyst.reference_ids=[ref.citation_id];
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"forged citation");
                              ref.citation_id=cid;
                              decision.analyst.reference_ids=[cid];
                              ref.run_id=review.run_ids[1];
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"rebound Run");
                              ref.run_id=review.run_ids[0];
                              const verify=verifySreBinding;
                              try {
                                verifySreBinding=async ref=>{
                                  resetTelemetry("UNKNOWN / DENY — selection changed");
                                  await verify(ref);
                                };
                                await readPersistedDecision(review);
                                check(output()==="" && state()==="No review selected / DENY","stale digest");
                              } finally { verifySreBinding=verify; }
                              check(calls.length===13 && calls.every(c =>
                                c[0]==="/api/v1/ai-decision" && c[1]==="POST"),"read only binding");
                              const abstaining=decision.critic;
                              decision.critic={verdict:"CHALLENGE_CANDIDATE",candidate_id:"C1",
                                evidence_ids:["E2","E1"],reference_ids:[]};
                              ref.model_reviews.CRITIC="NOT_APPLICABLE";
                              decision.observed_evidence=review.run_ids.map((run_id,i)=>({
                                run_id,incident_id:"INC-"+i,evidence_id:"E"+(i+1),payload_hash:hash}));
                              decision.analyst.evidence_ids=["E1","E2"];
                              await readPersistedDecision(review);
                              check(output().includes("CHALLENGE_CANDIDATE") && output().includes("NOT_APPLICABLE"),"valid disagreement");
                              const valid=structuredClone(decision);
                              for(const [name,alter] of [
                                ["different candidate",d=>d.critic.candidate_id="C2"],
                                ["missing evidence",d=>d.critic.evidence_ids.pop()],
                                ["duplicate citation",d=>d.analyst.reference_ids.push(cid)],
                                ["duplicate evidence",d=>d.analyst.evidence_ids=["E1","E1"]],
                                ["missing Analyst",d=>d.analyst=null],
                                ["null candidate",d=>d.critic.candidate_id=null]
                              ]){
                                Object.assign(decision,structuredClone(valid));
                                alter(decision);
                                await readPersistedDecision(review);
                                check(output()==="" && state().includes("UNKNOWN / DENY"),name);
                              }
                              check(calls.length===20 && calls.every(c =>
                                c[0]==="/api/v1/ai-decision" && c[1]==="POST"),"read only refusals");
                              decision.analyst=valid.analyst;
                              decision.analyst.evidence_ids=[];
                              decision.observed_evidence=[];
                              decision.critic=abstaining;
                              delete ref.model_reviews.CRITIC;
                              decision.sre_references=[];
                              await readPersistedDecision(review);
                              check(state().includes("citations RAG non détaillées") && !state().includes("verified"),"opaque citation");
                              const pod={...ref,resource:"NODE-CI-ENT-POD-PAY",
                                sha256:"a4ae3b508e665f5b9814836dfdd801ed993014ac7ee361eeddd17fc597d5e075"};
                              const raw=JSON.stringify({reference_id:pod.reference_id,run_id:pod.run_id,sha256:pod.sha256});
                              const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw));
                              pod.citation_id="REF-"+Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
                              decision.sre_references=[ref,pod];
                              decision.analyst.reference_ids=[cid,pod.citation_id];
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"two scopes on one Run");
                              decision.sre_references=[ref];
                              decision.analyst.reference_ids=[cid];
                              await readPersistedDecision(review);
                              check(output().includes("SRE-K8S-TRIAGE-001") && state().includes("association Run/ressource non attestée"),"scope limit");
                              $("ai-telemetry-runs").value=review.run_ids.join(",");
                              window.dispatchEvent(new Event("pagehide"));
                              check(output()==="" && $("ai-telemetry-runs").value==="" &&
                                state()==="No review selected / DENY","page exit");
                              const respond=window.fetch;
                              let release;
                              window.fetch=(...args)=>new Promise(resolve=>{release=()=>resolve(respond(...args));});
                              const pending=readPersistedDecision(review);
                              resetTelemetry("UNKNOWN / DENY — selection changed");
                              release();
                              await pending;
                              check(output()==="" && state()==="No review selected / DENY","stale response");
                              const leaving=readPersistedDecision(review);
                              window.dispatchEvent(new Event("pagehide"));
                              release();
                              await leaving;
                              check(output()==="" && state()==="No review selected / DENY","late page exit");
                              window.fetch=async()=>({ok:false,status:403});
                              await readPersistedDecision(review);
                              check(output()==="" && state().includes("UNKNOWN / DENY"),"revoked");
                            }""")
                        finally:
                            page.close()
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
