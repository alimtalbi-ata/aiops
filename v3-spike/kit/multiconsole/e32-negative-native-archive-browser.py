"""Read-only desktop capture of the exact native E32 archive export, never a live portal."""
import argparse, hashlib, json, importlib
from pathlib import Path
from playwright.sync_api import sync_playwright


def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, msg):
    if not ok: raise ValueError(msg)

def capture(archive, output, expected_zip_sha256, executable=None):
    p=importlib.import_module('e32-negative-demo-projection').project(archive,expected_zip_sha256)
    html=importlib.import_module('e32-negative-gamma-archive').render(archive,expected_zip_sha256).encode()
    c=p['case']
    require(p['historical_only'] is True and p['live_runtime_bound'] is False and p['production_authorized'] is False,'archive boundary')
    output.mkdir(exist_ok=False)
    results={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
        version=browser.version
        try:
            for w,h in ((1920,1080),(1600,1000),(1440,900)):
                ctx=browser.new_context(viewport={'width':w,'height':h},device_scale_factor=1,service_workers='block',accept_downloads=False,offline=True)
                requests=[]
                ctx.route('**/*',lambda route:(requests.append(route.request.url),route.abort()))
                ctx.route_web_socket('**/*',lambda ws:ws.close())
                page=ctx.new_page();page.set_content(html.decode('utf-8'),wait_until='load')
                body=page.locator('body').inner_text()
                for marker in ('ARCHIVE ONLY',c['run_id'],c['incident_id'],c['temporal_run_id'],c['core_status'],'NOT_RECOVERED','Recorded Core closure','Operational DENY',*(e['evidence_id'] for e in c['original_signals'].values())):
                    require(marker in body,'missing marker '+marker)
                require(page.locator('button,form,input,script').count()==0,'intervention control')
                require(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),'horizontal overflow')
                require(page.locator('meter').evaluate_all('(nodes)=>nodes.map(n=>n.value)')==[5,0,0],'physical measures')
                for label,locator in [('overview',None),('closure',page.locator('section').filter(has=page.get_by_role('heading',name='Recorded Core closure — independent API readback')) )]:
                    if locator is not None: locator.scroll_into_view_if_needed()
                    png=page.screenshot(animations='disabled')
                    require(png[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(png[16:20],'big')==w and int.from_bytes(png[20:24],'big')==h,'PNG viewport')
                    name=f'gamma-e32-archive-{label}-{w}x{h}.png';(output/name).write_bytes(png)
                    results[name]={'sha256':sha(png),'viewport':[w,h],'scroll_y':page.evaluate('scrollY')}
                require(not requests,'unexpected network request')
                ctx.close()
        finally: browser.close()
    receipt={'classification':'V3_E32_NEGATIVE_SIGNED_OFFLINE_ARCHIVE_BROWSER_ONLY','result':'PASS','source_sha':p['source_sha'],'receiver_run':p['receiver_run'],'run_id':c['run_id'],'archive_sha256':expected_zip_sha256,'html_sha256':sha(html),'browser_version':version,'historical_only':True,'live_runtime_bound':False,'native_import_qualified':False,'production_authorized':False,'learn_eligible':False,'network_requests':0,'captures':results}
    (output/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    return receipt

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('archive',type=Path);a.add_argument('output',type=Path);a.add_argument('--chromium');a.add_argument('--expected-zip-sha256',required=True);x=a.parse_args();print(json.dumps(capture(x.archive,x.output,x.expected_zip_sha256,x.chromium),indent=2))
