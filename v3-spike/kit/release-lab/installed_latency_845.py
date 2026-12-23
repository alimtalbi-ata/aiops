"""One disposable, synthetic #845 incident on the unchanged Enterprise image."""
from collections import Counter
import hashlib
import json
import os
import re
from urllib.parse import urlsplit

SOURCE = "e4e006cff5cd36828135a31c550b767aaad444d3"
BRANCH = "qa/v3-central-e4e006c-845-20261220"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def signals(rows):
    check(len(rows) == 4 and Counter(x["kind"] for x in rows) ==
          {"metric": 2, "event": 1, "log": 1}, "signal mix")
    check(len({x["id"] for x in rows}) == 4 and all(
        x["synthetic"] is True and x["tenant"] == "synthetic-demo" and
        x["resource"] == "NODE-CI-ROOT" and x["source"] == "gamma-demo" and
        x["enterprise"]["application_id"] == "NODE-CI-ENT-APP-PAY" and
        re.fullmatch(r"2026-01-01T09:00:(00|10|11|12)Z", x["enterprise"]["occurred_at"])
        for x in rows), "foreign signal")
    check([x["observation"] for x in rows if x["kind"] == "metric"] == [
        dict(metric="latency_ms", phase="baseline", value=40),
        dict(metric="latency_ms", phase="incident", value=160)], "latency profile")


def refs(items):
    result = {x["evidence_id"]: x["payload_hash"] for x in items}
    check(len(result) == len(items) == 4 and all(
        re.fullmatch(r"EVD-[A-F0-9]{16}", k) and re.fullmatch("[a-f0-9]{64}", v)
        for k, v in result.items()), "evidence inventory")
    return result


CONVERGED_BRANCH = "lab/temporal-restore-converged-20261223"
CONVERGED_SOURCE = "628ff586c1acfba02b197a5f92c9bfa1ce9cb930"
CONVERGED_RUN = 51316178003


def identity_allowed(source, producer, branch):
    return (source, producer, branch) in {
        (SOURCE, 50549280079, BRANCH),
        (SOURCE, 50549280079, "qa/v3-d-e4e006c-845-restart-20261220"),
        (SOURCE, 50549280079, "qa/v3-d-e4e006c-845-pg-restore-20261220"),
        (CONVERGED_SOURCE, CONVERGED_RUN, CONVERGED_BRANCH),
    }


