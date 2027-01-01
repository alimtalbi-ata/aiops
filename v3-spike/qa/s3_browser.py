import json
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

base="http://127.0.0.1:13000"
root=Path("v3-spike/vertical")
ext=str((root/"copilot").resolve())
cases=json.loads((root/"copilot/incidents.json").read_text())
with sync_playwright() as pw, TemporaryDirectory() as tmp, pw.chromium.launch_persistent_context(
        tmp,channel="chromium",args=["--disable-extensions-except="+ext,"--load-extension="+ext]) as ctx:
    page=ctx.new_page()
    for key,c in cases.items():
        uid="gamma-s3-"+key
        expected=json.loads((root/f"noc/{uid}.json").read_text())
        response=page.request.get(base+"/api/dashboards/uid/"+uid)
        assert response.ok
        board=response.json()["dashboard"]
        assert len(board["panels"])==8
        assert [x.get("targets") for x in board["panels"]]==[x.get("targets") for x in expected["panels"]]
        for width,height in [(1920,1080),(1440,900)]:
            page.set_viewport_size(dict(width=width,height=height))
            page.goto(base+"/d/"+uid+"/noc?theme=dark&kiosk")
            page.wait_for_timeout(5200)
            text=page.locator("body").inner_text()
            assert page.get_by_text("Incident",exact=True).last.bounding_box()["y"] < height-18
            print(uid,width,text[:540],flush=True)
            page.screenshot(path=f"shots/{uid}-{width}.png",style="#gamma-assistant{visibility:hidden!important}")
            assert all(x in text for x in ["GLPI nº "+key,c["run"],c["evidence"],"Contrôle","Incident","Temps de réponse","Réponses HTTP"])
            assert not any(x in text for x in ["No data","Panel plugin not found","Data source not found"])
            assert ("Non remesuré" in text)==(key=="3")
            assert str(max(r[2] for r in c["during"])) in text
            assert str(max(r[2] for r in c["after"])) in text
            page.locator("#gamma-assistant #launch").click(timeout=7000)
            assert "GLPI nº "+key in page.locator("#gamma-assistant #scope").inner_text()
            assert page.locator("#gamma-assistant #propose").is_hidden()
            page.locator("#gamma-assistant #proof").click()
            assert c["evidence"] in page.locator("#gamma-assistant #feed").inner_text()
            print("GRAFANA_S3_COMPARISON_PASS",key,width,flush=True)
