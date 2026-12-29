"""Read-only browser recipe against the assembled disposable #845 GAMMA LAB."""

import argparse
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


RUN = re.compile(r"RUN-[A-F0-9]{16}")
RECEIPT_SHA = re.compile(r"[a-f0-9]{64}")


def loopback_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or parsed.username is not None or not parsed.port
            or parsed.port in (7770, 7777, 7790)):
        raise argparse.ArgumentTypeError("Use a disposable GAMMA loopback origin")
    return f"http://127.0.0.1:{parsed.port}"


def receipt(path, verdict):
    verification = json.loads(path.read_text(encoding="utf-8"))["verification"]
    original = verification["original_run_id"]
    comparison = verification["comparison_run_id"]
    assert RUN.fullmatch(original) and RUN.fullmatch(comparison)
    assert original != comparison
    assert verification["classification"] == "SYNTHETIC_LAB_VERIFY"
    assert RECEIPT_SHA.fullmatch(verification["action_receipt_sha256"])
    assert verification["status"] == verdict
    assert verification["operational_decision"] == "DENY"
    assert verification["production_authorized"] is False
    return verification


def response_for(response, route, run):
    target = urlsplit(response.url)
    return (
        target.path == f"/api/v1/{route}"
        and parse_qs(target.query) == {"run_id": [run]}
        and response.request.method == "GET"
    )


def open_episode(page, original):
    page.locator('.gamma-journey [data-ux="0"]').click()
    selector = page.locator("#overview-persisted")
    expect(selector.locator(f'option[value="{original}"]')).to_have_count(1)
    selector.select_option(original)
    page.locator("#overview-persisted-open").click()
    expect(page.locator("#overview-identity")).to_contain_text(original)

    page.locator('.gamma-journey [data-ux="3"]').click()


def inspect_episode(page, verification, output):
    original = verification["original_run_id"]
    comparison = verification["comparison_run_id"]
    verdict = verification["status"]
    open_episode(page, original)
    with page.expect_response(lambda r: response_for(r, "autonomous-progress", original)) as pending:
        page.locator("#overview-autonomy-read").click()
    response = pending.value
    assert response.status == 200
    progress = response.json()
    assert progress["run_id"] == original and progress["state"] == verdict
    assert type(progress["journal"]["verification_schema_version"]) is int
    assert progress["journal"]["verification_schema_version"] == 1
    assert progress["verification"] == verification
    assert progress["operational_decision"] == "DENY"
    assert progress["production_authorized"] is False and progress["action_authorized"] is False
    assert progress["journal"]["receipt_sha256"] == verification["action_receipt_sha256"]
    expect(page.locator("#overview-identity")).to_contain_text(progress["journal"]["trigger"]["incident_id"])

    card = page.locator("#overview-autonomy-cards > div").filter(
        has=page.get_by_text("Verify", exact=True))
    expect(card).to_be_visible()
    for expected in (original, comparison, verdict, "DENY"):
        expect(card).to_contain_text(expected)
    for phase in ("baseline_ms", "incident_ms", "recovery_ms"):
        expect(card).to_contain_text(f'{verification["measurements"][phase]:.3f} ms')
    card.scroll_into_view_if_needed()
    if output:
        page.screenshot(path=output / f"{verdict.lower()}-verify-1920x1080.png")

    page.locator('.gamma-journey [data-ux="4"]').click()
    with page.expect_response(lambda r: response_for(r, "resolution-memory", original)) as pending:
        page.locator("#overview-memory-read").click()
    response = pending.value
    assert response.status == 200
    memory = response.json()
    assert memory["run_id"] == original and memory["operational_decision"] == "DENY"
    assert memory["production_authorized"] is False and memory["observed_evidence"] is False
    cards = page.locator("#overview-memory-cases")
    if verdict == "RECOVERED":
        assert memory["state"] == "REFERENCES_ONLY"
        assert progress["learn"] in memory["cases"]
        case = progress["learn"]["case"]
        assert (case["source_run_id"], case["comparison_run_id"]) == (original, comparison)
        assert case["action_receipt_sha256"] == verification["action_receipt_sha256"]
        assert case["verification_sha256"] == progress["journal"]["verification_sha256"]
        expect(cards).to_be_visible()
        expect(cards).to_contain_text(comparison)
        expect(cards).to_contain_text("HISTORIQUE")
    else:
        assert progress["learn"] is None
        assert memory["state"] == "NO_LOCAL_REFERENCE" and memory["cases"] == []
        expect(cards).to_be_hidden()
        expect(page.locator("#overview-memory-state")).to_contain_text(original)
    if output:
        page.screenshot(path=output / f"{verdict.lower()}-learn-1920x1080.png")

    if verdict == "NOT_RECOVERED":
        expect(cards.locator("article")).to_have_count(0)
        for run in (comparison, original):
            open_episode(page, run)
            page.locator('.gamma-journey [data-ux="4"]').click()
            with page.expect_response(lambda r: response_for(r, "resolution-memory", run)) as pending:
                page.locator("#overview-memory-read").click()
            response = pending.value
            assert response.status == 200
            data = response.json()
            assert data["run_id"] == run and data["operational_decision"] == "DENY"
            assert data["production_authorized"] is False and data["observed_evidence"] is False
            assert data["state"] == "NO_LOCAL_REFERENCE" and data["cases"] == []
            expect(page.locator("#overview-memory-state")).to_contain_text(run)
            expect(cards).to_be_hidden()
            expect(cards.locator("article")).to_have_count(0)
            if output:
                label = "comparison" if run == comparison else "return"
                page.screenshot(path=output / f"negative-{label}-1920x1080.png")


