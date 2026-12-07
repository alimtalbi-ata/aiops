"""Verify the actual GAMMA container archive route, with no business requests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

from playwright.sync_api import sync_playwright

ROUTE='/archives/e32-cache'
DIGEST='f629e2658b4ecef4bef97f0d335dac3989ac3d27fea154e980b77bea56aaf770'

def require(ok,msg):
    if not ok: raise ValueError(msg)

def check(origin, page_file, out, disabled):
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
            and os.getenv('GITHUB_REF_NAME')=='qa/v3-convergence-e32-receipt-20261207' and os.getuid()!=0,'disposable CI required')
    u=urlsplit(origin)
    require(origin==f'http://127.0.0.1:{u.port}' and u.port==18080,'loopback GAMMA')
    page_bytes=page_file.read_bytes()
    require(hashlib.sha256(page_bytes).hexdigest()==DIGEST,'original rendered document')
    client=build_opener(ProxyHandler({}))
    def read(path, headers=None, method='GET'):
        try:
            with client.open(Request(origin+path,headers=headers or {},method=method),timeout=10) as r:
                return r.status,r.read(1048576)
        except HTTPError as r:
            return r.code,r.read(1048576)
    status,home=read('/')
    require(status==200,'GAMMA home')
    if disabled:
        require(b'href="/archives/e32-cache"' not in home and read(ROUTE)[0]==404,'default disabled')
        return
    require(b'href="/archives/e32-cache"' in home,'portal link')
    require(read(ROUTE)==(200,page_bytes),'exact native document')
    require(read(ROUTE,{'Origin':'https://foreign.invalid'})[0]==403,'foreign origin')
    require(read(ROUTE+'?run_id=foreign')[0]==404,'foreign path')
    require(read(ROUTE,method='POST')[0]==404,'no write route')
    out.mkdir(exist_ok=False)
    captures={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            for width,height in ((1920,1080),(1440,900)):
                ctx=browser.new_context(viewport={'width':width,'height':height},device_scale_factor=1,service_workers='block',accept_downloads=False)
                allowed=[];blocked=[]
                def fence(route):
                    req=route.request; x=urlsplit(req.url)
                    if (x.scheme,x.netloc)==('http',u.netloc) and req.method=='GET' and x.path in ('/',ROUTE) and not x.query:
                        allowed.append(x.path);route.continue_()
                    else:
                        blocked.append(req.method);route.abort()
                ctx.route('**/*',fence)
                ctx.route_web_socket('**/*',lambda ws:ws.close())
                page=ctx.new_page()
                page.goto(origin+'/',wait_until='domcontentloaded')
                link=page.get_by_role('link',name='E32 Cache | Historical LAB archive')
                require(link.count()==1,'one actual portal link')
                link.click()
                page.wait_for_url(origin+ROUTE)
                for marker in ('RUN-2EE074F2FDE95DAB','RECOVERED','Operational DENY','ARCHIVE ONLY','O001','O002','O003'):
                    require(marker in page.locator('body').inner_text(),'archive marker '+marker)
                require(page.locator('button,form,input').count()==0,'no intervention controls')
                require(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),'desktop width')
                require(allowed==['/',ROUTE],'only two page reads')
                png=page.screenshot(animations='disabled')
                require(png[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(png[16:20],'big')==width and int.from_bytes(png[20:24],'big')==height,'PNG viewport')
                name=f'gamma-e32-portal-{width}x{height}.png'
                (out/name).write_bytes(png)
                captures[name]={'sha256':hashlib.sha256(png).hexdigest(),'viewport':[width,height],'blocked_requests':len(blocked),'forwarded_routes':allowed}
                ctx.close()
        finally: browser.close()
    (out/'receipt.json').write_text(json.dumps({'classification':'V3_GAMMA_CONTAINER_E32_ARCHIVE_ROUTE_ONLY','result':'PASS',
        'source_sha':os.environ['GITHUB_SHA'],'archive_html_sha256':DIGEST,'historical_only':True,'live_runtime_bound':False,
        'production_authorized':False,'business_requests_forwarded':0,'captures':captures},sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('origin');a.add_argument('page',type=Path);a.add_argument('out',type=Path);a.add_argument('--disabled',action='store_true')
    x=a.parse_args();check(x.origin,x.page,x.out,x.disabled)
