"""Real installed source-kit capacity-check proof; read-only, no activation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from pocctl import Lifecycle, BASE

TABLES=("incidents","runs","run_events","evidence","gates","command_receipts","execution_receipts")

def require(ok,reason):
    if not ok:raise ValueError(reason)

def snapshot(ctl):
    # Explicit project; compare identities and restart counters of every
    # installed service, including any unexpected orchestration containers.
    ids=ctl.compose(["ps","--all","--quiet"],all_profiles=True,capture_output=True,text=True,timeout=20).stdout.split()
    require(len(ids)==len(BASE) and len(set(ids))==len(ids),"unexpected installed services")
    containers={}
    for cid in sorted(ids):
        raw=ctl.command(["docker","inspect","--type","container","--format",
            '{{json .Id}} {{json .RestartCount}} {{json .State.Status}} {{json (index .Config.Labels "com.docker.compose.service")}} {{json (index .Config.Labels "com.docker.compose.project")}}',cid],
            capture_output=True,text=True,timeout=20).stdout
        decoder=json.JSONDecoder();values=[]
        while raw.strip():
            value,n=decoder.raw_decode(raw.lstrip());values.append(value);raw=raw.lstrip()[n:]
        ident,restarts,state,service,project=values
        require(project==ctl.project and state=="running" and service in BASE and service not in containers,"invalid container identity")
        containers[service]={"id":ident,"restarts":restarts}
    require(set(containers)==set(BASE),"missing service")
    # Read-only exact row projections for bounded seeded synthetic tables.
    sql="BEGIN TRANSACTION READ ONLY;\n"+"\n".join(
        "SELECT '"+t+"',count(*),md5(coalesce(string_agg(to_jsonb(t)::text,'|' ORDER BY to_jsonb(t)::text),'')) FROM aiops."+t+" t;" for t in TABLES)+"\nCOMMIT;"
    raw=ctl.compose(["exec","-T","postgres","psql","-X","-q","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-At"],input=sql,capture_output=True,text=True,timeout=30).stdout
    rows={}
    for line in raw.splitlines():
        table,count,signature=line.split("|")
        require(table in TABLES and table not in rows and len(signature)==32,"invalid database projection")
        rows[table]={"count":int(count),"row_digest":signature}
    require(set(rows)==set(TABLES),"incomplete database projection")
    return {"containers":containers,"database":rows,
        "root_entries":sorted(p.name for p in ctl.root.iterdir())}

def main():
    root=Path(os.environ["V3_ROOT"])
    ctl=Lifecycle(root)
    ctl.installed()
    require(not (root/"policy-capacity").exists() and not (root/"policy-capacity").is_symlink(),"capacity already provisioned")
    env_before=ctl.envfile.read_bytes()
    stat_before=ctl.envfile.stat()
    before=snapshot(ctl)
    start=time.monotonic_ns()
    run=subprocess.run([sys.executable,str(Path(__file__).with_name("pocctl.py")),"capacity-check","--root",str(root),"--orchestration"],
        env=ctl.env,capture_output=True,text=True,timeout=60)
    duration=round((time.monotonic_ns()-start)/1e6,3)
    require(run.returncode==0,"capacity-check failed")
    report=json.loads(run.stdout)
    require(report=={"classification":"SOURCE_CAPACITY_PROFILE_CONTRACT","result":"PASS","production_authorized":False,
        "runtime_qualified":False,"project":ctl.project,"scope":"SOURCE_PREFLIGHT_ONLY","credentials_persisted":False,
        "services_started":False,"actions_submitted":0},"unexpected CLI report")
    after=snapshot(ctl)
    stat_after=ctl.envfile.stat()
    require(before==after and env_before==ctl.envfile.read_bytes() and
        (stat_before.st_ino,stat_before.st_mode,stat_before.st_mtime_ns)==(stat_after.st_ino,stat_after.st_mode,stat_after.st_mtime_ns),"installed state changed")
    require(not (root/"policy-capacity").exists() and not (root/"policy-capacity").is_symlink(),"policy store created")
    # Only emit non-secret evidence; do not emit credentials or their digest.
    return {"classification":"SOURCE_INSTALLED_CAPACITY_PREFLIGHT_PROOF","source_sha":os.environ["GITHUB_SHA"],
        "result":"PASS","containers_unchanged":len(before["containers"]),"tables_unchanged":len(before["database"]),
        "table_row_counts":{k:v["count"] for k,v in before["database"].items()},
        "root_entries_unchanged":True,"credential_file_unchanged":True,"policy_store_created":False,
        "runtime_qualified":False,"production_authorized":False,"actions_submitted":0,"duration_ms":duration}

if __name__=="__main__":
    try:print(json.dumps(main(),sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        # Never echo subprocess output or configuration with credentials.
        print("Installed capacity preflight proof failed: "+type(exc).__name__,file=sys.stderr)
        raise SystemExit(2)