def checkpoint(label):
    print(f"E28_HD {label}", flush=True)


def inspect_late_replies(page, original, comparison, verify_status):
    """Hold genuine HTTP responses across an A→B→A selection."""
    targets = {
        f"/api/v1/autonomous-progress?run_id={original}": verify_status,
        f"/api/v1/resolution-memory?run_id={original}": 200,
    }
    held = {}
    origin = urlsplit(page.url)

    def is_target(url):
        parsed = urlsplit(url)
        return ((parsed.scheme, parsed.netloc) == (origin.scheme, origin.netloc)
                and f"{parsed.path}?{parsed.query}" in targets)

    def hold(route):
        parsed = urlsplit(route.request.url)
        path = f"{parsed.path}?{parsed.query}"
        assert path not in held and route.request.method == "GET"
        checkpoint(f"hold start {parsed.path}")
        response = route.fetch(max_redirects=0)
        assert response.status == targets[path]
        raw = response.body()
        held[path] = (route, response, raw)
        checkpoint(f"hold ready {parsed.path} HTTP {response.status}")

    checkpoint(f"late replies start Verify HTTP {verify_status}")
    open_episode(page, original)
    # Chromium does not necessarily drain a non-OK Fetch response when the
    # application deliberately rejects it before reading its body. Observe a
    # clone independently; return the original unchanged to the real listener.
    # This proves body delivery without changing the product or its generation fence.
    page.evaluate("""paths => {
        const original = window.fetch;
        const bodies = [];
        window.__e28ReplayObserver = {original, bodies};
        window.fetch = async function(input, init) {
            const response = await original.call(this, input, init);
            if (typeof input === "string" && paths.includes(input)) {
                response.clone().text().then(
                    text => bodies.push({path: input, status: response.status, text}),
                    error => bodies.push({path: input, error: String(error)}));
            }
            return response;
        };
    }""", list(targets))
    page.route(is_target, hold)
    try:
        for route, tab, button in (("autonomous-progress", "3", "#overview-autonomy-read"),
                                   ("resolution-memory", "4", "#overview-memory-read")):
            page.locator(f'.gamma-journey [data-ux="{tab}"]').click()
            with page.expect_event("request", lambda request: f"/api/v1/{route}?run_id={original}" in request.url):
                page.locator(button).click()

        checkpoint("late replies select B")
        open_episode(page, comparison)
        checkpoint("late replies return to A")
        open_episode(page, original)
        assert set(held) == set(targets), "both responses must be held before release"
        state = ("#overview-autonomy-state", "#overview-memory-state")
        before = [page.locator(selector).text_content() for selector in state]
        for path, (route, response, raw) in held.items():
            with page.expect_event("requestfinished", lambda request: request.url.endswith(path)):
                route.fulfill(response=response, body=raw)
            checkpoint(f"released {path.split('?', 1)[0]}")
        page.wait_for_function("window.__e28ReplayObserver.bodies.length === 2")
        bodies = page.evaluate("window.__e28ReplayObserver.bodies")
        expected = [{"path": path, "status": response.status, "text": raw.decode("utf-8")}
                    for path, (_, response, raw) in held.items()]
        assert sorted(bodies, key=lambda x: x["path"]) == sorted(expected, key=lambda x: x["path"])
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        assert [page.locator(selector).text_content() for selector in state] == before
        for selector in ("#overview-autonomy-cards", "#overview-memory-cases"):
            expect(page.locator(selector)).to_be_hidden()
            expect(page.locator(f"{selector} > *")).to_have_count(0)
        checkpoint("late replies complete")
    finally:
        page.unroute(is_target, hold)
        page.evaluate("""() => {
            window.fetch = window.__e28ReplayObserver.original;
            delete window.__e28ReplayObserver;
        }""")
        for _, response, _ in held.values():
            response.dispose()


