"""Read-only Chromium check of persisted E17 runs on an isolated GAMMA lab.

The caller supplies independently observed run IDs, receipt digest and outcome
plus the original Verify report and Worker replay receipt from the same lab run.
No target mutation or fabricated API response. The late-response subtest holds
an unchanged upstream response; it is browser fault injection, not recovery proof.
"""
import argparse
import asyncio
from copy import deepcopy
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from playwright.async_api import async_playwright, expect

ORIGIN = "http://127.0.0.1:18080"
RUN = r"RUN-[A-F0-9]{16}"
SHA = r"[a-f0-9]{64}"


def canonical_projection(value):
    # Same unordered Evidence contract as kit/poc-e17-gamma-readback.py.
    result = deepcopy(value)
    for key in ("original_evidence", "comparison_evidence"):
        refs = result["verification"][key]
        if not isinstance(refs, list) or not 1 <= len(refs) <= 20:
            raise ValueError("invalid Evidence collection")
        if not all(isinstance(r, dict) and set(r) == {"evidence_id", "payload_hash"}
                   and isinstance(r["evidence_id"], str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", r["evidence_id"])
                   and isinstance(r["payload_hash"], str) and re.fullmatch(SHA, r["payload_hash"]) for r in refs):
            raise ValueError("invalid Evidence reference")
        if len({r["evidence_id"] for r in refs}) != len(refs):
            raise ValueError("duplicate Evidence identity")
        result["verification"][key] = sorted(refs, key=lambda r: r["evidence_id"])
    return result


def expected_projection(report, worker, a):
    v = report["verification"]
    if not (report["result"] == "PASS" and report["production_authorized"] is False
            and report["workflow_id"] == worker["run_id"] == v["original_run_id"] == a.original
            and v["comparison_run_id"] == a.comparison and v["status"] == a.status
            and report["action_receipt_sha256"] == worker["action_receipt_sha256"] == v["action_receipt_sha256"] == a.receipt_sha256
            and canonical_json(report["action_receipt"]) == canonical_json(worker["action_receipt"])
            and projection_digest(worker["action_receipt"]) == a.receipt_sha256
            and worker["action_receipt"]["receipt_id"] == v["action_receipt_id"]
            and worker["production_authorized"] is False and worker["operational_decision"] == "DENY"
            and v["production_authorized"] is False and v["operational_decision"] == "DENY"):
        raise ValueError("independent receipts do not bind to requested run")
    return canonical_projection({"classification": "SYNTHETIC_GAMMA_E17_VERIFIED_READBACK",
                                 "worker": worker, "verification": v, "operational_decision": "DENY",
                                 "production_authorized": False, "tenant_acl_qualified": False,
                                 "core_business_stages_qualified": False})


def require_projection(value, expected):
    if canonical_json(canonical_projection(value)) != canonical_json(expected):
        raise ValueError("GAMMA projection differs from independent Worker/Verify receipts")


def canonical_json(value):
    # Python equality conflates booleans and numbers; compare canonical JSON.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def projection_digest(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("original")
    p.add_argument("comparison")
    p.add_argument("receipt_sha256")
    p.add_argument("status", choices=("RECOVERED", "NOT_RECOVERED"))
    p.add_argument("--verify-report", required=True, type=Path)
    p.add_argument("--worker-replay", required=True, type=Path)
    a = p.parse_args()
    if a.original == a.comparison or not all(re.fullmatch(RUN, x) for x in (a.original, a.comparison)):
        p.error("two distinct E17 run IDs required")
    if not re.fullmatch(SHA, a.receipt_sha256):
        p.error("expected receipt SHA256 required")
    root = Path(os.environ.get("V3_ROOT", "/srv/aiops-v3")).resolve()
    a.out = a.out.resolve()
    if not a.out.is_relative_to(root) or a.out == root or a.out.exists():
        p.error("new output directory below V3_ROOT required")
    inputs = [a.verify_report.resolve(), a.worker_replay.resolve()]
    if inputs[0] == inputs[1] or not all(p.is_relative_to(root) and p.is_file() for p in inputs):
        p.error("two distinct receipt files below V3_ROOT required")
    try:
        a.expected = expected_projection(*(json.loads(p.read_text()) for p in inputs), a)
    except (OSError, ValueError, KeyError, TypeError) as e:
        p.error(str(e))
    return a


async def main(a):
    a.out.mkdir(parents=True, mode=0o700)
    url = ORIGIN + "/api/v1/e17/recovery?" + urlencode({"original_run_id": a.original, "comparison_run_id": a.comparison})
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(service_workers="block")
        await ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = await ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        original = page.locator("#e17-original")
        comparison = page.locator("#e17-comparison")
        state = page.locator("#e17-state")
        measures = page.locator("#e17-measures")
        proof = page.locator("#e17-proof")
        read = page.locator("#e17-read")

        async def select_pair():
            # Positive path uses catalogue controls, never typed Run IDs.
            await page.locator("#overview-persisted-refresh").click()
            await expect(page.locator("#overview-persisted-status")).to_contain_text("persisted DEMO runs")
            await page.locator("#overview-persisted").select_option(a.original)
            await page.locator("#overview-persisted-open").click()
            await expect(page.locator("#overview-content")).to_be_visible(timeout=30000)
            await expect(page.locator("#overview-identity")).to_contain_text(a.original)
            await expect(page.locator("#overview-identity")).to_contain_text(
                a.expected["worker"]["action_receipt"]["binding"]["incident_id"])
            for e in a.expected["verification"]["original_evidence"]:
                await expect(page.locator("#overview-evidence")).to_contain_text(e["evidence_id"])
                await expect(page.locator("#overview-evidence")).to_contain_text(e["payload_hash"])
            await page.locator("#overview-verify-open").click()
            await expect(original).to_have_value(a.original)
            await page.locator("#e17-catalog-read").click()
            await expect(page.locator("#e17-catalog-state")).to_contain_text("distinct candidates")
            assert a.original not in await page.locator("#e17-catalog-choice option").evaluate_all(
                "(options) => options.map(o => o.value)")
            await page.locator("#e17-catalog-choice").select_option(a.comparison)
            await expect(comparison).to_have_value(a.comparison)
            await unknown()

        async def unknown():
            await expect(state).to_contain_text("UNKNOWN / DENY")
            await expect(measures).to_be_hidden()
            await expect(page.locator("#e17-chart")).to_be_hidden()
            await expect(proof).to_have_text("")

        async def verify_projection(d):
            require_projection(d, a.expected)
            w, v = d["worker"], d["verification"]
            r, m = w["action_receipt"], v["measurements"]
            assert d["classification"] == "SYNTHETIC_GAMMA_E17_VERIFIED_READBACK"
            assert all(x["production_authorized"] is False and x["operational_decision"] == "DENY" for x in (d, w, r, v, m))
            assert r["executed_on_host"] is False and r["status"] == "SIMULATED"
            assert w["run_id"] == r["binding"]["workflow_id"] == v["original_run_id"] == a.original
            assert v["comparison_run_id"] == a.comparison
            assert w["action_receipt_sha256"] == v["action_receipt_sha256"] == a.receipt_sha256
            assert r["receipt_id"] == v["action_receipt_id"] and v["status"] == a.status
            assert v["causality_established"] is False and m["causality_established"] is False
            await expect(state).to_have_text(a.status + " — server-verified synthetic lab measurements / DENY")
            await expect(measures).to_be_visible()
            await expect(page.locator("#e17-chart")).to_be_visible()
            for field, key in (("baseline", "baseline_ms"), ("incident", "incident_ms"), ("after", "recovery_ms")):
                value = m[key]
                assert value > 0
                await expect(page.locator("#e17-" + field)).to_have_text(f"{value:.3f} ms")
            for token in (a.original, a.comparison, r["receipt_id"], a.receipt_sha256):
                await expect(proof).to_contain_text(token)
            for scope in ("original_evidence", "comparison_evidence"):
                assert v[scope]
                for e in v[scope]:
                    await expect(proof).to_contain_text(e["evidence_id"] + " | " + e["payload_hash"])
            return v

        try:
            await page.goto(ORIGIN, wait_until="domcontentloaded")
            mutations = []
            page.on("request", lambda req: mutations.append(req.method) if req.method != "GET" and req.url.startswith(ORIGIN + "/api/") else None)
            await select_pair()
            async with page.expect_response(lambda r: r.url == url, timeout=30000) as pending:
                await read.click()
            response = await pending.value
            assert response.ok, response.status
            d = await response.json()
            v = await verify_projection(d)
            await page.screenshot(path=str(a.out / "e17-readback.png"), full_page=True)

            # A real successful response is delayed unchanged, after upstream fetch.
            held, release = asyncio.Event(), asyncio.Event()
            async def delay(route):
                upstream = await route.fetch(timeout=30000, max_redirects=0)
                assert upstream.ok, upstream.status
                require_projection(await upstream.json(), a.expected)
                held.set()
                await release.wait()
                await route.fulfill(response=upstream)
            await page.route(url, delay)
            try:
                await read.click()
                await asyncio.wait_for(held.wait(), timeout=35)
                await comparison.fill(a.original)
                await unknown()
                async with page.expect_request_finished(lambda r: r.url == url, timeout=30000):
                    release.set()
                await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                await unknown()
            finally:
                release.set()
                await page.unroute(url, delay)

            # A duplicate pair must not initiate an E17 request or expose old proof.
            requests = []
            def seen(r):
                if r.url.startswith(ORIGIN + "/api/v1/e17/recovery?"):
                    requests.append(r.url)
            page.on("request", seen)
            await read.click()
            await unknown()
            assert not requests
            page.remove_listener("request", seen)
            await select_pair()
            async with page.expect_response(lambda r: r.url == url, timeout=30000) as pending:
                await read.click()
            response = await pending.value
            assert response.ok
            await verify_projection(await response.json())
            await page.locator("#clear").click()
            await unknown()
            assert not errors, errors
            assert not mutations, "read-only catalogue/Verify path issued a mutation"
            report = {"classification": "PACKAGED_GAMMA_E17_READBACK", "result": "PASS", "original_run_id": a.original,
                      "comparison_run_id": a.comparison, "receipt_sha256": a.receipt_sha256, "status": a.status,
                      "projection_sha256": projection_digest(a.expected),
                      "measurements": v["measurements"], "late_response": "PASS", "duplicate_pair": "PASS", "reset": "PASS",
                      "production_authorized": False, "catalogue_selection": "PASS", "read_only_http": "PASS",
                      "limitations": "Readback only; independent workflow history and target effects must be qualified by B/C/D."}
            (a.out / "e17-browser.json").write_text(json.dumps(report, sort_keys=True) + "\n")
            print(json.dumps(report, sort_keys=True))
        finally:
            await ctx.tracing.stop(path=str(a.out / "trace.zip"))
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main(arguments()))
