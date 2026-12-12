"""Execute the existing n8n CLI pattern against an immutable verified LAB handoff."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from novashop_n8n_gateway import load, PREFIX

def failure_category(raw):
    raw=(raw or b"").lower()
    for markers,label in (
        ((b"workflow not found",b"could not find workflow",b"workflow with id"),"WORKFLOW_LOOKUP"),
        ((b"credentials could not be decrypted",b"could not decrypt",b"encryption key"),"CREDENTIAL_DECRYPTION"),
        ((b"credential",b"credentials"),"CREDENTIAL_HINT"),
        ((b"sqlite_busy",b"database is locked"),"SQLITE_LOCK"),
        ((b"econnrefused",b"enotfound",b"eai_again"),"NETWORK_OR_DNS"),
        ((b"403",b"forbidden"),"HTTP_403_HINT"),
        ((b"400",b"bad request"),"HTTP_400_HINT"),
        ((b"invalid json",b"json parameter",b"expression"),"EXPRESSION_HINT")):
        if any(m in raw for m in markers):return label
    return "UNKNOWN"

def run(out,*,retained=False,diagnostic=None):
    if os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":
        raise ValueError("disposable CI only")
    raw=(out/"glpi-readback.json").read_bytes()
    if raw!=(out/"glpi-publish.json").read_bytes(): raise ValueError("GLPI restart readback mismatch")
    if retained:
        pins={"glpi-readback.json":"eb9e07dc6b39a4c5e24fac34ca12c02438b9212f80ed8527f135af2b743d3741",
              "glpi-publish.json":"eb9e07dc6b39a4c5e24fac34ca12c02438b9212f80ed8527f135af2b743d3741",
              "twin-readback.json":"5c53f6ed1d9d94fea4a86da8683e22c16cd2388ea9707dc85a1bd37d8e0e0082"}
        for n,sha in pins.items():
            data=(out/n).read_bytes()
            if len(data)>1048576 or hashlib.sha256(data).hexdigest()!=sha: raise ValueError("foreign retained archive")
        if json.loads(raw)["source_sha"]!="f066965b930665e7564260e21e09f07c4c247121":raise ValueError("foreign retained source")
        canonical=json.loads((out/"twin-readback.json").read_bytes())
        def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        handoff=json.loads(raw)
        if handoff["readback_sha256"]!=digest(canonical) or canonical["source_sha"]!=handoff["source_sha"]:raise ValueError("foreign canonical readback")
        for t in handoff["tickets"]:
            b=t["binding"]; matches=[c for c in canonical["cases"] if c["run"]["run_id"]==b["run"]]
            if len(matches)!=1 or digest(matches[0])!=b["case_sha256"] or matches[0]["run"]["incident_id"]!=b["incident"] or matches[0]["evidence"]!=[{"evidence_id":b["evidence"],"payload_hash":b["evidence_sha256"]}]:raise ValueError("foreign ticket evidence")
    elif json.loads(raw)["source_sha"]!=os.environ["GITHUB_SHA"]: raise ValueError("foreign source")
    by=load(raw,retained=retained)
    token=secrets.token_hex(32); encryption=secrets.token_hex(32)
    print("::add-mask::"+token,file=sys.stderr,flush=True);print("::add-mask::"+encryption,file=sys.stderr,flush=True)
    name="novashop-n8n-"+secrets.token_hex(6)
    network=name+"-internal";volume=name+"-data";container=name+"-gateway"
    created=[]
    phase="PREPARE"
    expected=[]
    failure={}
    def docker(*args,body=None,timeout=300):
        try:return subprocess.check_output(["docker",*args],input=body,stderr=subprocess.PIPE,timeout=timeout)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            failure.update(category=failure_category((exc.stderr or b"")+(exc.output or b"")),
                           exit_code=exc.returncode if isinstance(exc,subprocess.CalledProcessError) else None,
                           timed_out=isinstance(exc,subprocess.TimeoutExpired))
            raise RuntimeError("n8n disposable operation failed: "+args[0]) from None
    def image(tag):
        docker("pull","--platform","linux/amd64",tag)
        ref=docker("image","inspect","--format","{{index .RepoDigests 0}}",tag).decode().strip()
        if not re.fullmatch(r"[a-z0-9./_-]+@sha256:[a-f0-9]{64}",ref):raise ValueError("unverified image digest")
        return ref
    def core_counts():
        env=dict(os.environ);env.pop("COMPOSE_PROJECT_NAME",None)
        sql="BEGIN TRANSACTION READ ONLY; SELECT json_build_object('runs',(SELECT count(*) FROM aiops.runs),'incidents',(SELECT count(*) FROM aiops.incidents),'execution_receipts',(SELECT count(*) FROM aiops.execution_receipts)); COMMIT;"
        raw=subprocess.check_output(["docker","compose","-f","v3-spike/kit/compose.poc-source.yml","exec","-T","postgres","psql","-qAt","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops"],input=sql.encode(),env=env,stderr=subprocess.PIPE,timeout=15)
        result=json.loads(raw)
        if set(result)!={"runs","incidents","execution_receipts"} or any(type(v) is not int or v<0 for v in result.values()):
            raise ValueError("invalid Core counts")
        return result
    before=None if retained else core_counts()
    n8n=image("n8nio/n8n:2.40.6");py=image("python:3.13-slim")
    with tempfile.TemporaryDirectory() as private:
        # Files contain synthetic IDs only, no credentials. Container UID 1000 can read.
        root=Path(private);root.chmod(0o755)
        (root/"handoff.json").write_bytes(raw)
        (root/"gateway.py").write_bytes(Path(__file__).with_name("novashop_n8n_gateway.py").read_bytes())
        try:
            phase="CREATE_ISOLATION"
            docker("network","create","--internal",network);created.append(("network","rm",network))
            docker("volume","create",volume);created.append(("volume","rm",volume))
            docker("run","-d","--name",container,"--network",network,"--network-alias","n8n-reference",
                   "--user","1000:1000","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                   "-e","NOVASHOP_REFERENCE_LAB=1","-e","NOVASHOP_RETAINED_ARCHIVE="+("1" if retained else "0"),"-e","N8N_REFERENCE_TOKEN="+token,
                   "--mount",f"type=bind,src={root},dst=/lab,readonly",py,"python","-B","/lab/gateway.py")
            created.append(("rm","-f",container))
            common=["run","--rm","-i","--network",network,"--user","1000:1000","--cap-drop","ALL","--security-opt","no-new-privileges",
                    "-e","N8N_ENCRYPTION_KEY="+encryption,"-e","N8N_DIAGNOSTICS_ENABLED=false","-e","N8N_VERSION_NOTIFICATIONS_ENABLED=false",
                    "-e","N8N_BLOCK_ENV_ACCESS_IN_NODE=true","-e","N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true",
                    "-e","EXECUTIONS_DATA_SAVE_ON_SUCCESS=none","-e","EXECUTIONS_DATA_SAVE_ON_ERROR=none",
                    "-e","EXECUTIONS_DATA_SAVE_MANUAL_EXECUTIONS=false","-v",volume+":/home/node/.n8n"]
            # The n8n container cannot resolve the technical backend or GLPI.
            probe="""const dns=require('node:dns').promises;(async()=>{for(const host of ['core','glpi']){try{await dns.lookup(host);throw Error('foreign backend reachable')}catch(e){if(!['ENOTFOUND','EAI_AGAIN'].includes(e.code))throw e}}const r=await fetch('http://n8n-reference:8188/health');if(!r.ok)throw Error('gateway');})().catch(()=>process.exit(1))"""
            # Bounded readiness check, no workflow or mutation retry.
            phase="NETWORK_PROBE"
            docker(*common,"--entrypoint","node",n8n,"-e",probe)
            template=json.loads((Path(__file__).parents[2]/"integration/n8n/v3/novashop-reference.json").read_text())
            ids=list(sorted(by));workflows=[]
            for i,rid in enumerate(ids,1):
                w=json.loads(json.dumps(template));w["id"]="NOVAN8NWORKFLOW"+str(i);w["name"]=template["name"]+" "+str(i)
                node=w["nodes"][1];node["credentials"]={"httpHeaderAuth":{"id":"NOVAN8NCRED00001","name":"NovaShop reference"}}
                node["parameters"]["jsonBody"]="={{ "+json.dumps({"run_id":rid,"synthetic":True,"tenant":"synthetic-demo"})+" }}"
                workflows.append(w)
            cred=[{"id":"NOVAN8NCRED00001","name":"NovaShop reference","type":"httpHeaderAuth","data":{"name":"Authorization","value":"Bearer "+token}}]
            for kind,data in (("credentials",cred),("workflow",workflows)):
                phase="IMPORT_"+kind.upper()
                docker(*common,"--entrypoint","sh",n8n,"-c",'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:'+kind+' --input="$f"',body=json.dumps(data).encode())
            del cred
            for i in (0,1,2,0):
                phase="EXECUTE_"+str(len(expected)+1)
                # The official image entrypoint already invokes n8n. Use the binary explicitly once.
                docker(*common,"--entrypoint","n8n",n8n,"execute","--id="+workflows[i]["id"],"--rawOutput",timeout=120)
                expected.append(by[ids[i]])
                for _ in range(10):
                    log=docker("logs",container,timeout=15).decode().splitlines()
                    if any(not x.startswith(PREFIX) for x in log):raise ValueError("unexpected gateway logs")
                    observed=[json.loads(x[len(PREFIX):]) for x in log]
                    if observed==expected:break
                    if observed!=expected[:len(observed)]:raise ValueError("foreign or duplicate gateway receipt")
                    time.sleep(1)
                else:raise ValueError("gateway receipt not observed")
            after=None if retained else core_counts()
            if before!=after:raise ValueError("Core inventory changed during reference-only workflow")
            return {"classification":"NOVASHOP_N8N_RETAINED_ARCHIVE_REAL_CLI" if retained else "NOVASHOP_N8N_REAL_CLI_REFERENCE_LAB","source_sha":os.environ["GITHUB_SHA"],"archive_source_sha":json.loads(raw)["source_sha"],
                    "result":"PASS","images":{"n8n":n8n,"gateway":py},"executions":4,"distinct_runs":3,
                    "distinct_tickets":3,"receipts":expected,"new_core_runs":None if retained else 0,"live_inventory_checked":not retained,"core_inventory_before":before,"core_inventory_after":after,
                    "historical_reference_only":True,"action_authorized":False,"production_authorized":False}
        except Exception:
            if diagnostic is not None:
                # Only allowlisted labels and counts; raw CLI output stays private.
                state={"classification":"NOVASHOP_N8N_FAILURE_ONLY","result":"FAIL","source_sha":os.environ["GITHUB_SHA"],
                       "phase":phase,"cli":failure,"completed_calls":len(expected),"automatic_retry":False,
                       "production_authorized":False}
                try:
                    log=docker("logs",container,timeout=15).decode().splitlines()
                    state["gateway_receipt_count"]=sum(x.startswith(PREFIX) for x in log)
                    state["gateway_rejections"]=[x.split(" ",1)[1] for x in log
                        if x in ("NOVASHOP_N8N_REJECT AUTH","NOVASHOP_N8N_REJECT CONTENT_TYPE","NOVASHOP_N8N_REJECT LENGTH","NOVASHOP_N8N_REJECT BODY")]
                except Exception:state["gateway_receipt_count"]=None
                diagnostic.write_text(json.dumps(state,indent=2,sort_keys=True)+"\n")
            raise
        finally:
            for args in reversed(created):
                subprocess.run(["docker",*args],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("--retained",action="store_true");p.add_argument("--diagnostic",type=Path);args=p.parse_args()
    print(json.dumps(run(args.out,retained=args.retained,diagnostic=args.diagnostic),indent=2,sort_keys=True))