def inspect_standard_case(page, verification, captures):
    inspect_episode(page, verification, captures)
    if verification["status"] == "NOT_RECOVERED":
        inspect_late_replies(page, verification["original_run_id"], verification["comparison_run_id"], 200)


def inspect_partial_case(page, verification, captures):
    checkpoint("partial restore: checking fresh refusal")
    inspect_partial(page, verification["original_run_id"], captures)
    checkpoint("partial restore: fresh refusal verified")
    inspect_late_replies(page, verification["original_run_id"], verification["comparison_run_id"], 503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("positive_origin", type=loopback_origin)
    parser.add_argument("negative_origin", type=loopback_origin)
    parser.add_argument("partial_origin", type=loopback_origin,
                        help="read-only copy of negative journal with missing Verify receipt")
    parser.add_argument("positive", type=Path)
    parser.add_argument("negative", type=Path)
    parser.add_argument("--conflicting-origin", type=loopback_origin, action="append", default=[],
                        help="repeat in order: pair mismatch, verdict mismatch, Learn measurement mismatch")
    parser.add_argument("--captures", type=Path)
    parser.add_argument("--chromium-executable", type=Path)
    args = parser.parse_args()
    if len(args.conflicting_origin) != 3:
        parser.error("Provide exactly three --conflicting-origin values: pair, verdict, Learn measurement")
    positive = receipt(args.positive, "RECOVERED")
    negative = receipt(args.negative, "NOT_RECOVERED")
    assert len({v[k] for v in (positive, negative)
                for k in ("original_run_id", "comparison_run_id")}) == 4
    if args.captures:
        args.captures.mkdir(parents=True, exist_ok=True)

    origins = (args.positive_origin, args.negative_origin, args.partial_origin, *args.conflicting_origin)
    if len(set(origins)) != len(origins):
        parser.error("Use distinct loopback origins for the restored journals")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium_executable)
        try:
            for origin, verification in ((args.positive_origin, positive), (args.negative_origin, negative)):
                label = verification["status"]
                checkpoint(f"{label} start")
                check_origin(browser, origin, lambda page: inspect_standard_case(page, verification, args.captures))
                checkpoint(f"{label} complete")
            check_origin(browser, args.partial_origin, lambda page: inspect_partial_case(
                page, negative, args.captures))
            checkpoint("partial restore complete")
            for number, origin in enumerate(args.conflicting_origin, start=1):
                checkpoint(f"conflict {number} start")
                check_origin(browser, origin, lambda page: inspect_conflict(
                    page, positive["original_run_id"], args.captures, number))
                checkpoint(f"conflict {number} complete")
        finally:
            browser.close()


