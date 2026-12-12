"""Read-only GAMMA Storage dossier from an explicit private historical clock."""
from html import escape
import re
from ai_invocation_ledger import InvocationLedger

ROUTE="/storage/history"
LINK=b'<nav aria-label="Storage diagnostics"><a href="/storage/history">Storage / AI history</a></nav>'
HTML="text/html; charset=utf-8"
RUN=r"RUN-[A-F0-9]{16}"

def with_link(operator):
    if operator.count(b"</header>")!=1:
        raise ValueError("operator header mismatch")
    return operator.replace(b"</header>",LINK+b"</header>",1)

def e(value):
    return escape(str(value),quote=True)

def page(body):
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>GAMMA | Storage history</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;background:#f1f5f9;color:#14243b;margin:0}
header{background:#14243b;color:white;padding:22px 4vw}header a{color:#dbeafe}main{max-width:1320px;margin:auto;padding:24px}
h1,h2,h3,p{margin:0 0 12px}h1{font-size:28px}h2{font-size:20px}h3{font-size:16px}
section,form{background:white;border:1px solid #d5dee9;border-radius:12px;padding:20px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}
.kpi{font-size:30px;font-weight:700;color:#173b69}.deny{color:#92400e;font-weight:700}
label{display:block;font-weight:600}input,button{font:inherit;padding:9px 12px;border:1px solid #64748b;border-radius:6px}
button{background:#173b69;color:white;cursor:pointer}input{width:min(100%,360px)}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:9px;border-bottom:1px solid #d5dee9}
.scroll{overflow-x:auto}code{overflow-wrap:anywhere}small{color:#475569}header small{color:#dbeafe}
</style></head><body><header><a href="/">Operations Studio</a><h1>Storage / AI history</h1>
<small>Isolated LAB · Historical receipts · No new inference</small></header><main>
<form method="get" action="/storage/history"><label for="rid">Recorded Run ID</label>
<input id="rid" name="run_id" pattern="RUN-[A-F0-9]{16}" required maxlength="20" placeholder="RUN-…">
<button type="submit">Read historical dossier</button></form>
<p class="deny">Operational DENY · Root cause UNKNOWN · No production authorization</p>"""
+body+"</main></body></html>").encode("utf-8")

def render(snapshot):
    record=snapshot["record"]
    p,r=record["context"],record["review"]
    if (snapshot["classification"]!="V3_STORAGE_HISTORICAL_REVIEW_LEDGER_ONLY"
            or snapshot["durable_review_persisted"] is not True
            or any(snapshot[k] is not False for k in ("live_freshness_attested","action_authorized","production_authorized"))):
        raise ValueError("unverified historical receipt")
    candidates=p["wire"]["candidates"]
    if candidates:
        c=candidates[0]
        lag,rpo=c["sample_values"][0],c["threshold"]-1
        metric=f"<div class='kpi'>{e(lag)} s</div><p>Recorded replication lag · RPO {e(rpo)} s</p>"
    else:
        metric="<p>No numeric RPO crossing candidate in the recorded review.</p>"
    calls="".join("<tr><td>"+e(x["role"])+"</td><td>"+e(x["model"])+"</td><td>"+e(x["status"])
        +"</td><td>"+e(x["latency_ms"])+" ms</td><td>"+e(x["total_tokens"] if x["total_tokens"] is not None else "Unavailable")
        +"</td><td>"+e((r.get(x["role"].lower()) or {}).get("verdict","No accepted selection"))+"</td></tr>" for x in r["invocations"])
    exposure=p["exposure"]["potential_exposure"]["applications"]
    apps="".join("<li>"+e(a)+"</li>" for a in exposure) or "<li>No referenced application</li>"
    return page("<section><h2>Recorded incident dossier</h2><p><strong>"+e(record["run_id"])+"</strong> · "
        +e(r["incident_id"])+"</p><p>Recorded "+e(record["recorded_at"])+" · Synthetic observation</p></section>"
        +"<div class='grid'><section><h3>Replication</h3>"+metric
        +"<p>Link up: "+e(p["replication_link_up"])+" · Within RPO: "+e(p["target_within_rpo"])+"</p></section>"
        +"<section><h3>Advisory verdict</h3><div class='kpi'>"+e(r["state"])+"</div><p>"+e(r["reason"])
        +"</p><p>Historical only · No recovery claim</p></section>"
        +"<section><h3>Potential Twin exposure</h3><p>"+e(p["reference_root"])+"</p><ul>"+apps
        +"</ul><small>Related reference, not asset equivalence or observed outage.</small></section></div>"
        +"<section><h2>Analyst / Critic — recorded invocations</h2><div class='scroll'><table><thead><tr>"
        +"<th>Role</th><th>Model</th><th>Validation</th><th>Latency</th><th>Tokens</th><th>Verdict</th>"
        +"</tr></thead><tbody>"+calls+"</tbody></table></div><p>Recorded provider receipts; model independence not attested.</p></section>"
        +"<section><h2>Evidence and provenance</h2><p>Evidence <code>"+e(r["evidence_ref"]["evidence_id"])
        +"</code></p><p>Evidence SHA-256 <code>"+e(r["evidence_ref"]["payload_hash"])
        +"</code></p><p>Context SHA-256 <code>"+e(record["context_sha256"])
        +"</code></p><p>Journal SHA-256 <code>"+e(snapshot["record_sha256"])
        +"</code></p><p>Topology SHA-256 <code>"+e(p["topology_sha256"])
        +"</code></p><p>No live freshness attestation, physical I/O verification, action or Learn promotion.</p></section>")

def dispatch(handler):
    if handler.path.split("?",1)[0]!=ROUTE:
        return False
    clock=getattr(handler.server,"storage_history_clock",None)
    if clock is None:
        handler.reply(404,b'{"error":"NOT_FOUND"}')
        return True
    host="127.0.0.1:%d"%handler.server.server_port
    if (handler.headers.get("Host")!=host or handler.headers.get("Origin","http://"+host)!="http://"+host
            or handler.headers.get("Content-Length","0")!="0" or handler.headers.get("Transfer-Encoding") is not None):
        handler.reply(403,b'{"policy":"DENY"}')
        return True
    if handler.path==ROUTE:
        handler.reply(200,page("<section><h2>Choose a recorded Storage Run</h2><p>Read-only historical view.</p></section>"),HTML)
        return True
    match=re.fullmatch(ROUTE+r"\?run_id=("+RUN+r")",handler.path)
    if not match:
        handler.reply(400,page("<section>Invalid Run selection.</section>"),HTML)
        return True
    try:
        snapshot=InvocationLedger.storage_review_snapshot(clock,match.group(1))
        if snapshot["run_id"]!=match.group(1):
            raise ValueError("foreign receipt")
        handler.reply(200,render(snapshot),HTML)
    except Exception:
        handler.reply(503,page("<section>Historical receipt unavailable or unverified. No new inference performed.</section>"),HTML)
    return True
