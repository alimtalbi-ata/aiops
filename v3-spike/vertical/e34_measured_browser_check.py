"""Synthetic DOM regression only. Never contacts a LAB or grants closure."""
from playwright.sync_api import sync_playwright
from test_e34_measured_http import measured, RUN
from pathlib import Path
html = Path(__file__).with_name('e34_measured_operator.html').read_text()
data = measured()
data['before'] = data['after'] = [dict(status=200)] * 3
data['snapshot']['observations'] = {'FAULT': dict(s3=dict(triggered=True, scenario_id='NOVASHOP_S3_DOWN'), media=[dict(status=503)] * 3)}
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome')
    p = b.new_page()
    p.set_default_timeout(5000)
    p.route('**/*', lambda r: r.fulfill(json=data) if '/api/' in r.request.url else r.fulfill(body=html, content_type='text/html'))

    def load():
        p.goto('http://127.0.0.1/operator.html?run=' + RUN)
        p.wait_for_function("!document.querySelector('#status').textContent.startsWith('Aucune')")
    for w, h in [(1440, 900), (1600, 1000), (1920, 1080)]:
        p.set_viewport_size(dict(width=w, height=h))
        load()
        print(w, p.evaluate('document.documentElement.scrollHeight'), p.locator('.phase p + strong').all_text_contents())
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert p.locator('.phase p + strong').all_text_contents() == [str(n) + '/3 réponses HTTP 2xx' for n in [3, 0, 3]]
        assert p.locator('#stage-worker').inner_text() == 'Non attesté'
    data['after'] = [dict(status=200), dict(status=503), dict(status=200)]
    load()
    assert p.locator('#media-after + strong').inner_text().startswith('2/3')
    data['worker_temporal_verified'] = True
    load()
    assert p.locator('#status').inner_text().startswith('Lecture refusée')
    b.close()
