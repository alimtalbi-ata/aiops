"""Capture the real disposable shop and provisioned Grafana dashboard."""
import concurrent.futures
import json
from pathlib import Path
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

opener=build_opener(ProxyHandler({}))
def request(path,port=8080,body=None):
    data=None if body is None else json.dumps(body).encode()
    req=Request(f"http://127.0.0.1:{port}"+path,data=data,headers={"Content-Type":"application/json","Idempotency-Key":str(uuid4())})
    with opener.open(req,timeout=8) as response:
        return json.load(response)

def traffic():
    end=time.monotonic()+65
    count=0
    while time.monotonic()<end:
        request("/api/catalog")
        if count%10==0:
            row=request("/api/orders",body={"items":[{"id":1,"qty":1}]})
            if row["replayed"] is not False: raise ValueError("unexpected replay")
        count+=1
        time.sleep(.15)
    return count

def main():
    out=Path(sys.argv[1])
    out.mkdir(parents=True,exist_ok=True)
    for _ in range(60):
        try:
            document=request("/api/dashboards/uid/novashop-lab",3000)
            dashboard=document["dashboard"]
            dashboard_url=document["meta"]["url"]
            if not dashboard_url.startswith("/d/novashop-lab/"): raise ValueError("unexpected dashboard URL")
            if len(dashboard["panels"])!=22: raise ValueError("dashboard inventory mismatch")
            break
        except (OSError,KeyError,ValueError):
            time.sleep(2)
    else: raise RuntimeError("Grafana dashboard not provisioned")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        counts=list(executor.map(lambda _:traffic(),range(4)))
    # Require real values through Grafana datasource proxy; do not mock them.
    from urllib.parse import urlencode
    expr='sum(rate(shop_http_requests_total{route=~"/api/catalog|/api/orders"}[1m]))'
    data=request("/api/datasources/proxy/uid/novashop-prom/api/v1/query?"+urlencode({"query":expr}),3000)
    if data["status"]!="success" or len(data["data"]["result"])!=1 or not float(data["data"]["result"][0]["value"][1])>0:
        raise ValueError("live Grafana datasource has no positive traffic measurement")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,env={**__import__("os").environ,"LANG":"en_US.UTF-8","LC_ALL":"en_US.UTF-8"})
        page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1,locale="en-US",timezone_id="UTC")
        page.goto("http://127.0.0.1:8080/",wait_until="networkidle")
        page.get_by_text("Casque Nova",exact=False).first.wait_for(timeout=30000)
        page.wait_for_function("document.querySelectorAll(\'#catalog img\').length === 8 && [...document.querySelectorAll(\'#catalog img\')].every(i => i.complete && i.naturalWidth > 0)")
        page.screenshot(path=str(out/"novashop-1920x1080.png"),full_page=True)
        diagnostics=[]
        page.on("pageerror",lambda e:diagnostics.append({"pageerror":str(e)}))
        page.on("console",lambda msg:diagnostics.append({"console":msg.text}) if msg.type=="error" else None)
        page.on("response",lambda r:diagnostics.append({"status":r.status,"url":r.url}) if r.status>=400 else None)
        locale_check=page.evaluate("({language:navigator.language, languages:navigator.languages, numberFormat:new Intl.NumberFormat(navigator.language).resolvedOptions().locale})")
        (out/"grafana-browser-locale.json").write_text(json.dumps(locale_check,indent=2))
        page.goto("http://127.0.0.1:3000"+dashboard_url+"?orgId=1&from=now-15m&to=now&timezone=utc",wait_until="domcontentloaded")
        try:
            page.get_by_text("Réplicas API sains",exact=False).first.wait_for(timeout=90000)
            page.wait_for_timeout(5000)
            page.screenshot(path=str(out/"grafana-novashop-1920x1080.png"))
            # Grafana lazily renders offscreen panels; use its direct panel view.
            page.goto("http://127.0.0.1:3000"+dashboard_url+"?orgId=1&from=now-15m&to=now&timezone=utc&viewPanel=17",wait_until="domcontentloaded")
            panel=page.get_by_text("S3 — santé du stockage",exact=False).first
            panel.wait_for(state="visible",timeout=60000)
            page.wait_for_timeout(5000)
            page.screenshot(path=str(out/"grafana-s3-1920x1080.png"))
        except Exception:
            # Preserve a failed UI state for diagnosis; never count it as a valid demo capture.
            page.screenshot(path=str(out/"grafana-diagnostic-FAIL.png"))
            (out/"grafana-diagnostic-FAIL.json").write_text(json.dumps({
                "classification":"FAILED_UI_CAPTURE",
                "url":page.url,"title":page.title(),
                "body":page.locator("body").inner_text(timeout=5000)[:12000]
            },ensure_ascii=False,indent=2))
            raise
        finally:
            (out/"grafana-browser-diagnostics.json").write_text(json.dumps({"url":page.url,"events":diagnostics[:200]},indent=2))
            browser.close()
    (out/"grafana-live.json").write_text(json.dumps({"classification":"LIVE_LAB_DASHBOARD","production_authorized":False,"catalog_requests":sum(counts),"traffic_query":data,"panels":len(dashboard["panels"])},indent=2))
if __name__=="__main__": main()
