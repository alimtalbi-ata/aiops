"""Read the same measured LAB incidents in real Chromium after restart."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from playwright.sync_api import sync_playwright, expect

origin, raw_root = sys.argv[1:]
root = Path(raw_root)
assert os.environ.get("GITHUB_ACTIONS") == "true" and os.getuid() != 0
assert root == Path("/tmp/aiops-v3-rootless-ci") and root.resolve() == root
assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}", origin)
assert 1024 <= int(origin.rsplit(":", 1)[1]) <= 65535
assert int(origin.rsplit(":", 1)[1]) not in (7770, 7777, 7790)
measured = json.loads((root / "multiasset-observed.json").read_text())
enterprise = json.loads((root / "enterprise-smoke.json").read_text())
assert measured["result"] == "PASS" and measured["production_authorized"] is False
assert len(measured["incidents"]) == 2
assert len({x["run_id"] for x in measured["incidents"]}) == 2
captures = []
runs = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    try:
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(origin, wait_until="domcontentloaded")
        menu = page.locator("header details")
        if menu.count() and not menu.evaluate("(el) => el.open"):
            menu.locator("summary").click()
        expect(page.locator("#enterprise-run-id")).to_be_visible()
        def select(rid):
            assert re.fullmatch(r"RUN-[A-F0-9]{16}", rid)
            page.locator("#enterprise-run-id").fill(rid)
            with page.expect_response(lambda r: "/api/v1/enterprise-context?run_id="+rid in r.url) as reply:
                page.locator("#enterprise-open-run").click()
            response = reply.value
            assert response.status == 200 and "authorization" not in response.request.headers
            data = response.json()
            assert data["run_id"] == rid and data["production_authorized"] is False
            expect(page.locator("#enterprise-result")).to_contain_text(rid, timeout=30000)
            expect(page.locator("#simulate-dynamic-context")).to_be_enabled()
            return data
        def inspect(rid, simulate=False):
            with page.expect_response(lambda r: "/api/v1/incident-context/dynamic?run_id="+rid in r.url) as reply:
                page.locator("#simulate-dynamic-context" if simulate else "#load-dynamic-context").click()
            response = reply.value
            assert response.status == 200 and "authorization" not in response.request.headers
            data = response.json()
            assert data["core"]["run"]["run_id"] == rid and data["production_authorized"] is False
            expect(page.locator("#context-result")).to_contain_text(rid, timeout=30000)
            return data
        def capture(selector, name):
            file = root / ("l4-browser-" + name + ".png")
            page.locator(selector).screenshot(path=str(file))
            raw = file.read_bytes()
            assert raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) > 1024
            captures.append({"file": file.name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)})
        previous = None
        for i, episode in enumerate(measured["incidents"]):
            rid = episode["run_id"]
            expected = episode["evidence_sha256"]
            ent = select(rid)
            assert ent["incident_id"] == episode["incident_id"]
            assert {e["evidence_id"]: e["payload_hash"] for e in ent["timeline"]} == expected
            assert sorted(x["node_id"] for x in ent["potential_exposure"]["applications"]) == episode["potential_application_ids"]
            target = page.locator("#enterprise-result")
            for value in (episode["incident_id"], "Timeline:", "MEASURED_SYNTHETIC_LAB", "RCA UNKNOWN", "Policy DENY", *episode["potential_application_ids"]):
                expect(target).to_contain_text(value)
            for eid, digest in expected.items():
                expect(target).to_contain_text(eid+" | "+digest)
            for kind in ("metric:", "log:", "event:"):
                expect(target).to_contain_text(kind)
            if previous:
                expect(target).not_to_contain_text(previous)
            capture("#enterprise-result", str(i)+"-timeline")
            data = inspect(rid, True)
            ctx = data["context"]
            assert data["core"]["run"]["incident_id"] == episode["incident_id"]
            assert {e["evidence_id"]: e["payload_hash"] for e in ctx["evidence"]} == expected
            assert ctx["diagnosis"]["evidence_ids"] == episode["rca_evidence_ids"]
            assert ctx["diagnosis"]["root_cause"] == "UNKNOWN" and ctx["diagnosis"]["confidence"] is None
            assert data["simulation"]["policy_decision"] == "SIMULATE"
            assert data["simulation"]["executed_on_host"] is False
            target = page.locator("#context-result")
            for value in (episode["incident_id"], "RCA: UNKNOWN", "Policy: DENY",
                          "Hypothesis: LATENCY_REGRESSION_OBSERVED", "Policy decision: SIMULATE", "Host execution: NONE"):
                expect(target).to_contain_text(value)
            for eid, digest in expected.items():
                expect(target).to_contain_text(eid+" | "+digest)
            if previous:
                expect(target).not_to_contain_text(previous)
            capture("#context-result", str(i)+"-diagnosis")
            runs.append({"run_id": rid, "incident_id": episode["incident_id"], "evidence_sha256": expected,
                         "rca_evidence_ids": episode["rca_evidence_ids"], "policy": "DENY", "simulation": "SIMULATE"})
            previous = rid
        rid = enterprise["individual_run_id"]
        select(rid)
        data = inspect(rid)
        diagnosis = data["context"]["diagnosis"]
        assert diagnosis["root_cause"] == diagnosis["hypothesis"] == "UNKNOWN"
        assert diagnosis["confidence"] is None and diagnosis["preview"] is None and diagnosis["evidence_ids"] == []
        target = page.locator("#context-result")
        expect(target).to_contain_text("Hypothesis: UNKNOWN")
        expect(target).to_contain_text("Policy: DENY")
        expect(target).not_to_contain_text("Conditional preview:")
        expect(target).not_to_contain_text(previous)
        capture("#context-result", "abstention")
        page.locator("#clear").click()
        expect(page.locator("#context-result")).to_contain_text("UNKNOWN / DENY")
        expect(page.locator("#enterprise-result")).to_contain_text("UNKNOWN / DENY")
        assert not errors, errors
    finally:
        browser.close()
print(json.dumps({"classification": "V3_L4_MEASURED_OPERATOR_BROWSER", "result": "PASS",
                  "source_sha": os.environ["GITHUB_SHA"], "runs": runs, "abstention_run_id": rid,
                  "captures": captures, "read_only": True, "production_authorized": False}, sort_keys=True))
