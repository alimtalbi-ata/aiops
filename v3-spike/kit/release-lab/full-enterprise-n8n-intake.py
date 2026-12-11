"""One real n8n intake on the running signed Enterprise LAB, default disabled."""
import json,re,subprocess,time
from oci_transport import digest, require

FAMILY="VCENTER_API_DOWN"
EVENT="INSTALLED1"
V2_EVENT="V2FIRST1"
COMMON_EVENT="COMOCI1"
INCIDENT="INC-N8N-LAB-"+FAMILY+"-"+EVENT
WORKFLOW="V3N8NWORKFLOW001"
CREDENTIAL="V3N8NCRED0000001"
NAME="V3 LAB intake"
PREFIX="V3_N8N_GATEWAY_RECEIPT "
SQL="""BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
select json_build_object(
 'runs_total',(select count(*) from aiops.runs),
 'incidents_total',(select count(*) from aiops.incidents),
 'matches',(select coalesce(json_agg(row_to_json(q)),'[]'::json) from (
 select r.run_id,r.incident_id,r.mode,r.status,r.scenario_id,i.synthetic,
 i.payload->>'tenant' as tenant,
 (select count(*) from aiops.execution_receipts e where e.run_id=r.run_id) as execution_receipts,
 (select count(*) from aiops.run_stage_state s where s.run_id=r.run_id and s.state<>'PENDING') as nonpending_stages,
 (select count(*) from aiops.gates g where g.run_id=r.run_id) as gates
 from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id
 where i.incident_id='INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1') q));
COMMIT;
"""

def event_incident(event):
    require(event in (EVENT,V2_EVENT,COMMON_EVENT),"unaudited synthetic event")
    return "INC-N8N-LAB-"+FAMILY+"-"+event


def imports(raw,token,*,event=EVENT):
    event_incident(event)
    require(re.fullmatch(r"[a-f0-9]{64}",token) is not None,"intake token format")
    w=json.loads(raw)
    require(w["active"] is False and len(w["nodes"])==2 and
            [n["type"] for n in w["nodes"]]==["n8n-nodes-base.manualTrigger","n8n-nodes-base.httpRequest"],"signed workflow shape")
    trigger,node=w["nodes"]
    require(trigger["parameters"]=={} and set(w["connections"])=={trigger["name"]}
            and w["connections"][trigger["name"]]=={"main":[[{"node":node["name"],"type":"main","index":0}]]},"signed workflow wiring")
    params=node["parameters"]
    require(params["url"]=="http://n8n-intake:8188/v3/lab/incident"
            and params["method"]=="POST" and params["authentication"]=="genericCredentialType"
            and params["genericAuthType"]=="httpHeaderAuth" and params["sendBody"] is True
            and params["specifyBody"]=="json" and params["options"]=={"timeout":30000}
            and set(params)=={"method","url","authentication","genericAuthType","sendBody","specifyBody","jsonBody","options"},
            "foreign request")
    require(w["settings"]=={"executionOrder":"v1","saveDataErrorExecution":"none",
            "saveDataSuccessExecution":"none","saveManualExecutions":False},"workflow persistence")
    w["id"]=WORKFLOW
    node["credentials"]={"httpHeaderAuth":{"id":CREDENTIAL,"name":NAME}}
    params["jsonBody"]="={{ "+json.dumps({"event_id":event,"family":FAMILY,"synthetic":True,"tenant":"synthetic-demo"})+" }}"
    credentials=[{"id":CREDENTIAL,"name":NAME,"type":"httpHeaderAuth",
                  "data":{"name":"Authorization","value":"Bearer "+token}}]
    return json.dumps(credentials).encode(),json.dumps([w]).encode()

def validate_result(before,after,receipt,*,event=EVENT):
    incident=event_incident(event)
    require(before["matches"]==[] and after["runs_total"]==before["runs_total"]+1
            and after["incidents_total"]==before["incidents_total"]+1 and len(after["matches"])==1,"canonical delta")
    row,=after["matches"]
    rid=row["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) is not None
            and row=={"run_id":rid,"incident_id":incident,"mode":"DEMO","status":"CREATED",
                    "scenario_id":"N8N-SYNTHETIC-INTAKE","synthetic":True,"tenant":"synthetic-demo",
                    "execution_receipts":0,"nonpending_stages":0,"gates":0},"canonical readback")
    require(receipt=={"classification":"V3_N8N_SYNTHETIC_INTAKE_ONLY","incident_id":incident,
                     "run_id":rid,"core_status":"CREATED","execution_submitted":False,
                     "action_authorized":False,"production_authorized":False},"foreign gateway receipt")
    return row

def cli_args(command,kind):
    args=[*command,"run","--rm","--no-deps","-T","--pull","never"]
    if kind in ("credentials","workflow"):
        return [*args,"--entrypoint","sh","n8n","-c",
                'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:'+kind+' --input="$f"']
    require(kind=="execute","unsupported CLI operation")
    return [*args,"n8n","execute","--id="+WORKFLOW,"--rawOutput"]

