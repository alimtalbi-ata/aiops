"""Measure case dispatch at the local Chromium recipe CLI boundary."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import sys
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parent
recipe = root / "check_autonomous_verify_hd.py"
# This CLI-only test never launches a browser. Keep it independent of the Python driver.
with patch.dict(sys.modules, {"playwright.sync_api": Mock(spec=["expect", "sync_playwright"])}):
    module = runpy.run_path(str(recipe))
main = module["main"]
scope = main.__globals__
base = ["http://127.0.0.1:21001", "http://127.0.0.1:21002",
        "http://127.0.0.1:21003", "positive.json", "negative.json"]

def receipt(_path, state):
    pair = "AB" if state == "RECOVERED" else "CD"
    return {"original_run_id": "RUN-" + pair[0] * 16,
            "comparison_run_id": "RUN-" + pair[1] * 16}

class Browser:
    def launch(self, **_kwargs):
        return self

    def close(self):
        pass

@contextmanager
def chromium():
    yield type("Playwright", (), {"chromium": Browser()})

for count in range(6):
    controls = []
    def check_origin(_browser, origin, inspect):
        previous = len(controls)
        inspect(None)
        assert len(controls) == previous + 1
        assert origin.startswith("http://127.0.0.1:")
    args = base + [arg for port in range(21004, 21004 + count)
                   for arg in ("--conflicting-origin", f"http://127.0.0.1:{port}")]
    if count == 5:
        args = args[:-4]
        args[-1] = args[-3] + "/"
    replacements = {
        "receipt": receipt,
        "sync_playwright": chromium,
        "check_origin": check_origin,
        "inspect_standard_case": lambda *_: controls.append("ordinary"),
        "inspect_partial_case": lambda *_: controls.append("partial"),
        "inspect_conflict": lambda *_: controls.append("conflict"),
    }
    with patch.object(sys, "argv", [str(recipe)] + args), patch.dict(scope, replacements):
        try:
            main()
        except SystemExit as error:
            assert count != 3 and error.code == 2 and not controls
            print("Rejected", count if count != 5 else "duplicate")
            continue
        assert count == 3
    assert controls == ["ordinary", "ordinary", "partial"] + ["conflict"] * count
    print(f"Accepted {count} conflict origin(s); scheduled {len(controls)} browser case(s)")
