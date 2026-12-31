from playwright.sync_api import sync_playwright
base="http://127.0.0.1:13000"
with sync_playwright() as pw:
    with pw.chromium.launch() as browser:
        p=browser.new_page(viewport={"width":1920,"height":1080})
        for uid,n in [('gamma-core-noc',16),('gamma-shop-noc',22),('gamma-archive',8)]:
            r=p.request.get(base+"/api/dashboards/uid/"+uid)
            assert r.ok and len(r.json()['dashboard']['panels'])==n,uid
        p.goto(base+"/d/gamma-archive/noc?theme=dark&kiosk")
        p.wait_for_timeout(6000)
        t=p.locator('body').inner_text()
        print(t[:1200])
        p.screenshot(path="shots/grafana-noc.png")
        assert "812.891" in t and "200" in t and "No data" not in t and "Panel plugin not found" not in t
        uid="gamma-vcenter"
        r=p.request.get(base+"/api/dashboards/uid/"+uid)
        assert r.ok and len(r.json()['dashboard']['panels'])==6
        p.goto(base+"/d/"+uid+"/noc?theme=dark&kiosk")
        p.wait_for_timeout(5000)
        t=p.locator('body').inner_text()
        print(t[:900])
        p.screenshot(path="shots/grafana-vcenter.png")
        assert all(term in t for term in ("NOT_RECOVERED","Rétablissement","Réponses","Échecs"))
        assert "No data" not in t and "Panel plugin not found" not in t
        assert " ms" not in t and {"0","5","4","3"}.issubset(t.split()),t
        uid="gamma-guided"
        r=p.request.get(base+"/api/dashboards/uid/"+uid)
        assert r.ok and len(r.json()['dashboard']['panels'])==6
        p.goto(base+"/d/"+uid+"/noc?theme=dark&kiosk")
        p.wait_for_timeout(5000)
        t=p.locator('body').inner_text()
        print(t[:900])
        p.screenshot(path="shots/grafana-guided.png")
        assert all(term in t for term in ("40 ms","160 ms","120 ms","Preuves vérifiées","Nœuds potentiels"))
        assert "No data" not in t and "Panel plugin not found" not in t
    from pathlib import Path
    from tempfile import TemporaryDirectory
    ext=str(Path("v3-spike/vertical/copilot").resolve())
    with TemporaryDirectory() as tmp, pw.chromium.launch_persistent_context(tmp,channel="chromium",args=["--disable-extensions-except="+ext,"--load-extension="+ext],viewport={"width":1920,"height":1080}) as ctx:
        p=ctx.new_page()
        p.goto(base+"/d/gamma-guided/noc?theme=dark&kiosk")
        p.wait_for_timeout(5000)
        p.locator("#gamma-assistant #launch").click()
        p.locator("#gamma-assistant #ask").fill("Quel tableau Grafana ?")
        p.locator("#gamma-assistant #send").click()
        assert p.locator("#gamma-assistant #propose").is_hidden()
        p.screenshot(path="shots/copilot-grafana.png")
        import json
        for tid,code in [(2,"503"),(3,"404"),(4,"812.891")]:
            uid="gamma-s3-"+str(tid)
            board=json.loads(Path("v3-spike/vertical/noc/"+uid+".json").read_text())
            got=p.request.get(base+"/api/dashboards/uid/"+uid).json()["dashboard"]
            assert len(got["panels"])==8
            for src,dst in zip(board["panels"],got["panels"]):
                assert src.get("targets")==dst.get("targets")
            p.goto(base+"/d/"+uid+"/noc?theme=dark&kiosk")
            p.wait_for_timeout(5500)
            body=p.locator("body").inner_text()
            print(uid,body[:610],flush=True)
            p.screenshot(path="shots/"+uid+".png",style="#gamma-assistant{visibility:hidden!important}")
            assert all(x in body for x in ["GLPI nº "+str(tid),code,"Temps de réponse","Réponses HTTP","EVD-","RUN-"])
            assert not any(x in body for x in ["No data","Panel plugin not found","Data source not found"])
            p.locator("#gamma-assistant #launch").click(timeout=7000)
            assert "GLPI nº "+str(tid) in p.locator("#gamma-assistant #scope").inner_text()
            assert p.locator("#gamma-assistant #propose").is_hidden()
            p.locator("#gamma-assistant #proof").click()
            assert board["description"].split(" · ")[3] in p.locator("#gamma-assistant #feed").inner_text()
            print("GAMMA_GRAFANA_S3_PASS",tid,flush=True)
        uid="gamma-redis"
        expected=json.loads(Path("v3-spike/vertical/noc/gamma-redis.json").read_text())
        got=p.request.get(base+"/api/dashboards/uid/"+uid).json()["dashboard"]
        assert len(got["panels"])==8
        assert [x.get("targets") for x in got["panels"]]==[x.get("targets") for x in expected["panels"]]
        p.goto(base+"/d/gamma-redis/noc?theme=dark&kiosk")
        p.wait_for_timeout(5000)
        body=p.locator("body").inner_text()
        print(body[:950],flush=True)
        p.screenshot(path="shots/gamma-redis.png",style="#gamma-assistant{visibility:hidden!important}")
        assert all(x in body for x in ["Indisponible","Disponible","201","200","Relecture","redis.json"])
        assert "No data" not in body and "S3" not in body
        p.locator("#gamma-assistant #launch").click(timeout=6500)
        assert p.locator("#gamma-assistant #propose").is_hidden()
        p.locator("#gamma-assistant #proof").click()
        assert "redis.json" in p.locator("#gamma-assistant #feed").inner_text()
        print("GAMMA_REDIS_PASS")
