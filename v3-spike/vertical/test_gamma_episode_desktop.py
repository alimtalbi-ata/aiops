"""Native Chromium UI over real modeled episode generator; API fixture, not Core integration."""
import hashlib
import json
import os
from pathlib import Path
import threading
import unittest
from enterprise_clock import model
from enterprise_episodes import modeled, validate_graph
from enterprise_context import digest
from test_enterprise_context import graph
from http_demo import server

class EpisodeDesktop(unittest.TestCase):
    def test_modeled_episode_views_and_clear_on_rejection(self):
        from playwright.sync_api import sync_playwright, expect
        rows=[{**r,"related_cases":[],"episode_sha256":digest(r)}
              for tick in range(1,9) for r in modeled(model(tick))]
        validate_graph(rows,graph())
        payload={"classification":"SYNTHETIC_MULTITICK_EPISODES_E12","current_tick":8,
                 "records":rows,"unavailable_pre_e12_ticks":[],
                 "production_authorized":False,"operational_decision":"DENY"}
        dest=os.getenv("GAMMA_EPISODE_CAPTURES")
        out=Path(dest) if dest else None
        if out: out.mkdir(parents=True,exist_ok=True)
        captures={}
        with server() as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1)
                        page.route("**/api/v1/enterprise-episodes",lambda route:route.fulfill(json=payload))
                        page.goto("http://127.0.0.1:%d/"%http.server_port)
                        page.locator("#episodes-read").click()
                        expect(page.locator("#episode-select option")).to_have_count(4)
                        for episode in sorted({r["episode_id"] for r in rows}):
                            page.locator("#episode-select").select_option(episode)
                            visual=page.locator("#episode-visual")
                            expect(visual.locator("article")).to_have_count(8)
                            expect(visual).to_contain_text("observed recovery UNKNOWN")
                            expect(visual).to_contain_text("Policy DENY")
                            expect(page.locator("#episode-open")).to_be_disabled()
                            if out:
                                page.locator("#enterprise-episodes").scroll_into_view_if_needed()
                                page.locator("#episodes-read").evaluate("(el) => el.scrollIntoView({block:'start'})")
                                name=episode+".png"
                                page.screenshot(path=str(out/name),animations="disabled")
                                captures[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
                        payload["production_authorized"]=True
                        page.locator("#episodes-read").click()
                        expect(page.locator("#episode-select option")).to_have_count(0)
                        expect(page.locator("#episode-visual article")).to_have_count(0)
                        expect(page.locator("#episode-open")).to_be_disabled()
                    finally: browser.close()
            finally: http.shutdown();thread.join(5)
        if out:
            (out/"receipt.json").write_text(json.dumps({"classification":"MODELED_EPISODE_UI_FIXTURE_ONLY",
                "source_sha":os.getenv("GITHUB_SHA"),"workflow_run_id":os.getenv("GITHUB_RUN_ID"),
                "result":"PASS","episodes":4,"modeled_ticks":32,"captures":captures,
                "core_integration_qualified":False,"observed_recovery_established":False,
                "production_authorized":False},indent=2)+"\n")

if __name__=="__main__": unittest.main()
