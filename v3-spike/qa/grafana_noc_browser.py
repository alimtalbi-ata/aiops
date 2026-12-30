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
