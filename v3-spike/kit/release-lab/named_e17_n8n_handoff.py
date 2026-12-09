"""Read-only E17 handoff for a disposable native n8n workflow.

This is NOT the existing n8n incident intake. It projects the already
reconciled E17 Run without issuing another Core command, creating a Run,
or submitting a Worker execution. No backend credentials in n8n.
"""
import hmac
import json
import re
from http.server import BaseHTTPRequestHandler
from named_e17_glpi_projection import project, digest, require

WORKFLOW="V3E17HANDOFF0001"
CREDENTIAL="V3E17READONLY001"
NAME="E17 LAB read-only handoff"
TRIGGER="Manual LAB trigger"
READER="Read verified E17 dossier"


def prepare(core,report,source,token):
    require(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token),"isolated read token")
    # Reuse the canonical validation of terminal identity, receipt digests,
    # Evidence, measured recovery and the DENY / no-Learn boundary.
    validated=project(core,report,source)
    q=core["receipt"]
    v=report["verification"]["verification"]
    rid=validated["run_id"]
    receipt={"classification":"V3_E17_N8N_TERMINAL_HANDOFF",
             "source_sha":source,"run_id":rid,"incident_id":validated["incident_id"],
             "comparison_run_id":q["comparison_run_id"],"core_status":"RESOLVED",
             "core_version":4,"verify_status":"RECOVERED",
             "median_ms":{k:v["measurements"][k+"_ms"] for k in ("baseline","incident","recovery")},
             "evidence_count":sum(len(rows) for rows in q["evidence"].values()),
             "verify_sha256":q["verify_sha256"],"core_readback_sha256":validated["core_readback_sha256"],
             "action_receipt_sha256":q["action_receipt_sha256"],
             "operational_decision":"DENY","root_cause":"UNKNOWN","learn":"PENDING",
             "handoff_only":True,"execution_submitted":False,"action_authorized":False,
             "production_authorized":False}
    receipt["handoff_sha256"]=digest(receipt)
    credentials=[{"id":CREDENTIAL,"name":NAME,"type":"httpHeaderAuth",
                  "data":{"name":"Authorization","value":"Bearer "+token}}]
    # The reviewed native intake uses the same manualTrigger/httpRequest pair.
    # This separate workflow deliberately uses GET and cannot call Core.
    workflow={"id":WORKFLOW,"name":NAME+" — "+rid,"active":False,
              "nodes":[{"parameters":{},"id":"e17-trigger","name":TRIGGER,
                        "type":"n8n-nodes-base.manualTrigger","typeVersion":1,"position":[0,0]},
                       {"parameters":{"method":"GET","url":"http://e17-handoff:8188/v3/lab/runs/"+rid,
                                      "authentication":"genericCredentialType","genericAuthType":"httpHeaderAuth",
                                      "options":{"timeout":30000}},
                        "id":"e17-read","name":READER,"type":"n8n-nodes-base.httpRequest",
                        "typeVersion":4.2,"position":[260,0],
                        "credentials":{"httpHeaderAuth":{"id":CREDENTIAL,"name":NAME}}}],
              "connections":{TRIGGER:{"main":[[{"node":READER,"type":"main","index":0}]]}},
              "settings":{"executionOrder":"v1","saveDataErrorExecution":"none",
                          "saveDataSuccessExecution":"none","saveManualExecutions":False}}
    return receipt,credentials,[workflow]


def handler(receipt,token,audit=None):
    """Serve a frozen terminal projection on one exact path. No Core client."""
    require(type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token),"isolated read token")
    require(receipt["classification"]=="V3_E17_N8N_TERMINAL_HANDOFF"
            and receipt["handoff_only"] is True and receipt["production_authorized"] is False
            and receipt["execution_submitted"] is False and receipt["action_authorized"] is False
            and receipt["operational_decision"]=="DENY"
            and re.fullmatch(r"RUN-[A-F0-9]{16}",receipt["run_id"])
            and receipt["handoff_sha256"]==digest({k:v for k,v in receipt.items() if k!="handoff_sha256"}),
            "invalid frozen handoff")
    raw=json.dumps(receipt,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    require(len(raw)<=8192,"bounded terminal projection")
    path="/v3/lab/runs/"+receipt["run_id"]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,status,body):
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def deny(self):
            self.reply(403,b'{"production_authorized":false}')
        def do_GET(self):
            self.connection.settimeout(8)
            auth=self.headers.get_all("Authorization")
            if self.path!=path or not auth or len(auth)!=1 or not hmac.compare_digest(auth[0],"Bearer "+token):
                self.deny()
                return
            self.reply(200,raw)
            if audit is not None: audit(receipt)
        do_POST=do_PUT=do_PATCH=do_DELETE=do_HEAD=do_OPTIONS=do_TRACE=do_CONNECT=deny
    return Handler


