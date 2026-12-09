"""Static technical-console addon for an exact new OCI base, never a runtime grant."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from assemble import SERVICES, NAMED_SQL

KIT=Path(__file__).resolve().parent.parent
SOURCE="5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6"
IMAGES={
 "temporal-ui":"temporalio/ui@sha256:6cd528352cbb5cc298c8f308010f6e34dcd6fe3512c7ccab1d165133c9fc3de9",
 "prometheus":"prom/prometheus@sha256:5ce7540c3c00ef4ab0c9d2c995c6a5b9c421f44b4a115d97a2c7af3b1c21cbb0",
 "grafana":"grafana/grafana@sha256:ac461fb352abc50da10a51c7d02462e9c05488f11f53f14b3ad79a8145f638a0",
 "alertmanager":"prom/alertmanager@sha256:e9733bafb1bdef9b00e25a21f8f99dc26a22224bf16641ad754d1649f4c3357a"}
ASSETS=("multiconsole/alert-prometheus.yml","multiconsole/alert-rules.yml","multiconsole/alertmanager.yml",
 "observability/grafana-datasource.yml","observability/grafana-provider.yml","observability/grafana-dashboard.json")
PROOFS={"shared_source":{"run":47413316731,"artifact":15882702192,"source_sha":SOURCE},
 "temporal-ui":{"run":47393474987,"artifact":15871927040},
 "observability":{"run":47383900067,"artifact":15866536325},
 "alertmanager":{"run":47407830116,"artifact":15880521388}}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def digest(p):
    require(p.is_file() and not p.is_symlink() and p.stat().st_size<=16*1024*1024,"bounded regular file")
    return hashlib.sha256(p.read_bytes()).hexdigest()

def files(root):
    require(root.is_dir() and not root.is_symlink(),"regular directory")
    result={}
    for p in root.rglob("*"):
        require(not p.is_symlink(),"symlink forbidden")
        if p.is_file(): result[p.relative_to(root).as_posix()]=digest(p)
        else: require(p.is_dir(),"special file")
    return result

def validate_base(base,expected_source=SOURCE):
    require(isinstance(expected_source,str) and re.fullmatch(r'[a-f0-9]{40}',expected_source),'exact candidate source required')
    actual=files(base)
    m=json.loads((base/"manifest.json").read_text())
    require(m["classification"]=="V3_DISPOSABLE_LAB_KIT" and m["source_sha"]==expected_source
        and m["production_authorized"] is False,"exact shared-source base required")
    require(m["files"]=={k:v for k,v in actual.items() if k!="manifest.json"},"base manifest closure")
    bom=json.loads((base/"image-bom.json").read_text())
    require(bom["classification"]=="DISPOSABLE_POC_IMAGE_BOM" and bom["source_sha"]==expected_source
        and bom["production_authorized"] is False and set(bom["images"])==set(SERVICES),"base BOM")
    compose=(base/"compose.yml").read_text()
    for service,row in bom["images"].items():
        require(row["os"]=="linux" and row["architecture"]=="amd64"
            and all(re.fullmatch(r"sha256:[a-f0-9]{64}",row[k]) for k in ("manifest_digest","config_digest","engine_image_id"))
            and row["reference"]=="127.0.0.1:15080/aiops-v3/"+service+"@"+row["manifest_digest"]
            and compose.count(row["reference"])==1,"base image binding")
    require("build:" not in compose and "@IMAGE_" not in compose,"not build-free")
    require(not any(k.startswith(("observability/","multiconsole/")) or k in ("compose.consoles.yml","console-addon.json","CONSOLE-ADDON.md") for k in actual),"base collision")
    return actual

def overlay():
    # Project the four already qualified source-console configurations.
    def svc(name,port,networks,**kw):
        return dict(image=IMAGES[name],ports=["127.0.0.1::"+str(port)],networks=networks,
                    cap_drop=["ALL"],security_opt=["no-new-privileges:true"],**kw)
    return {
     "services":{
      "temporal-ui":svc("temporal-ui",8080,["backend","edge"],environment={
        "TEMPORAL_ADDRESS":"temporal:7233","TEMPORAL_UI_PORT":"8080","TEMPORAL_DISABLE_WRITE_ACTIONS":"true"},
        depends_on={"temporal":{"condition":"service_healthy"}}),
      "prometheus":svc("prometheus",9090,["backend","observability","observability_edge"],
        command=["--config.file=/etc/prometheus/prometheus.yml","--storage.tsdb.path=/prometheus","--storage.tsdb.retention.time=1d"],
        volumes=["./multiconsole/alert-prometheus.yml:/etc/prometheus/prometheus.yml:ro","./multiconsole/alert-rules.yml:/etc/prometheus/v3-alert-rules.yml:ro","v3-prometheus-data:/prometheus"]),
      "grafana":svc("grafana",3000,["observability","observability_edge"],environment={
        "GF_SECURITY_ADMIN_USER":"admin","GF_SECURITY_ADMIN_PASSWORD":"${V3_GRAFANA_PASSWORD:?private LAB password required}",
        "GF_AUTH_ANONYMOUS_ENABLED":"false","GF_USERS_ALLOW_SIGN_UP":"false","GF_ANALYTICS_REPORTING_ENABLED":"false",
        "GF_ANALYTICS_CHECK_FOR_UPDATES":"false","GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES":"false"},
        volumes=["./observability/grafana-datasource.yml:/etc/grafana/provisioning/datasources/v3.yml:ro","./observability/grafana-provider.yml:/etc/grafana/provisioning/dashboards/v3.yml:ro","./observability/grafana-dashboard.json:/var/lib/grafana/dashboards/v3.json:ro","v3-grafana-data:/var/lib/grafana"]),
      "alertmanager":svc("alertmanager",9093,["observability","observability_edge"],
        command=["--config.file=/etc/alertmanager/alertmanager.yml","--storage.path=/alertmanager"],
        volumes=["./multiconsole/alertmanager.yml:/etc/alertmanager/alertmanager.yml:ro","v3-alertmanager-data:/alertmanager"])},
     "networks":{"observability":{"internal":True},"observability_edge":{}},
     "volumes":{k:{} for k in ("v3-prometheus-data","v3-grafana-data","v3-alertmanager-data")}}

def assemble(base,out,expected_source=SOURCE,*,named_e17_schema=False):
    base=base.absolute(); out=out.absolute()
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir() and base not in out.parents,"new separate output")
    original=validate_base(base,expected_source)
    require(type(named_e17_schema) is bool,"explicit named E17 schema option")
    named_files={"sql/"+name for name in NAMED_SQL}
    if named_e17_schema:
        require(expected_source!=SOURCE and named_files<=set(original),"named E17 schema missing")
        for name in NAMED_SQL:
            require(original["sql/"+name]==digest(KIT.parents[1]/"db"/"migrations"/name),
                    "named E17 migration differs from exact source")
    else:
        require(not named_files&set(original),"named E17 schema requires explicit opt-in")
    if expected_source!=SOURCE or named_e17_schema:
        from product_topology_compose import validate
        validate((base/'compose.yml').read_text(),json.loads((base/'image-bom.json').read_text())['images'],
                 named_e17_schema=named_e17_schema)
    shutil.copytree(base,out)
    for name in ASSETS:
        p=out/name
        p.parent.mkdir(exist_ok=True)
        digest(KIT/name)
        shutil.copyfile(KIT/name,p)
    (out/"compose.consoles.yml").write_text(json.dumps(overlay(),sort_keys=True,indent=2)+"\n")
    (out/"CONSOLE-ADDON.md").write_text(
        "# Technical console addon — LAB candidate\n\n"
        "Requires a newly signed nine-service OCI base on the exact shared-source SHA and verified OCI transport for four additional references. "
        "This assembler neither downloads images nor validates signatures. Never attach to the historic Enterprise reference. "
        "Render with docker compose -f compose.yml -f compose.consoles.yml config --quiet using fresh private LAB secrets. "
        "No cold installation, runtime qualification, external notification or production authorization is claimed.\n")
    require(files(base)==original,"base modified")
    manifest={"classification":"V3_TECHNICAL_CONSOLE_ADDON_ASSEMBLED_ONLY","source_sha":expected_source,
        "base_manifest_sha256":original["manifest.json"],"images":IMAGES,"provenance":PROOFS if expected_source==SOURCE else {},
        "files":files(out),"runtime_qualified":False,"cold_install_qualified":False,
        "signed_distribution_qualified":False,"production_authorized":False}
    if named_e17_schema:
        manifest["named_e17_schema"]=True
    (out/"console-addon.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    return manifest

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("base",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--source",default=SOURCE)
    parser.add_argument("--named-e17-schema",action="store_true")
    args=parser.parse_args()
    result=assemble(args.base,args.out,args.source,named_e17_schema=args.named_e17_schema)
    print(json.dumps({"result":"ASSEMBLED_ONLY","services":13,"addon_images":4,"files":len(result["files"]),
                      "production_authorized":False,"runtime_qualified":False},sort_keys=True))
