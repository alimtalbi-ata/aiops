"""Cross-audit the exact source campaign and native historical metrics artifacts."""
import hashlib,io,json,re,zipfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from PIL import Image

def require(ok,message):
    if not ok: raise ValueError(message)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def canonical(obj): return sha(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
def at_ms(t):
    x=datetime.fromisoformat(t.replace("Z","+00:00"))
    return int(x.timestamp())*1000+x.microsecond//1000
def packet(path,digest):
    require(sha(Path(path).read_bytes())==digest,"foreign ZIP")
    z=zipfile.ZipFile(path)
    require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"bad CRC or duplicate members")
    return z
def samples(raw):
    out={}
    for line in raw.decode().splitlines():
        if line.startswith("#") or not line: continue
        name,labels,val,stamp=re.fullmatch(r'([a-z_]+)\{([^}]+)} ([^ ]+) ([^ ]+)',line).groups()
        tags=tuple(sorted(re.findall(r'(\w+)="([^"]*)"',labels)))
        key=name,tags,Decimal(stamp)
        require(key not in out,"duplicate native sample")
        out[key]=Decimal(val)
    return out
def png(z,n,sha256):
    raw=z.read(n)
    ensure=sha(raw)==sha256 and Image.open(io.BytesIO(raw)).size==(1920,1080)
    require(ensure,"PNG identity or size mismatch: "+n)
    return raw
P="d29de7dcd026e559444d59dd5388a5fcfbf91d1c7af3addf22701ad94f687aad"
M="48bcb95583d5b3045228c6475b91b0bd31d870be8517d66c580bc795667c59c7"
S="cd6e3dba6dd20b5295c1d80f69829d1dd7cad337"
R="369038f68563affed7c89edfa567c35939b8bef2"
with packet("original.zip",P) as p,packet("monitoring.zip",M) as m:
    binding=json.loads(p.read("enterprise-measured-binding.json")); bsha=canonical(binding)
    report=p.read("enterprise-worker-report.json"); rsha=canonical(json.loads(report))
    exp=json.loads(m.read("receipt.json")); native=json.loads(m.read("native-receipt.json"))
    graf=json.loads(m.read("grafana-history-receipt.json")); prom=json.loads(m.read("prometheus-console/receipt.json"))
    require(binding["source_sha"]==S==exp["source_sha"]==native["historical_source_sha"],"wrong source")
    for x in (exp,graf,prom):
        require(x["archive_sha256"]==P and x["campaign_binding_sha256"]==bsha
                and x["campaign_report_sha256"]==rsha,"archive/report digest changed")
    for x in (native,graf,prom):
        require(x["source_sha"]==R and x["result"]=="PASS" and x["historical_only"] is True
                and x["live_runtime_bound"] is False and x["production_authorized"] is False,"wrong relecture scope")
    bound={c["run_id"]:c for c in binding["cases"]}; require(len(bound)==6,"wrong Run roster")
    expected={}; results=[]
    for run,c in bound.items():
        phases=[]
        for phase in ("baseline","incident","after"):
            obs=c["measurements"][phase]
            require(len(obs["samples"])==5,"wrong sample count")
            stamp=at_ms(obs["observed_at"])
            phases.append(sum(v["status"]=="SUCCESS" for v in obs["samples"]))
            for index,v in enumerate(obs["samples"],1):
                row=(run,c["incident_type"],c["incident_id"],c["verdict"],phase,index,stamp,
                     v["elapsed_ns"],int(v["status"]=="SUCCESS"))
                expected[(run,phase,index)]=row
        receipt=json.loads(p.read("enterprise-temporal-captures/"+run+"/receipt.json"))
        require(receipt["workflow_id"]==run and receipt["history_sha256"]==c["history_sha256"]
                and receipt["component_verdict"]==c["verdict"],"Temporal identity mismatch")
        png(p,"enterprise-temporal-captures/"+run+"/temporal-history.png",receipt["capture_sha256"])
        results.append((c["incident_type"],c["verdict"],run,*phases))
    rows=exp["rows"]
    keys=("run_id","incident_type","incident_id","verdict","phase","sample","observed_at_ms","elapsed_ns","success")
    require(len(rows)==90 and {(v["run_id"],v["phase"],v["sample"]):tuple(v[k] for k in keys) for v in rows}==expected,"lossy export")
    before=m.read("historical-probes.om"); after=m.read("native-readback.om")
    require(sha(before)==native["openmetrics_sha256"] and sha(after)==native["readback_sha256"],"wrong native files")
    before_s,after_s=samples(before),samples(after)
    expected_open={}
    for run,kind,incident,verdict,phase,seq,stamp,elapsed,success in expected.values():
        tags=tuple(sorted(dict(run_id=run,incident_type=kind,verdict=verdict,phase=phase,
                sample=str(seq),scope="historical_lab",source_sha=S).items()))
        key=(tags,Decimal(stamp)/1000)
        expected_open[("aiops_history_probe_success",*key)]=Decimal(success)
        expected_open[("aiops_history_probe_duration_seconds",*key)]=Decimal(elapsed)/10**9
    require(before_s==expected_open,"OpenMetrics differs from original Verify samples")
    require(len(before_s)==len(after_s)==180 and before_s.keys()==after_s.keys()
            and all(abs(v-after_s[k])<=Decimal("0.000000000000001") for k,v in before_s.items()),"native values differ")
    require(set(graf["run_ids"])==set(bound) and prom["native_phase_rows"]==18,"foreign dashboard roster")
    runs={r for x in prom["queries"] for r in x["run_ids"]};require(runs==set(bound),"foreign Prometheus Run")
    for n,h in graf["captures"].items(): (Path(n)).write_bytes(png(m,n,h))
    for n,h in prom["captures"].items(): (Path("prom-"+n)).write_bytes(png(m,"prometheus-console/"+n,h))
    g=json.loads(p.read("glpi-proof/historical-capture/receipt.json"))
    for run in bound:
        name="glpi-history-"+run+".png"
        png(p,"glpi-proof/historical-capture/"+name,g["captures"][name])
    mm=json.loads(p.read("mm-proof/historical-receipt.json"))
    require(mm["browser_qualified"] is False,"Mattermost native browser attribution changed")
print(json.dumps({"six_runs":results,"native_points_verified":180,"phase_rows":18,"native_temporal_and_glpi":6,
                  "mattermost_browser_qualified":False,"historical_only":True},sort_keys=True))
