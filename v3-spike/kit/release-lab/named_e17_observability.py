"""Private observability companion for the existing named E17 runtime.

Render only: no Docker operations, no synthetic metrics and no change to the
qualified nine-image base. Reuse the repository's existing scrape/dashboard
definitions. The caller must admit immutable images and the live network.
"""
import json
from pathlib import Path
import re
import yaml

from named_e17_native_readback import require, digest

KIT=Path(__file__).resolve().parent.parent
JOBS={"v3-core":"core:810","v3-twin":"twin:811","v3-evidence":"evidence:812",
      "v3-policy":"policy:813","v3-worker":"worker:815"}
NETWORK="v3-e17-named-installed-ci_backend"


def render(root, source, images, *, network=NETWORK):
    require(re.fullmatch(r"[a-f0-9]{40}",source) and network==NETWORK,
            "exact named LAB identity required")
    require(root.is_dir() and not root.is_symlink() and not (root/"e17-observability").exists(),
            "fresh companion directory")
    for role,repository in (("prometheus","prom/prometheus"),("grafana","grafana/grafana")):
        row=images[role]
        require(re.fullmatch(r"(?:docker[.]io/)?"+repository+r"@sha256:[a-f0-9]{64}",row["reference"])
                and re.fullmatch(r"sha256:[a-f0-9]{64}",row["engine_image_id"]),
                "immutable companion image required")
    src=KIT/"multiconsole/alert-prometheus.yml"
    original=yaml.safe_load(src.read_text())
    # Reuse the same native five-scrape configuration; alerting is outside
    # this two-service companion and must not reference an absent service.
    config={k:original[k] for k in ("global","scrape_configs")}
    actual={}
    for job in config["scrape_configs"]:
        name=job["job_name"]
        require(name not in actual and job["metrics_path"]=="/metrics"
                and set(job)=={"job_name","metrics_path","scrape_timeout","static_configs"}
                and len(job["static_configs"])==1
                and set(job["static_configs"][0])=={"targets"}
                and len(job["static_configs"][0]["targets"])==1,"scrape contract")
        actual[name]=job["static_configs"][0]["targets"][0]
    require(actual==JOBS,"unexpected scrape target")
    dest=root/"e17-observability"
    assets={"prometheus.yml":yaml.safe_dump(config,sort_keys=False),
            **{name:(KIT/"observability"/name).read_text() for name in
               ("grafana-datasource.yml","grafana-provider.yml","grafana-dashboard.json")}}
    ds=yaml.safe_load(assets["grafana-datasource.yml"])["datasources"]
    require(len(ds)==1 and ds[0]["uid"]=="v3-lab-prometheus"
            and ds[0]["url"]=="http://prometheus:9090" and ds[0]["editable"] is False,
            "unexpected Grafana datasource")
    require(json.loads(assets["grafana-dashboard.json"])["uid"]=="aiops-v3-lab","dashboard UID")
    dest.mkdir(mode=0o755)
    for name,value in assets.items():
        path=dest/name
        with path.open("x") as f: f.write(value)
        path.chmod(0o644)
    def mount(name,target):
        return {"type":"bind","source":str(dest.resolve()/name),"target":target,
                "read_only":True,"bind":{"create_host_path":False}}
    common={"pull_policy":"never","platform":"linux/amd64","cap_drop":["ALL"],
            "security_opt":["no-new-privileges:true"]}
    compose={"services":{
        "prometheus":{**common,"image":images["prometheus"]["reference"],
            "command":["--config.file=/etc/prometheus/prometheus.yml","--storage.tsdb.path=/prometheus",
                       "--storage.tsdb.retention.time=1d"],
            "networks":["backend","observability"],
            "volumes":[mount("prometheus.yml","/etc/prometheus/prometheus.yml"),
                       {"type":"volume","source":"prometheus-data","target":"/prometheus"}]},
        "grafana":{**common,"image":images["grafana"]["reference"],
            "environment":{"GF_SECURITY_ADMIN_USER":"admin",
                "GF_SECURITY_ADMIN_PASSWORD":"${V3_GRAFANA_PASSWORD:?private LAB password required}",
                "GF_AUTH_ANONYMOUS_ENABLED":"false","GF_USERS_ALLOW_SIGN_UP":"false",
                "GF_ANALYTICS_REPORTING_ENABLED":"false","GF_ANALYTICS_CHECK_FOR_UPDATES":"false",
                "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES":"false"},
            "networks":["observability"],
            "volumes":[mount("grafana-datasource.yml","/etc/grafana/provisioning/datasources/v3.yml"),
                       mount("grafana-provider.yml","/etc/grafana/provisioning/dashboards/v3.yml"),
                       mount("grafana-dashboard.json","/var/lib/grafana/dashboards/v3.json"),
                       {"type":"volume","source":"grafana-data","target":"/var/lib/grafana"}]}},
        "networks":{"backend":{"external":True,"name":network},"observability":{"internal":True}},
        "volumes":{"prometheus-data":{},"grafana-data":{}}}
    path=dest/"compose.json"
    with path.open("x") as f: json.dump(compose,f,sort_keys=True,indent=2)
    receipt={"classification":"V3_E17_OBSERVABILITY_COMPANION_RENDERED","source_sha":source,
             "network":network,"scrape_targets":actual,"published_host_ports":0,
             "compose_sha256":digest(compose),"runtime_qualified":False,"production_authorized":False}
    return path,receipt
