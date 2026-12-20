"""Private, terminal-only observability assets for the existing E17 companion.

Keep the five live scrape jobs and the historical dashboard unchanged.
An empty file-discovery inventory becomes populated only after validated
Core/Verify reconciliation. No historical timestamps or replay samples.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
from named_e17_glpi_projection import require, digest
from named_e17_measured_dashboard import prepare

JOB="v3-e17-verified-snapshot"
TARGET="e17-verified-snapshot:8189"
UID="aiops-e17-measured"
SD_PATH="/etc/prometheus/e17-measured/targets.json"
DASH_PATH="/var/lib/grafana/e17-measured"
PROVIDER="E17 verified terminal measurements"


def configure(config, provider):
    """Return additional config, not replacements of the five native jobs."""
    config,provider=copy.deepcopy(config),copy.deepcopy(provider)
    jobs=config["scrape_configs"]
    require({j["job_name"] for j in jobs}=={
        "v3-core","v3-twin","v3-evidence","v3-policy","v3-worker"}
        and len(jobs)==5,"exact original scrape inventory")
    require(not any(p["name"]==PROVIDER or p["options"]["path"]==DASH_PATH
                    for p in provider["providers"]),"fresh measured provider")
    jobs.append({"job_name":JOB,"metrics_path":"/metrics","scrape_interval":"5s",
                 "scrape_timeout":"3s","file_sd_configs":[{"files":[SD_PATH],"refresh_interval":"5s"}]})
    provider["providers"].append({"name":PROVIDER,"folder":"AIOPS V3 LAB","type":"file",
        "disableDeletion":True,"allowUiUpdates":False,
        "updateIntervalSeconds":15,"options":{"path":DASH_PATH}})
    return config,provider


def atomic_new(path, raw):
    require(not path.exists() and not path.is_symlink(),"fresh asset")
    temp=path.with_name(path.name+".tmp")
    fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw)
            # Public synthetic metrics/dashboard only; reproducible despite runner umask.
            os.fchmod(f.fileno(),0o644)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def initialize(root):
    """Called before Prometheus/Grafana start; bind the two directories read-only."""
    require(isinstance(root,Path) and root.is_dir() and not root.is_symlink(),"companion directory")
    dirs={role:root/name for role,name in (("discovery","measured-discovery"),
                                          ("dashboards","measured-dashboards"),
                                          ("exporter","measured-exporter"))}
    for path in dirs.values():
        path.mkdir(mode=0o755)
        # The receiver intentionally runs with umask 077. These three bind
        # roots contain only synthetic public scrape/dashboard assets, read by
        # non-root service users. Keep the parent receiver directory private.
        path.chmod(0o755)
    atomic_new(dirs["discovery"]/"targets.json",b"[]\n")
    return dirs


def stage(dirs, core, report, source):
    """Generate the verified payload and standalone Grafana panel."""
    receipt,metrics,panel=prepare(core,report,source)
    rid=receipt["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and receipt["snapshot_only"] is True and receipt["historical_samples"] is False,
            "exact terminal snapshot")
    require(set(dirs)=={"discovery","dashboards","exporter"}
            and all(p.is_dir() and not p.is_symlink() for p in dirs.values()),"asset scope")
    require((dirs["discovery"]/"targets.json").read_bytes()==b"[]\n","unactivated collector")
    raw=metrics.encode("ascii")
    require(len(raw)<=4096 and len(raw.splitlines())==5,"bounded metric payload")
    dashboard={"uid":UID,"title":"E17 measured HTTP latency - "+rid,"schemaVersion":39,
               "version":1,"editable":False,"tags":["AIOPS V3 LAB","verified snapshot"],
               "time":{"from":"now-5m","to":"now"},"refresh":"","timezone":"utc",
               "panels":[panel]}
    panel["gridPos"]={"x":0,"y":0,"w":24,"h":12}
    atomic_new(dirs["exporter"]/"metrics.txt",raw)
    atomic_new(dirs["dashboards"]/"e17-measured.json",
               (json.dumps(dashboard,sort_keys=True,allow_nan=False)+"\n").encode())
    return {"classification":"V3_E17_MEASURED_ASSETS_STAGED",
            "source_sha":source,"run_id":rid,"measurement":receipt,
            "metrics_sha256":hashlib.sha256(raw).hexdigest(),
            "dashboard_sha256":digest(dashboard),"dashboard_uid":UID,
            "collector_activated":False,"production_authorized":False}


def activate(dirs, staged):
    """Caller must first start the isolated exporter and confirm its identity."""
    require(staged["classification"]=="V3_E17_MEASURED_ASSETS_STAGED"
            and staged["production_authorized"] is False
            and staged["collector_activated"] is False,"unverified activation")
    rid=staged["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"exact run")
    payload=(dirs["exporter"]/"metrics.txt").read_bytes()
    dashboard=json.loads((dirs["dashboards"]/"e17-measured.json").read_text())
    require(hashlib.sha256(payload).hexdigest()==staged["metrics_sha256"]
            and digest(dashboard)==staged["dashboard_sha256"],"staged asset changed")
    path=dirs["discovery"]/"targets.json"
    require(path.read_bytes()==b"[]\n","discovery already activated")
    target=[{"targets":[TARGET],"labels":{"snapshot_scope":"terminal_lab"}}]
    temp=path.with_name("targets.next")
    atomic_new(temp,(json.dumps(target,sort_keys=True)+"\n").encode())
    os.replace(temp,path)
    return {**staged,"collector_activated":True,"discovery_sha256":digest(target)}


# Run in the already reviewed, immutable Python browser appliance on the
# private observability network. Only a fixed read-only file and exact route.
EXPORTER=r"""from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
raw=Path('/snapshot/metrics.txt').read_bytes()
assert 0<len(raw)<=4096 and len(raw.splitlines())==5
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path!='/metrics':
            self.send_error(404);return
        self.send_response(200)
        self.send_header('Content-Type','text/plain; version=0.0.4; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def deny(self):self.send_error(403)
    do_POST=do_PUT=do_PATCH=do_DELETE=do_HEAD=do_OPTIONS=deny
ThreadingHTTPServer(('0.0.0.0',8189),Handler).serve_forever()
"""