def failure_category(raw):
    # Return only fixed labels, never CLI output, input, credentials or URLs.
    raw=(raw or b"").lower()
    for markers,label in (
        ((b"sqlite_busy",b"database is locked"),"SQLITE_LOCK"),
        ((b"workflow not found",b"could not find workflow",b"workflow with id"),"WORKFLOW_LOOKUP"),
        ((b"could not decrypt",b"credentials could not be decrypted",b"encryption key"),"CREDENTIAL_DECRYPTION"),
        ((b"econnrefused",b"enotfound",b"eai_again"),"NETWORK_OR_DNS"),
        ((b"403",b"forbidden"),"HTTP_403_HINT"),
        ((b"503",b"service unavailable"),"HTTP_503_HINT")):
        if any(m in raw for m in markers): return label
    return "UNKNOWN"

def run_once(command,env,bundle,gateway_id,source,daemon,bom,archive,diagnostic_path,*,event=EVENT):
    # Caller already verified the full signed support and same-daemon startup.
    manifest=json.loads((bundle/"console-distribution-manifest.json").read_bytes())
    template=(bundle/"n8n-incident-to-run.json").read_bytes()
    require(digest(template)=="sha256:"+manifest["files"]["n8n-incident-to-run.json"],"template changed")
    incident=event_incident(event)
    credentials,workflow=imports(template,env["V3_N8N_INTAKE_TOKEN"],event=event)
    last_failure={}
    def invoke(args,input=None,timeout=120):
        try:
            return subprocess.check_output(["docker",*args],input=input,env=env,stderr=subprocess.PIPE,timeout=timeout)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            last_failure.update(exit_code=exc.returncode if isinstance(exc,subprocess.CalledProcessError) else None,
                                timeout=isinstance(exc,subprocess.TimeoutExpired),
                                category=failure_category((exc.stderr or b"")+(exc.output or b"")))
            raise RuntimeError("installed n8n operation failed; no automatic replay") from None
    def sql():
        raw=invoke([*command,"exec","-T","postgres","psql","-qAt","-v","ON_ERROR_STOP=1","-U","aiops","-d","aiops"],SQL.replace(INCIDENT,incident).encode())
        require(len(raw)<=8192,"SQL projection bound")
        return json.loads(raw)
    def receipts():
        raw=invoke(["logs",gateway_id],timeout=15)
        require(len(raw)<=65536,"gateway log bound")
        lines=raw.decode().splitlines()
        require(all(x.startswith(PREFIX) for x in lines),"unexpected gateway log")
        return [json.loads(x[len(PREFIX):]) for x in lines]
    before=sql()
    require(before["matches"]==[] and receipts()==[],"fresh intake required")
    # Reuse the qualified disposable one-shot CLI pattern. The long-lived n8n
    # service has already passed health checks; stop it while the CLI owns
    # its existing volume, leaving the gateway and technical services live.
    phase="STOP_SERVER"
    stopped=False
    try:
        invoke([*command,"stop","n8n"])
        stopped=True
        for kind,raw in (("credentials",credentials),("workflow",workflow)):
            phase="IMPORT_"+kind.upper()
            invoke(cli_args(command,kind),raw)
        del credentials
        phase="EXECUTE"
        invoke(cli_args(command,"execute"))
        phase="GATEWAY_RECEIPT"
        for i in range(10):
            observed=receipts()
            if len(observed)==1: break
            require(not observed and i<9,"gateway receipt count")
            time.sleep(1)
        phase="CANONICAL_SQL"
        row=validate_result(before,sql(),observed[0],event=event)
    except Exception:
        diagnostic={"classification":"V3_INSTALLED_N8N_FAILURE_ONLY","result":"FAIL",
                    "source_sha":source,"receiver_daemon":daemon,"bom_sha256":bom,"archive_sha256":archive,
                    "phase":phase,"cli":dict(last_failure),"automatic_execution_replayed":False,
                    "production_authorized":False,"runtime_qualified":False}
        try:
            seen=receipts()
            diagnostic["gateway_receipt_count"]=len(seen)
        except Exception:
            diagnostic["gateway_receipt_count"]=None
        try:
            after=sql()
            diagnostic["canonical_delta"]={"runs":after["runs_total"]-before["runs_total"],
                                           "incidents":after["incidents_total"]-before["incidents_total"],
                                           "matching_runs":len(after["matches"])}
        except Exception:
            diagnostic["canonical_delta"]=None
        with diagnostic_path.open("x") as f: json.dump(diagnostic,f,sort_keys=True)
        raise
    finally:
        if stopped:
            invoke([*command,"start","n8n"])
    return {"classification":"V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY","result":"PASS",
            "source_sha":source,"receiver_daemon":daemon,"bom_sha256":bom,"archive_sha256":archive,
            "workflow_id":WORKFLOW,"family":FAMILY,"canonical":row,"gateway_receipt":observed[0],
            "executions":1,"execution_receipts":0,"action_authorized":False,"runtime_qualified":False,
            "production_authorized":False}
