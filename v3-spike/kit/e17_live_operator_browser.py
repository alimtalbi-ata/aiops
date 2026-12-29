"""CI-only actual Chromium operator journey; never mock the GAMMA transport."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from gamma_browser_evidence import BrowserEvidence, DesktopEvidence
from e17_readback import canonical_verification


class LiveOperatorBrowser:
    def __init__(self, origin, run_id, incident_id, evidence_dir, source_sha, refs):
        if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{4,5}', origin):
            raise ValueError('isolated loopback origin required')
        if int(origin.rsplit(':',1)[1]) in (7770,7777,7790):
            raise ValueError('protected port')
        self.origin,self.run_id,self.incident_id=origin,run_id,incident_id
        self.refs=refs
        self.captures=BrowserEvidence(evidence_dir,source_sha,'REAL_CHROMIUM_TO_PRODUCT_WORKER')
        self.desktop=DesktopEvidence(Path(evidence_dir)/'desktop',source_sha,run_id)
        self.executor=ThreadPoolExecutor(max_workers=1)
        self.pw=self.browser=self.page=None
        self.posts=[]
        self.errors=[]
        try:
            self._call(self._open)
        except BaseException:
            self.close()
            raise

    def _call(self, func, *args):
        return self.executor.submit(func,*args).result(timeout=180)

    def _capture(self,page,stage,selector,*,run_id=None,verdict=None):
        self.captures.capture(page,stage,selector,run_id=run_id,verdict=verdict)
        self.desktop.capture(page,stage,selector,verdict=verdict)

    def _open(self):
        from playwright.sync_api import sync_playwright,expect
        self.pw=sync_playwright().start()
        self.browser=self.pw.chromium.launch(headless=True)
        self.page=self.browser.new_page(viewport={'width':1440,'height':900})
        p=self.page
        p.on('pageerror',lambda error:self.errors.append(type(error).__name__))
        def record(req):
            if req.method=='POST' and req.url.startswith(self.origin+'/api/'):
                self.posts.append((req.url,req.post_data_json))
        p.on('request',record)
        p.goto(self.origin,wait_until='domcontentloaded')
        p.locator('#overview-persisted-refresh').click()
        expect(p.locator('#overview-persisted-status')).to_contain_text('persisted DEMO runs',timeout=30000)
        self._capture(p,'01-catalogue','#operator-overview')
        p.locator('#overview-persisted').select_option(self.run_id)
        p.locator('#overview-persisted-open').click()
        expect(p.locator('#overview-identity')).to_contain_text(self.incident_id,timeout=30000)
        expect(p.locator('#overview-identity')).to_contain_text(self.run_id)
        for ref in self.refs:
            expect(p.locator('#overview-evidence')).to_contain_text(ref['evidence_id']+' · '+ref['payload_hash'])
        p.get_by_text('Evidence identifiers and SHA-256',exact=True).evaluate('(e)=>e.parentElement.open=true')
        expect(p.locator('#e17-op-request')).to_be_enabled(timeout=30000)
        self._capture(p,'02-context-evidence','#overview-content',run_id=self.run_id)
        p.locator('#overview-timeline-open').click()
        expect(p.locator('#timeline-state')).to_contain_text(self.run_id,timeout=30000)
        self._capture(p,'03-timeline','#timeline-signals',run_id=self.run_id)
        p.locator('.gamma-journey [data-ux="2"]').click()
        policy=p.locator('#overview-policy-request')
        expect(policy).to_be_visible(timeout=30000)
        policy.click()
        expect(p.locator('#overview-policy')).to_contain_text('SIMULATE',timeout=30000)
        self._capture(p,'04-policy','#overview-content',run_id=self.run_id)
        assert not self.posts, 'implicit operator mutation'

    def _command(self,action,selector,body,expected):
        from playwright.sync_api import expect
        p=self.page
        url=self.origin+'/api/v1/e17/operator/'+action
        with p.expect_response(lambda r:r.url==url and r.request.method=='POST',timeout=45000) as event:
            command=p.locator(selector)
            expect(command).to_be_enabled()
            command.focus()
            expect(command).to_be_focused()
            command.press('Enter')
        response=event.value
        assert response.ok and response.request.post_data_json==body
        assert 'authorization' not in response.request.headers
        data=response.json()
        assert data['run_id']==self.run_id and data['operational_decision']=='DENY'
        assert data['production_authorized'] is False
        expect(p.locator('#e17-op-state')).to_contain_text(expected,timeout=30000)
        return data

    def request(self,run_id):
        assert run_id==self.run_id
        return self._call(self._request)

    def _request(self):
        data=self._command('request','#e17-op-request',{'run_id':self.run_id},'HUMAN_APPROVAL')
        self._capture(self.page,'05-hitl-request','#e17-operator-panel',run_id=self.run_id)
        return data

    def decide(self,run_id,key,approved):
        assert run_id==self.run_id and approved is True
        return self._call(self._decide,key)

    def _decide(self,key):
        data=self._command('decide','#e17-op-approve',{'run_id':self.run_id,'request_id':key,'approved':True},'SIMULATE_ONLY')
        self._capture(self.page,'06-hitl-approved','#e17-operator-panel',run_id=self.run_id)
        assert len(self.posts)==2 and all('/submit' not in url for url,_ in self.posts)
        return data

    def submit(self,run_id,approval):
        assert run_id==self.run_id
        return self._call(self._submit,approval)

    def _submit(self,approval):
        from playwright.sync_api import expect
        for value in approval.values():
            expect(self.page.locator('#e17-op-receipt')).to_contain_text(value)
        data=self._command('submit','#e17-op-submit',{'run_id':self.run_id,**approval},'SUBMITTED / DENY — Verify UNKNOWN')
        expect(self.page.locator('#e17-op-submit')).to_be_disabled()
        assert len(self.posts)==3 and [url.rsplit('/',1)[1] for url,_ in self.posts]==['request','decide','submit']
        self._capture(self.page,'07-worker-submitted','#e17-operator-panel',run_id=self.run_id,verdict='UNKNOWN')
        return data

    def verify(self,verification,receipt,receipt_hash):
        return self._call(self._verify,verification,receipt,receipt_hash)

    def _verify(self,verification,receipt,receipt_hash):
        from playwright.sync_api import expect
        p=self.page
        p.locator('#overview-verify-open').click()
        p.locator('#e17-catalog-read').click()
        expect(p.locator('#e17-catalog-state')).to_contain_text('distinct candidates',timeout=30000)
        p.locator('#e17-catalog-choice').select_option(verification['comparison_run_id'])
        with p.expect_response(lambda r:r.url.startswith(self.origin+'/api/v1/e17/recovery?'),timeout=45000) as event:
            p.locator('#e17-read').click()
        response=event.value
        assert response.ok
        data=response.json()
        assert canonical_verification(data['verification'])==canonical_verification(verification)
        assert data['worker']['action_receipt']==receipt and data['worker']['action_receipt_sha256']==receipt_hash
        expect(p.locator('#e17-state')).to_have_text(verification['status']+' — server-verified synthetic lab measurements / DENY',timeout=30000)
        expect(p.locator('#e17-chart')).to_be_visible()
        assert not self.errors and len(self.posts)==3
        self._capture(p,'08-verify-audit','#e17-recovery',run_id=self.run_id,verdict=verification['status'])
        self.desktop.complete()
        self.captures.complete()
        return {'browser_triggered_worker':True,'browser_verify_match':True,'browser_command_count':3,
                'browser_capture_count':len(self.captures.manifest['captures'])}

    def close(self):
        def stop():
            try:
                if self.browser is not None:self.browser.close()
            finally:
                if self.pw is not None:self.pw.stop()
        try:self._call(stop)
        finally:self.executor.shutdown(wait=True,cancel_futures=True)
