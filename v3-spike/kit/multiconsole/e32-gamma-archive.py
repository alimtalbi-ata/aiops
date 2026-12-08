"""GAMMA archive-only dossier, derived from the exact signed E32 receipt."""
import argparse
import html
import importlib
from pathlib import Path


def render(archive, *, native_signed=False):
    module = importlib.import_module('e32-cache-demo-projection')
    p = (module.project_native if native_signed else module.project)(archive)
    c = p['case']
    esc = lambda v: html.escape(str(v), quote=True)
    def facts(items):
        return ''.join(f'<div class="fact"><span>{esc(k)}</span><strong>{esc(v)}</strong></div>' for k, v in items)
    probes = ''.join(f'<article class="probe {"bad" if n==0 else "ok"}"><span>{esc(label)}</span><b>{n}<small>/5</small></b><meter min="0" max="5" value="{n}"></meter></article>' for label, n in [("Baseline", c['probe_successes']['baseline']), ("Incident", c['probe_successes']['incident']), ("After action", c['probe_successes']['after'])])
    evidence = ''.join(f'<tr><td>{esc(k)}</td><td>{esc(e["evidence_id"])}</td><td class="hash">{esc(e["payload_hash"])}</td></tr>' for k,e in sorted(c['original_signals'].items()))
    scope = facts([('Run',c['run_id']),('Incident',c['incident_id']),('Resource',c['resource']),('Target',c['target_id'])])
    receipts = facts([('Review',c['review_id']),('Admission',c['admission_id']),('Policy readback SHA-256',c['policy_readback_sha256']),('Action SHA-256',c['action_sha256']),('Temporal history SHA-256',c['temporal_history_sha256']),('Verify SHA-256',c['verify_record_sha256'])])
    provenance = facts([('Product source SHA',p['source_sha']),('Receiver run',p['receiver_run']),('Original artifact',p['artifact_id']),('Archive SHA-256',p['archive_sha256'])])
    terminal = ''
    related = 'Related qualified historical consoles:</strong> GLPI, Prometheus and Grafana (separate imports).'
    if native_signed:
        terminal = '<section><h2>Recorded Core closure — independent API readback</h2><div class="facts">'+facts([('Core status',c['recorded_core_status']),('Run version',c['recorded_core_version']),('RECONCILE',c['recorded_reconcile_stage']),('Event sequence',c['recorded_event_sequence']),('Temporal execution UUID',c['temporal_run_id']),('Canonical batch SHA-256',c['canonical_batch_sha256'])])+'</div><p>Recorded during the signed LAB run. Complete native Owner and canonical receipts were not exported.</p></section>'
        related = 'Console import status:</strong> not qualified for this native Run; this page is an offline dossier.'
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>GAMMA | E32 archive dossier</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#eef2f6;color:#17283a;font:16px system-ui,sans-serif}}header{{background:#13263c;color:#fff;padding:22px 40px;display:flex;align-items:center;justify-content:space-between}}header b{{font-size:26px}}header span{{color:#c9d8e6;font-size:15px}}main{{max-width:1800px;margin:auto;padding:22px 30px}}.banner{{background:#fff5da;border-left:5px solid #b7791f;padding:12px 18px;font-weight:650}}h1{{font-size:30px;margin:18px 0 4px}}h2{{font-size:17px;margin:0 0 12px;color:#213e56}}p{{margin:5px 0 16px}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}section{{background:#fff;border:1px solid #cedae5;border-radius:8px;padding:17px;min-width:0}}.probes{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.probe{{padding:14px;border:1px solid #d5e0e8;border-radius:8px;display:grid;gap:8px}}.probe b{{font-size:38px;line-height:1}}.probe small{{font-size:20px}}.ok b{{color:#08784b}}.bad b{{color:#bd2939}}meter{{width:100%;height:13px}}.facts{{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px}}.fact span{{display:block;font-size:12px;color:#4b6176;margin-bottom:3px}}.fact strong{{font-size:13px;overflow-wrap:anywhere;display:block;font-family:ui-monospace,monospace}}table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{text-align:left;padding:9px 5px;border-bottom:1px solid #e1e8ef}}.hash{{font:11px ui-monospace,monospace;overflow-wrap:anywhere;word-break:break-all}}.status{{display:flex;gap:12px;flex-wrap:wrap;margin:15px 0}}.status b{{padding:8px 12px;border-radius:4px;background:#dce9f3;color:#193e60}}.status .green{{background:#e0f3e8;color:#086641}}.status .deny{{background:#f9e1e4;color:#9e2030}}footer{{color:#486075;font-size:12px;margin:14px 0}}@media(max-width:1300px){{main{{padding:15px}}.facts{{grid-template-columns:1fr}}}}
</style></head><body><header><b>GAMMA / Archive workspace</b><span>Enterprise E32 • isolated historical LAB</span></header><main><div class="banner">ARCHIVE ONLY — no live runtime, no intervention controls, no production authority</div><h1>{esc(c['incident_type'])} · Cache payment</h1><p>Recorded physical verification · Original receipt references, not a reconstruction of raw logs.</p><div class="status"><b class="green">{esc(c['component_verdict'])}</b><b>Root cause UNKNOWN</b><b>Learn not eligible</b><b class="deny">Operational DENY</b></div><div class="grid"><section><h2>Physical Verify — successful probes per phase</h2><div class="probes">{probes}</div></section><section><h2>Incident identity</h2><div class="facts">{scope}</div></section><section><h2>Original Evidence · 3 canonical references</h2><table><thead><tr><th>Signal</th><th>Evidence ID</th><th>Payload SHA-256</th></tr></thead><tbody>{evidence}</tbody></table><p>Raw payloads and individual timings not exported.</p></section><section><h2>Recorded review, admission, intervention and Verify</h2><div class="facts">{receipts}</div></section><section><h2>Archive provenance</h2><div class="facts">{provenance}</div></section><section><h2>Qualification boundaries</h2><p>Historical receipt only. No causal root cause established; no post-action restart qualified. Model latency and token counts unavailable. No claim of live freshness or same-runtime multiconsole.</p><p><strong>{related}</p></section>{terminal}</div><footer>Read-only HTML dossier • verified original ZIP • no external scripts, resources or writes.</footer></main></body></html>'''


if __name__ == '__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('archive',type=Path);a.add_argument('output',type=Path)
    a.add_argument('--native-signed',action='store_true')
    args=a.parse_args()
    with args.output.open('x',encoding='utf-8') as f:
        f.write(render(args.archive,native_signed=args.native_signed))
