"""Capture a real GAMMA HTTP readback and matching DOM Run; never use fixture injection.

This is a collector, not an admission authority. The operator must supply the
actual LAB GAMMA service URL and read-only JSON endpoint for the same Run.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate_target(page_url, api_url, run_id, source_sha, selector):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", run_id) is not None, "invalid Run")
    require(re.fullmatch(r"[a-f0-9]{40}", source_sha) is not None, "invalid source SHA")
    require(isinstance(selector, str) and selector.strip() and len(selector) <= 160, "invalid DOM selector")
    a, b = urlparse(page_url), urlparse(api_url)
    require(a.scheme in ("http", "https") and b.scheme == a.scheme and
            a.netloc == b.netloc and a.hostname in ("localhost", "127.0.0.1") and
            a.username is None and a.password is None and
            b.username is None and b.password is None and
            not a.fragment and not b.fragment,
            "only same-origin loopback LAB service accepted")


def extract_run(payload):
    require(isinstance(payload, dict), "invalid HTTP JSON payload")
    candidates = []
    if isinstance(payload.get("run_id"), str):
        candidates.append(payload["run_id"])
    for parent in ("snapshot", "core"):
        section = payload.get(parent)
        if isinstance(section, dict) and isinstance(section.get("run"), dict):
            nested = section["run"].get("run_id")
            if isinstance(nested, str):
                candidates.append(nested)
    require(len(set(candidates)) <= 1, "conflicting Run identities in HTTP payload")
    return candidates[0] if candidates else None


def evidence_identity(payload):
    rows = payload.get("snapshot", {}).get("evidence") if isinstance(payload.get("snapshot"), dict) else None
    require(isinstance(rows, list) and len(rows) == 3, "missing measured S3 Evidence")
    require(all(isinstance(row, dict) for row in rows), "invalid Evidence rows")
    roles = {row.get("observation_role"): row.get("evidence_id") for row in rows}
    require(set(roles) == {"BASELINE", "FAULT", "REFRESH"}, "incomplete Evidence roles")
    require(len({row.get("observation_role") for row in rows}) == 3, "duplicate Evidence roles")
    require(len({row.get("evidence_id") for row in rows}) == 3, "duplicate Evidence identity")
    require(all(isinstance(value, str) and re.fullmatch(r"EVD-[A-F0-9]{16}", value) for value in roles.values()), "invalid Evidence ID")
    return roles


def validate_live_payload(payload, run_id, expected_evidence=None, source_sha=None):
    require(isinstance(payload, dict), "invalid HTTP JSON payload")
    require(payload.get("production_authorized") is False, "missing LAB production guard")
    require(payload.get("classification") == "E34_INDEPENDENT_SAMPLE_LAB",
            "HTTP response is not a measured E34 S3 sample")
    require(payload.get("result") == "PASS" and payload.get("operational_decision") == "DENY",
            "unqualified S3 observation or unexpected decision")
    require(isinstance(payload.get("snapshot"), dict) and
            isinstance(payload["snapshot"].get("run"), dict) and
            payload["snapshot"]["run"].get("run_id") == run_id,
            "measured S3 snapshot Run missing or foreign")
    require(extract_run(payload) == run_id, "foreign HTTP Run")
    if source_sha is not None:
        require(payload.get("source_sha") == source_sha, "HTTP source SHA differs from independent S3 receipt")
    roles = evidence_identity(payload)
    require(all(row.get("run_id") == run_id for row in payload["snapshot"]["evidence"]), "foreign Evidence Run")
    if expected_evidence is not None:
        require(roles == expected_evidence, "HTTP Evidence differs from independent S3 receipt")
    return run_id


def collect(page_url, api_url, run_id, out, source_sha, selector, trigger=None, s3_receipt=None):
    validate_target(page_url, api_url, run_id, source_sha, selector)
    require(s3_receipt is not None and s3_receipt.is_file(), "independent S3 receipt required")
    original = json.loads(s3_receipt.read_text())
    require(original.get("source_sha") == source_sha, "foreign S3 source SHA")
    validate_live_payload(original, run_id)
    expected_evidence = evidence_identity(original)
    require(out.exists() and out.is_dir(), "existing output directory required")
    require(not (out / "gamma-live-audit.json").exists(), "audit already exists")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            responses = []
            page.on("response", lambda r: responses.append(r) if r.url == api_url else None)
            page.goto(page_url, wait_until="networkidle")
            require(page.url == page_url, "GAMMA page redirected")
            if trigger:
                require(page.locator(trigger).count() == 1, "missing or ambiguous GAMMA readback trigger")
                page.locator(trigger).click()
                page.wait_for_load_state("networkidle")
            # An actual page HTTP request must produce the JSON response.
            require(len(responses) == 1 and responses[0].status == 200,
                    "GAMMA page did not make exactly one successful readback")
            require(responses[0].request.method == "GET", "readback was not read-only GET")
            require(responses[0].url == api_url and not responses[0].request.redirected_from,
                    "redirected or substituted HTTP readback")
            require(responses[0].headers.get("content-type", "").split(";")[0].strip().lower() == "application/json",
                    "readback was not JSON")
            payload = responses[0].json()
            validate_live_payload(payload, run_id, expected_evidence, source_sha)
            dom = page.locator(selector)
            require(dom.count() == 1 and dom.inner_text().strip() == run_id,
                    "foreign or ambiguous DOM Run")
            # The operator timeline must reflect the measured HTTP rows, not a static success story.
            fault = payload["snapshot"].get("observations", {}).get("FAULT", {})
            def statuses(items):
                require(isinstance(items, list) and len(items) == 3 and
                        all(type(item) is dict and type(item.get("status")) is int for item in items),
                        "missing three measured media HTTP statuses")
                return " / ".join(str(item["status"]) for item in items)
            expected_timeline = {
                "#media-before": statuses(payload.get("before")),
                "#media-fault": statuses(fault.get("media")),
                "#media-after": statuses(payload.get("after")),
            }
            require(fault.get("s3", {}).get("triggered") is True,
                    "S3 fault not confirmed by Evidence")
            for css, expected in expected_timeline.items():
                node = page.locator(css)
                require(node.count() == 1 and node.inner_text().strip() == expected,
                        "GAMMA timeline differs from measured media: " + css)
            scenario_node = page.locator("#scenario")
            require(scenario_node.count() == 1 and
                    scenario_node.inner_text().strip() == fault["s3"]["scenario_id"] == "NOVASHOP_S3_DOWN",
                    "GAMMA scenario differs from measured S3 Evidence")
            expected_stages = {
                "#stage-detect": "Panne S3 observée",
                "#stage-evidence": "3 Evidence liées au Run",
                "#stage-policy": "DENY — action refusée",
                "#stage-worker": "Non attesté",
                "#stage-verify": "Non attesté",
            }
            for css, expected in expected_stages.items():
                node = page.locator(css)
                require(node.count() == 1 and node.inner_text().strip() == expected,
                        "GAMMA AIOPS stage misrepresents evidence: " + css)
            name = "gamma-live-run-1920x1080.png"
            shot = out / name
            require(not shot.exists(), "capture already exists")
            try:
                page.screenshot(path=str(shot), animations="disabled")
                require(dom.count() == 1 and dom.inner_text().strip() == run_id,
                        "DOM Run changed during capture")
                require(len(responses) == 1, "readback changed or repeated during capture")
                validate_live_payload(responses[0].json(), run_id, expected_evidence, source_sha)
            except Exception:
                shot.unlink(missing_ok=True)
                raise
            record = {"file": name, "sha256": hashlib.sha256(shot.read_bytes()).hexdigest(),
                      "run_id": run_id}
            audit = {"classification": "GAMMA_E34_HTTP_DOM_COLLECTOR",
                     "source_sha": source_sha, "run_id": run_id,
                     "run_captures": [record],
                     "live_service_readback": True,
                     "live_readback": {"run_id": extract_run(payload),
                                       "dom_run_id": dom.inner_text().strip(),
                                       "source": "HTTP_RESPONSE", "new_http_requests": len(responses)},
                     "production_authorized": False}
            (out / "gamma-live-audit.json").write_text(json.dumps(audit, indent=2, sort_keys=True))
            return audit
        finally:
            browser.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--page-url", required=True)
    p.add_argument("--api-url", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--source-sha", required=True)
    p.add_argument("--dom-run-selector", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--s3-receipt", type=Path, required=True, help="original independent.json")
    p.add_argument("--trigger-selector", help="click the existing GAMMA readback control")
    args = p.parse_args()
    print(json.dumps(collect(args.page_url, args.api_url, args.run_id,
                             args.out, args.source_sha, args.dom_run_selector, args.trigger_selector, args.s3_receipt)))


if __name__ == "__main__":
    main()
