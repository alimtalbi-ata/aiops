"""Real installed source-kit capacity-check proof; read-only, no activation."""
import re
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from pocctl import Lifecycle, BASE

TABLES=("incidents","runs","run_events","evidence","gates","command_receipts","execution_receipts")

class ProofError(ValueError):
    """Only fixed, non-secret diagnostic codes."""

def require(ok,reason):
    if not ok:raise ProofError(reason)

def snapshot(ctl):
    # Explicit project; compare identities and restart counters of every
    # installed service, including any unexpected orchestration containers.
    ids=ctl.compose(["ps","--all","--quiet"],all_profiles=True,capture_output=True,text=True,timeout=20).stdout.split()
    require(len(ids)==len(BASE) and len(set(ids))==len(ids),"unexpected installed services")
    containers={}
    for cid in sorted(ids):
        require(bool(re.fullmatch(r"[a-f0-9]{12,64}",cid)),"CONTAINER_ID_FORMAT")
        raw=ctl.command(["docker","inspect","--type","container","--format",
            '[{{json .Id}},{{json .RestartCount}},{{json .State.Status}},{{json (index .Config.Labels "com.docker.compose.service")}},{{json (index .Config.Labels "com.docker.compose.project")}}]',cid],
            capture_output=True,text=True,timeout=20).stdout
        try:values=json.loads(raw)
        except ValueError:raise ProofError("CONTAINER_INSPECT_JSON") from None
        require(isinstance(values,list) and len(values)==5,"CONTAINER_INSPECT_SHAPE")
        ident,restarts,state,service,project=values
        require(project==ctl.project and state=="running" and service in BASE and service not in containers
            and isinstance(ident,str) and ident.startswith(cid) and type(restarts) is int and restarts>=0,"CONTAINER_IDENTITY")
        containers[service]={"id":ident,"restarts":restarts}
    require(set(containers)==set(BASE),"SERVICE_SET")
    # Use the same one-table psql -Atc query as the qualified source kit
    # backup test, with a read-only transaction enforced by PGOPTIONS.
    rows={}
    for table in TABLES:
        sql="select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops."+table+" t"
        raw=ctl.compose(["exec","-T","-e","PGOPTIONS=-c default_transaction_read_only=on","postgres",
            "psql","-X","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops","-Atc",sql],
            capture_output=True,text=True,timeout=30).stdout.strip()
        require(bool(re.fullmatch(r"[0-9]+\|[a-f0-9]{32}",raw)),"DATABASE_PROJECTION_"+table.upper())
        count,signature=raw.split("|")
        rows[table]={"count":int(count),"row_digest":signature}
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
    if run.returncode!=0:
        # Keep captured CLI output private. Diagnose only the trusted code
        # path, using a fixed allowlist of locally authored messages.
        try:Lifecycle(root,orchestration=True).capacity_check()
        except ValueError as exc:
            allowed={"capacity profile missing","target route mismatch","role credential invalid",
                "readback role mismatch","role credential leakage","role credentials must be distinct",
                "worker port must not be published","worker network mismatch","backend must be internal",
                "policy storage mismatch","container isolation mismatch","foreign role credentials",
                "unexpected service set","canonical root required","oversize normalized graph"}
            reason=str(exc)
            if reason in allowed:raise ProofError("CAPACITY_CONTRACT_"+reason.upper().replace(" ","_")) from None
        except (OSError,KeyError,TypeError,subprocess.SubprocessError):pass
        raise ProofError("CAPACITY_CLI_FAILED")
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
        code=str(exc) if isinstance(exc,ProofError) else type(exc).__name__
        print("Installed capacity preflight proof failed: "+code,file=sys.stderr)
        raise SystemExit(2)
