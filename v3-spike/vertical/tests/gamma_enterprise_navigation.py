"""Isolated Enterprise navigation gate, without backend access."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import enterprise_status_portal as portal


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    html = portal.with_link(
        (ROOT / "operator.html").read_bytes()
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                device_scale_factor=1,
                offline=True,
                service_workers="block",
            )
            context.route("**/*", lambda route: route.abort())

            page = context.new_page()
            page.set_content(html.decode("utf-8"))

            link = page.locator(
                'header a[href="/enterprise/status"]'
            )
            expect(link).to_have_count(1)
            expect(link).to_be_visible()

            bounds = link.bounding_box()
            assert bounds is not None
            assert bounds["x"] >= 0
            assert bounds["y"] >= 0
            assert bounds["x"] + bounds["width"] <= 1920
            assert bounds["y"] + bounds["height"] <= 1080

            image = out / "enterprise-navigation.png"
            page.screenshot(path=str(image))

            report = {
                "classification": "STATIC_GAMMA_BROWSER_LAB",
                "result": "PASS",
                "source_sha": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"],
                    text=True,
                    cwd=ROOT,
                ).strip(),
                "viewport": [1920, 1080],
                "link_bounds": bounds,
                "network_blocked": True,
                "production_authorized": False,
                "screenshot_sha256": hashlib.sha256(
                    image.read_bytes()
                ).hexdigest(),
            }
            (out / "navigation-report.json").write_text(
                json.dumps(report, indent=2)
            )
            print(json.dumps(report, indent=2))
        finally:
            browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
