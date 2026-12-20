"""Receiver probe navigation regression, using isolated DOM fixtures."""
import os
import unittest
from playwright.sync_api import sync_playwright
from e17_demo_console_browser import select_gamma_verify

RID="RUN-0123456789ABCDEF"

FIXTURE="""<header><details><summary>Outils techniques du LAB</summary>
<nav><a href="#e17-recovery">Measured E17 recovery</a></nav></details></header>
<button id="overview-verify-open">Use selected Run for Verify</button>
<section id="e17-recovery"><input id="e17-original"><button id="e17-catalog-read">Read persisted comparison candidates</button></section>
<style>[data-ux-technical-closed]{display:none!important}</style>
<script>
const menu=document.querySelector('header details'), section=document.querySelector('#e17-recovery');
function sync(){section.toggleAttribute('data-ux-technical-closed',!menu.open)}
menu.addEventListener('toggle',sync);
document.addEventListener('click',e=>{if(e.target.closest('a[href="#e17-recovery"]')){menu.open=true;sync()}},true);
document.querySelector('#overview-verify-open').onclick=()=>document.querySelector('#e17-original').value='RUN-0123456789ABCDEF';
sync();
</script>"""


class GammaVerifyNavigation(unittest.TestCase):
    def test_closed_and_open_disclosure_and_legacy_visible(self):
        with sync_playwright() as pw:
            options={"headless":True}
            if os.environ.get("TEST_CHROMIUM_EXECUTABLE"):
                options["executable_path"]=os.environ["TEST_CHROMIUM_EXECUTABLE"]
            browser=pw.chromium.launch(**options)
            try:
                for mode in ("closed","open","legacy"):
                    with self.subTest(mode=mode):
                        page=browser.new_page()
                        page.set_content(FIXTURE)
                        if mode=="open":
                            page.locator("header summary").click()
                            page.locator("#e17-recovery").wait_for(state="visible")
                        elif mode=="legacy":
                            page.evaluate("document.querySelector('header').remove();document.querySelector('#e17-recovery').removeAttribute('data-ux-technical-closed')")
                        select_gamma_verify(page,RID)
                        self.assertEqual(page.locator("#e17-original").input_value(),RID)
                        self.assertTrue(page.locator("#e17-catalog-read").is_visible())
                        page.close()
            finally:
                browser.close()


if __name__=="__main__":
    unittest.main()