def validate_readback(receipt,observed,before,after):
    """Caller supplies independent SQL projections before/after native n8n."""
    require(observed==receipt,"foreign n8n readback")
    require(before==after,"canonical runtime changed during read-only handoff")
    return {"classification":"V3_E17_N8N_HANDOFF_RECEIPT_CROSSCHECK",
            "source_sha":receipt["source_sha"],"run_id":receipt["run_id"],
            "handoff_sha256":receipt["handoff_sha256"],"workflow_id":WORKFLOW,
            "canonical_unchanged":True,"production_authorized":False}


def run_once(docker, root, source, episode, core, report, sql, emit,*,signed_images=None):
    """Run one native n8n CLI workflow on a separate internal network."""
    import inspect
    import os
    from pathlib import Path
    import secrets
    from named_e17_native_readback import pins, sql_query, validate_sql

    from named_e17_signed_companion import source_allowed,admit_images
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and source_allowed(source,signed_images is not None) and os.getuid()!=0
            and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and root==Path("/tmp/aiops-v3-rootless-ci")
            and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077
            and b"name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}").decode().strip()==str(root/"docker-data"),
            "disposable source-bound E17 LAB required")
    net="v3-e17-n8n-readonly-ci"
    gateway="e17-handoff"
    volume=net+"-data"
    for kind,name in (("network",net),("volume",volume),("container",gateway)):
        require(not docker(kind,"ls","-q","--filter","name=^"+name+"$").strip(),"existing n8n companion")
    token=secrets.token_hex(32)
    encryption=secrets.token_hex(32)
    for secret in (token,encryption): print("::add-mask::"+secret,flush=True)
    receipt,credentials,workflow=prepare(core,report,source,token)
    require(receipt["run_id"]==episode["run_id"],"foreign terminal dossier")
    p=pins(episode,report)
    def snapshot():
        native=validate_sql(json.loads(sql(sql_query(p))),p)
        counts=json.loads(sql("""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object('runs',(SELECT count(*) FROM aiops.runs),
'incidents',(SELECT count(*) FROM aiops.incidents),
'evidence',(SELECT count(*) FROM aiops.evidence),
'commands',(SELECT count(*) FROM aiops.command_receipts),
'events',(SELECT count(*) FROM aiops.run_events),
'executions',(SELECT count(*) FROM aiops.execution_receipts));
COMMIT;"""))
        return {"owned":native,"totals":counts}
    before=snapshot()
    if signed_images is None:
        demo=json.loads((root/"named-demo-images.json").read_text())
        browser=demo["browser_id"]
        require(demo["source_sha"]==source and demo["production_authorized"] is False
                and re.fullmatch(r"sha256:[a-f0-9]{64}",browser),"foreign gateway appliance")
        b,=json.loads(docker("image","inspect",browser))
        require(b["Id"]==browser and b["Config"]["Labels"]["org.opencontainers.image.revision"]==source,
                "gateway appliance identity")
        tag="n8nio/n8n:2.40.6"
        docker("pull","--platform","linux/amd64",tag,timeout=420)
        image,=json.loads(docker("image","inspect",tag))
        refs=[v for v in image["RepoDigests"] if re.fullmatch(r"(?:docker[.]io/)?n8nio/n8n@sha256:[a-f0-9]{64}",v)]
        require(len(refs)==1 and image["Os"]=="linux" and image["Architecture"]=="amd64","immutable n8n image")
        ref=refs[0]
        pinned,=json.loads(docker("image","inspect",ref))
        require(pinned["Id"]==image["Id"],"n8n image identity")
    else:
        admitted=admit_images(docker,signed_images,("n8n","enterprise-browser"),source)
        browser=admitted["enterprise-browser"]["engine_image_id"]
        ref=admitted["n8n"]["reference"]
        image,=json.loads(docker("image","inspect",ref))
        require(image["Id"]==admitted["n8n"]["engine_image_id"],"restored n8n identity")
    private=root/"e17-n8n-private"
    private.mkdir(mode=0o700)
    def envfile(name,rows):
        path=private/name
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as f:
            for k,v in rows.items(): f.write(k+"="+v+"\n")
        return str(path)
    gateway_env=envfile("gateway.env",{"E17_HANDOFF_TOKEN":token,
        "E17_HANDOFF_JSON":json.dumps(receipt,separators=(",",":"))})
    n8n_env=envfile("n8n.env",{"N8N_ENCRYPTION_KEY":encryption,"N8N_DIAGNOSTICS_ENABLED":"false",
        "N8N_VERSION_NOTIFICATIONS_ENABLED":"false","N8N_TEMPLATES_ENABLED":"false",
        "N8N_BLOCK_ENV_ACCESS_IN_NODE":"true","N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS":"true",
        "N8N_LOG_LEVEL":"error","EXECUTIONS_DATA_SAVE_ON_SUCCESS":"none",
        "EXECUTIONS_DATA_SAVE_ON_ERROR":"none","EXECUTIONS_DATA_SAVE_MANUAL_EXECUTIONS":"false"})
    # Assemble the exact reviewed handler and helpers, not a second implementation.
    server="import hmac,json,re,hashlib,os\nfrom http.server import BaseHTTPRequestHandler,ThreadingHTTPServer\n"
    server+="\n".join(inspect.getsource(fn) for fn in (require,digest,handler))
    server+="\nreceipt=json.loads(os.environ['E17_HANDOFF_JSON'])\n"
    server+="def audit(row): print('E17_HANDOFF_RECEIPT '+json.dumps(row,sort_keys=True),flush=True)\n"
    server+="ThreadingHTTPServer(('0.0.0.0',8188),handler(receipt,os.environ['E17_HANDOFF_TOKEN'],audit)).serve_forever()\n"
    compile(server,"<e17-handoff>","exec")
    common=("--network",net,"--pull","never","--user","1000:1000","--cap-drop","ALL",
            "--security-opt","no-new-privileges:true")
    made_net=made_vol=made_gateway=False
    ui_name="v3-e17-n8n-ui"
    require(not docker("ps","-aq","--filter","name=^/"+ui_name+"$").strip(),"existing n8n UI")
    owner="V3Lab!"+secrets.token_hex(24)
    print("::add-mask::"+owner,flush=True)
    owner_env=envfile("owner.env",{"E17_N8N_OWNER_PASSWORD":owner})
    from named_e17_n8n_capture import journey
    def start_ui():
        cid=docker("run","-d","--name",ui_name,*common,"--env-file",n8n_env,
                   "-e","N8N_SECURE_COOKIE=false","-e","N8N_PERSONALIZATION_ENABLED=false",
                   "--mount",f"type=volume,source={volume},target=/home/node/.n8n",ref).decode().strip()
        row,=json.loads(docker("inspect","--type","container",cid))
        require(row["Image"]==image["Id"] and set(row["NetworkSettings"]["Networks"])=={net}
                and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"],"n8n UI identity")
        return cid
    def stop_ui():
        if docker("ps","-aq","--filter","name=^/"+ui_name+"$").strip():
            # Allow native n8n shutdown to flush its private SQLite store.
            docker("stop","--time","20",ui_name,timeout=40)
            docker("rm",ui_name,timeout=30)
    phase="NETWORK"
    try:
        docker("network","create","--internal",net)
        made_net=True
        require(docker("network","inspect",net,"--format","{{.Internal}}").strip()==b"true","private n8n network")
        docker("volume","create",volume)
        made_vol=True
        phase="GATEWAY"
        cid=docker("run","-d","--name",gateway,*common,"--read-only","--env-file",gateway_env,
                   "--entrypoint","python",browser,"-B","-c",server).decode().strip()
        made_gateway=True
        row,=json.loads(docker("inspect","--type","container",cid))
        require(row["Image"]==browser and set(row["NetworkSettings"]["Networks"])=={net}
                and not row["HostConfig"]["PortBindings"] and row["HostConfig"]["ReadonlyRootfs"]
                and not row["HostConfig"]["Privileged"],"gateway isolation")
        # Confirm listener readiness and refusal without the token. No audit entry.
        ready="""import time,urllib.request,urllib.error,sys
for i in range(40):
    try:
        urllib.request.urlopen('http://127.0.0.1:8188/health',timeout=2)
    except urllib.error.HTTPError as e:
        if e.code==403:sys.exit(0)
    except OSError:pass
    time.sleep(1)
sys.exit(1)
"""
        docker("exec",cid,"python","-B","-c",ready,timeout=100)
        require(not docker("logs",cid,timeout=10).strip(),"unexpected handoff receipt")
        def cli(*args,data=None,timeout=120):
            return docker("run","--rm","-i",*common,"--env-file",n8n_env,
                   "--mount",f"type=volume,source={volume},target=/home/node/.n8n",*args,
                   data=data,timeout=timeout)
        # Preserve the qualified CLI-first lifecycle. Initialize the owner only
        # after the single native execution, with no later CLI process touching
        # the owner account or its authenticated browser session.
        for kind,payload in (("credentials",credentials),("workflow",workflow)):
            phase="IMPORT_"+kind.upper()
            script='umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:'+kind+' --input="$f"'
            cli("--entrypoint","sh",ref,"-c",script,data=json.dumps(payload).encode())
        phase="EXECUTE"
        emit("named-n8n-handoff-attempt.json",{"classification":"V3_E17_N8N_HANDOFF_ATTEMPT",
             "source_sha":source,"run_id":receipt["run_id"],"handoff_sha256":receipt["handoff_sha256"],
             "state":"UNKNOWN","automatic_retry":False,"production_authorized":False})
        cli("--entrypoint","n8n",ref,"execute","--id="+WORKFLOW,"--rawOutput",timeout=180)
        phase="READBACK"
        raw=docker("logs",cid,timeout=15)
        lines=raw.decode().splitlines()
        prefix="E17_HANDOFF_RECEIPT "
        require(len(raw)<=16384 and len(lines)==1 and lines[0].startswith(prefix),"exactly one native readback")
        observed=json.loads(lines[0][len(prefix):])
        after=snapshot()
        result=validate_readback(receipt,observed,before,after)
        emit("named-n8n-handoff.json",{**result,"result":"PASS","receipt":receipt,
             "n8n_image":ref,"n8n_image_id":image["Id"],"gateway_image_id":browser,
             "sql_before_sha256":digest(before),"sql_after_sha256":digest(after),
             "sql_totals_before":before["totals"],"sql_totals_after":after["totals"],
             "native_cli_executions":1,"gateway_reads":1,"browser_qualified":False,
             "automatic_retry":False})
        phase="UI_CAPTURE"
        try:
            ui=start_ui()
            capture=journey(docker,root,ui,browser,owner_env,receipt,workflow[0])
            require(snapshot()==after and docker("logs",cid,timeout=15)==raw,
                    "canvas changed canonical state or triggered additional handoff")
            emit("named-n8n-capture.json",{**capture,"gateway_reads_unchanged":True,
                                        "canonical_unchanged":True})
        finally: stop_ui()
    except Exception:
        failure_name="named-n8n-capture-failure.json" if phase=="UI_CAPTURE" else "named-n8n-handoff-failure.json"
        emit(failure_name,{"classification":"V3_E17_N8N_HANDOFF_FAILURE",
             "source_sha":source,"run_id":receipt["run_id"],"phase":phase,
             "automatic_retry":False,"production_authorized":False})
        raise
    finally:
        try:
            if made_gateway: docker("rm","-f",gateway,timeout=30)
        finally:
            try:
                if made_vol: docker("volume","rm",volume,timeout=30)
            finally:
                try:
                    if made_net: docker("network","rm",net,timeout=30)
                finally:
                    for f in private.iterdir(): f.unlink()
                    private.rmdir()