def exercise(gamma, counts, out, source, producer):
    from playwright.sync_api import sync_playwright, expect
    check(identity_allowed(source, producer, os.getenv("GITHUB_REF_NAME")) and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
          and os.getuid() != 0, "scope")
    check(re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", gamma) and
          1024 <= urlsplit(gamma).port <= 65535 and urlsplit(gamma).port not in (7770,7777,7790), "endpoint")
    before = counts()
    folder = out / "latency-845"
    folder.mkdir()
    shots, writes, blocked, errors = {}, [], [], []
    phase = "load"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width":1920,"height":1080}, service_workers="block")
            page.set_default_timeout(15000)
            page.on("pageerror", lambda e: errors.append(type(e).__name__))

            def fence(route):
                req = route.request
                if req.url.startswith(gamma + "/"):
                    if req.method == "GET":
                        return route.continue_()
                    if req.method == "POST" and req.url == gamma+"/api/v1/ingest/create" and not writes:
                        try:
                            signals(req.post_data_json)
                        except (ValueError, KeyError, TypeError):
                            pass
                        else:
                            writes.append("ingest/create")
                            return route.continue_()
                blocked.append(req.method)
                route.abort()

            def shot(name):
                path = folder / (name+".png")
                page.screenshot(path=str(path), animations="disabled")
                shots[name] = hashlib.sha256(path.read_bytes()).hexdigest()

            page.route("**/*", fence)
            page.goto(gamma+"/",wait_until="networkidle")
            button = page.locator("#overview-create")
            expect(button).to_be_visible()
            shot("01-queue")
            phase = "ingest"
            with page.expect_response(lambda r:r.url == gamma+"/api/v1/ingest/create") as pub, \
                 page.expect_response(lambda r:"/api/v1/incident-context/dynamic?run_id=" in r.url) as ctx:
                button.click()
            check(pub.value.ok and ctx.value.ok, "ingest or context HTTP")
            d, data = pub.value.json(), ctx.value.json()
            run = d["core"]["run"]
            rid, iid = run["run_id"], run["incident_id"]
            check(run["mode"] == "DEMO" and re.fullmatch("RUN-[A-F0-9]{16}",rid)
                  and re.fullmatch("INC-CI-INGEST-[a-f0-9]{32}",iid)
                  and d["core"]["policy"] == "DENY" and d["core"]["rca"] == "UNKNOWN"
                  and d["production_authorized"] is d["core"]["production_authorized"] is False, "authority")
            incident, = d["correlation"]["incidents"]
            check(incident["alert_count"] == 4 and len(incident["evidence"]) == 4, "correlation")
            phase = "diagnosis"
            current, cp = data["context"], data["copilot"]
            evidence = refs(d["stored_evidence"])
            check(evidence == refs(current["evidence"]) == refs(cp["sources"])
                  and current["run_id"] == cp["run_id"] == rid and cp["incident_id"] == iid
                  and cp["confidence"] is None and cp["analysis"]["root_cause"] == "UNKNOWN"
                  and cp["criticism"]["causality_established"] is False
                  and current["policy"] == cp["operational_decision"] == "DENY", "context")
            expect(page.locator("#overview-identity")).to_contain_text(rid)
            page.locator(".gamma-journey [data-ux='1']").click()
            for ident in evidence:
                expect(page.locator("#overview-evidence")).to_contain_text(ident)
            expect(page.locator("#overview-remediation")).to_contain_text("160")
            expect(page.locator("#overview-critic")).to_contain_text("Rule-based critic")
            expect(page.locator("#overview-hypothesis")).to_contain_text(cp["analysis"]["hypothesis"])
            shot("02-diagnosis")
            listing = page.locator("#overview-evidence")
            if not listing.is_visible():
                listing.locator("..").locator("summary").click()
            expect(listing).to_be_visible()
            for value in evidence.values():
                expect(listing).to_contain_text(value)
            listing.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
            shot("02-citations")
            phase = "policy"
            page.locator(".gamma-journey [data-ux='2']").click()
            with page.expect_response(lambda r:r.url == gamma+"/api/v1/incident-context/dynamic?run_id="+rid+"&decision=simulate") as policy:
                page.locator("#overview-policy-request").click()
            check(policy.value.ok, "policy HTTP")
            response = policy.value.json()
            sim = response["simulation"]
            check(response["core"]["run"]["run_id"] == rid and refs(response["context"]["evidence"]) == evidence
                  and sim["policy_decision"] in ("SIMULATE","HUMAN_APPROVAL")
                  and sim["operational_decision"] == "DENY" and
                  sim["executed_on_host"] is sim["production_authorized"] is False, "policy")
            expect(page.locator("#overview-policy")).to_contain_text(sim["policy_decision"])
            shot("03-policy")
            phase = "lifecycle"
            page.locator(".gamma-journey [data-ux='3']").click()
            with page.expect_response(lambda r:r.url == gamma+"/api/v1/autonomous-progress?run_id="+rid) as progress, \
                 page.expect_response(lambda r:r.url == gamma+"/api/v1/resolution-memory?run_id="+rid) as memory:
                page.locator("#overview-journey-read").click()
            check(progress.value.ok and memory.value.ok, "lifecycle HTTP")
            journal, learned = progress.value.json(), memory.value.json()
            check(all(x["run_id"] == rid and x["production_authorized"] is False and
                      x["operational_decision"] == "DENY" for x in (journal, learned)), "foreign lifecycle")
            check(journal["state"] == "NO_LOCAL_DISPATCH" and journal["journal"] is journal["learn"] is None
                  and journal["action_authorized"] is False and learned["cases"] == []
                  and learned["observed_evidence"] is False, "unexpected dispatch or Learn")
            expect(page.locator("#overview-autonomy-state")).to_contain_text("No local autonomous dispatch")
            shot("04-progress")
            page.locator(".gamma-journey [data-ux='4']").click()
            expect(page.locator("#overview-memory-state")).to_contain_text("No local measured resolution reference")
            expect(page.locator("#overview-memory-state")).to_contain_text(rid)
            shot("05-learn")
            if os.environ["GITHUB_REF_NAME"] in ("qa/v3-d-e4e006c-845-restart-20261220", "qa/v3-d-e4e006c-845-pg-restore-20261220"):
                phase = "timeline"
                with page.expect_response(lambda r:r.url == gamma+"/api/v1/enterprise-context?run_id="+rid) as timeline:
                    page.locator("#overview-timeline-open").click()
                info = timeline.value.json()
                check(timeline.value.ok and info["run_id"] == rid and info["incident_id"] == iid
                      and info["production_authorized"] is False and info["operational_decision"] == "DENY",
                      "timeline binding")
                rows = page.locator("#timeline-signals")
                expect(rows.locator("li")).to_have_count(4)
                if not rows.is_visible():
                    page.locator('#operator-overview a[href="#enterprise-workbench"]').filter(
                        has_text="Timeline and historical references").click()
                expect(rows).to_be_visible()
                expect(page.locator("#timeline-state")).to_contain_text(rid)
                for ident, value in evidence.items():
                    expect(rows).to_contain_text(ident)
                    expect(rows).to_contain_text(value)
                rows.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
                shot("06-timeline")
            phase = "runtime-status"
            status = page.request.get(gamma+"/api/v1/ai-runtime/status", max_redirects=0)
            check(status.ok, "AI status HTTP")
            ai = status.json()
            check(ai["classification"] == "SYNTHETIC_GAMMA_AI_RUNTIME_STATUS_E27"
                  and type(ai["enabled"]) is bool and ai["production_authorized"] is False
                  and ai["operational_decision"] == "DENY", "invalid AI status")
            after = counts()
            check(after["aiops_runs_total"] == before["aiops_runs_total"]+1 and
                  writes == ["ingest/create"] and not blocked and not errors, "unexpected activity")
            report = dict(result="PASS", receiver_sha=os.environ["GITHUB_SHA"], source_sha=source,
                          producer_run=producer, run_id=rid, incident_id=iid, counts_before=before,
                          counts_after=after, raw=4, incidents=1, evidence=evidence, screenshots=shots,
                          affected_nodes=len(current["affected"]), hypothesis=cp["analysis"]["hypothesis"],
                          policy=sim["policy_decision"], operational_decision="DENY", synthetic=True,
                          production_authorized=False, new_inference=False, worker_requested=False,
                          critic_supported=cp["criticism"]["evidence_supported"], ai_runtime_enabled=ai["enabled"],
                          dispatcher=journal["state"], learned_cases=len(learned["cases"]),
                          measured_recovery=False, l4="HOLD")
            (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        except Exception as exc:
            (folder/"failure.json").write_text(json.dumps(dict(phase=phase, error=type(exc).__name__,
                writes=writes, blocked=blocked, page_errors=errors, source_sha=source)))
            raise
        finally:
            browser.close()