def check_origin(browser, origin, inspect):
    mutations, errors = [], []
    page = browser.new_page(viewport={"width": 1920, "height": 1080},
                            service_workers="block")

    def guard(route):
        request = route.request
        if request.method not in ("GET", "HEAD"):
            mutations.append((request.method, urlsplit(request.url).path))
            route.abort()
        elif not request.url.startswith(origin + "/"):
            route.abort()
        else:
            route.continue_()

    try:
        page.route("**/*", guard)
        page.on("pageerror", lambda error: errors.append(str(error)))
        assert page.goto(origin + "/").status == 200
        assert page.viewport_size == {"width": 1920, "height": 1080}
        page.locator("#overview-persisted-refresh").click()
        inspect(page)
        assert not mutations and not errors, (mutations, errors)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page.close()


def read_refusal(page, route_name, run, button, error):
    """Fetch once through the browser route, verify upstream bytes, deliver them unchanged.

    Response.json() on a browser Response can wait for the renderer's body
    even when the application intentionally ignores a non-2xx response.
    Route.fetch is bounded and returns the complete response from the actual
    restored GAMMA HTTP server; never synthesize an error or retry a GET.
    """
    origin = urlsplit(page.url)
    def target(url):
        parsed = urlsplit(url)
        return ((parsed.scheme, parsed.netloc) == (origin.scheme, origin.netloc)
                and parsed.path == f"/api/v1/{route_name}"
                and parse_qs(parsed.query) == {"run_id": [run]})

    received = []
    def capture(route):
        if route.request.method != "GET":
            route.abort()
            raise AssertionError("refusal read must be GET")
        assert not received, "unexpected repeated refusal read"
        checkpoint(f"{route_name} refusal upstream start")
        upstream = route.fetch(max_redirects=0, timeout=10000)
        try:
            raw = upstream.body()
            checkpoint(f"{route_name} refusal upstream HTTP {upstream.status}")
            received.append((upstream.status, json.loads(raw)))
            route.fulfill(response=upstream, body=raw)
            checkpoint(f"{route_name} refusal delivered")
        finally:
            upstream.dispose()

    page.route(target, capture)
    try:
        with page.expect_response(lambda r: target(r.url) and response_for(r, route_name, run),
                                  timeout=15000) as pending:
            page.locator(button).click()
        assert pending.value.status == 503
        expected = {"error": error, "operational_decision": "DENY", "production_authorized": False}
        assert received == [(503, expected)]
        checkpoint(f"{route_name} refusal HTTP/body verified")
    finally:
        page.unroute(target, capture)


def assert_verify_refusal(page, original):
    open_episode(page, original)
    checkpoint("refusal selection ready")
    read_refusal(page, "autonomous-progress", original,
                 "#overview-autonomy-read", "DISPATCH_UNVERIFIED")
    expect(page.locator("#overview-autonomy-state")).to_have_text(
        "Autonomous progress unavailable / DENY"
    )
    expect(page.locator("#overview-autonomy-cards")).to_be_hidden()
    expect(page.locator("#overview-autonomy-cards > div")).to_have_count(0)
    checkpoint("Verify refusal DOM verified")

def inspect_partial(page, original, captures):
    assert_verify_refusal(page, original)
    if captures:
        page.screenshot(path=captures / "partial-restore-deny-1920x1080.png")


def inspect_conflict(page, original, captures, number):
    assert_verify_refusal(page, original)
    if captures:
        page.screenshot(path=captures / f"conflicting-restore-{number}-verify-1920x1080.png")
    page.locator('.gamma-journey [data-ux="4"]').click()
    read_refusal(page, "resolution-memory", original,
                 "#overview-memory-read", "MEMORY_UNVERIFIED")
    expect(page.locator("#overview-memory-state")).to_have_text("Memory unavailable / DENY")
    expect(page.locator("#overview-memory-cases")).to_be_hidden()
    expect(page.locator("#overview-memory-cases > article")).to_have_count(0)
    checkpoint("Learn refusal DOM verified")
    if captures:
        page.screenshot(path=captures / f"conflicting-restore-{number}-learn-1920x1080.png")


if __name__ == "__main__":
    main()
