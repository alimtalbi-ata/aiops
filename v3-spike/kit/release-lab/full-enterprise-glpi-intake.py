"""Project the same installed n8n intake into native GLPI, one explicit LAB ticket.

The existing signed images are unchanged. Only the receiver-side credential bootstrap
is adapted from the qualified GLPI fixture. The ticket is created using native REST,
not SQL or an injected fixture. No Core write or remediation authorization.
"""
import hashlib, json, os, re, secrets, subprocess, time
from pathlib import Path
from urllib.request import Request
from urllib.error import URLError
from glpi_rest import LabGLPI
from oci_transport import require, digest

SOURCE="b812ad4b412b55571aadc262c4fdd3e6d490e252"
INCIDENT="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"

def project(intake,daemon,bom,archive):
    return _project(intake,daemon,bom,archive,SOURCE)

def _project(intake,daemon,bom,archive,source):
    require(intake["classification"]=="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY"
            and intake["result"]=="PASS" and intake["source_sha"]==source
            and intake["receiver_daemon"]==daemon and intake["bom_sha256"]==bom
            and intake["archive_sha256"]==archive and intake["executions"]==1
            and intake["execution_receipts"]==0 and intake["action_authorized"] is False
            and intake["production_authorized"] is False,"foreign intake")
    c=intake["canonical"]
    rid=c["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) is not None
            and c==dict(run_id=rid,incident_id=INCIDENT,mode="DEMO",status="CREATED",
                    scenario_id="N8N-SYNTHETIC-INTAKE",synthetic=True,tenant="synthetic-demo",
                    execution_receipts=0,nonpending_stages=0,gates=0),"canonical identity")
    require(intake["gateway_receipt"]==dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",
            incident_id=INCIDENT,run_id=rid,core_status="CREATED",execution_submitted=False,
            action_authorized=False,production_authorized=False),"gateway binding")
    title="[SYNTHETIC] VCENTER_API_DOWN — "+rid
    body="\n".join(("AIOPS V3 LAB — native n8n intake","Incident: "+INCIDENT,
                    "Run: "+rid,"Core status: CREATED","Source: canonical n8n intake",
                    "Root cause: UNKNOWN","Operational decision: DENY",
                    "No Worker execution or recovery established"))
    return {"name":title,"content":body,"entities_id":0,"status":1}

def create_ticket(client,fields):
    require(client.session is not None,"native session required")
    req=Request(client.base+"Ticket",method="POST",
                data=json.dumps({"input":fields}).encode(),
                headers={"App-Token":client.app_token,"Session-Token":client.session,
                         "Content-Type":"application/json","Accept":"application/json"})
    with client.opener.open(req,timeout=15) as response:
        raw=response.read(65537)
        require(response.status in (200,201) and len(raw)<=65536,"native creation response")
    created=json.loads(raw)
    require(type(created.get("id")) is int and created["id"]>0,"ticket identity")
    return created["id"]

def run_once(command,env,intake_path,glpi_identity,daemon,bom,archive):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")=="archive/v3-full-enterprise-retained-receiver-prep-20261208"
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
    require(command[:3]==["compose","--project-name","v3-full-glpi-ci"],"private GLPI project")
    raw=intake_path.read_bytes()
    intake=json.loads(raw)
    fields=project(intake,daemon,bom,archive)
    return _run_native(command,env,intake_path,glpi_identity,daemon,bom,archive,raw,intake,fields,SOURCE)

def run_converged(args,command,env,out,glpi_identity,daemon):
    from full_enterprise_intake_profile import GLPI_BRANCH, receiver_branch
    from full_enterprise_glpi_readback import ARCHIVE, BOM, SOURCE as source, preview
    require(getattr(args,"converged_glpi",False) is True and receiver_branch(args,"")==GLPI_BRANCH
            and args.bom_sha==BOM and args.archive_sha==ARCHIVE
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock",
            "native GLPI requires pinned isolated CI")
    require(command[:3]==["compose","--project-name","v3-full-glpi-ci"],"private GLPI project")
    intake_path=out/"n8n-installed-intake.json"
    obs_path=out/"n8n-installed-observability.json"
    require(not (out/"glpi-installed-ticket.json").exists(), "no ticket replay")
    raw,obs=intake_path.read_bytes(),obs_path.read_bytes()
    checked=preview(raw,obs,daemon)
    require(intake_path.read_bytes()==raw and obs_path.read_bytes()==obs,"input receipt changed")
    result=_run_native(command,env,intake_path,glpi_identity,daemon,BOM,ARCHIVE,raw,json.loads(raw),checked["draft"],source)
    require(obs_path.read_bytes()==obs,"observability receipt changed")
    return dict(result,observability_sha256=checked["observability_sha256"])

def _run_native(command,env,intake_path,glpi_identity,daemon,bom,archive,raw,intake,fields,source):
    private={**env,"AIOPS_GLPI_DISPOSABLE":"v3-full-glpi-ci",
             "AIOPS_GLPI_APP_TOKEN":secrets.token_hex(24),"AIOPS_GLPI_USER_TOKEN":secrets.token_hex(24)}
    for k in ("AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN"):
        print("::add-mask::"+private[k],flush=True)
    def invoke(args,input=None,timeout=60):
        try:
            return subprocess.check_output(["docker",*args],input=input,env=private,stderr=subprocess.PIPE,timeout=timeout)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            raise RuntimeError("GLPI native preparation failed; no automatic replay") from None
    def identity():
        cid=invoke([*command,"ps","-q","glpi"]).decode().strip()
        require(re.fullmatch(r"[a-f0-9]{12,64}",cid) is not None,"GLPI container identity")
        info,=json.loads(invoke(["inspect",cid]))
        require(info["Id"]==glpi_identity["container_id"] and info["Image"]==glpi_identity["image_id"]
                and info["State"]["Running"] is True
                and info["Config"]["Labels"]["com.docker.compose.project"]=="v3-full-glpi-ci","foreign GLPI")
    identity()
    for i in range(90):
        try:
            invoke([*command,"exec","-T","glpi","test","-f","/var/glpi/config/config_db.php"],timeout=10)
            break
        except RuntimeError:
            if i==89: raise
            time.sleep(2)
    bootstrap=Path(__file__).with_name("full-enterprise-glpi-bootstrap.php").read_bytes()
    keys=("AIOPS_GLPI_DISPOSABLE","AIOPS_GLPI_APP_TOKEN","AIOPS_GLPI_USER_TOKEN")
    flags=[a for k in keys for a in ("-e",k)]
    result=invoke([*command,"exec","-T","-u","www-data",*flags,"glpi","php"],bootstrap)
    require(json.loads(result)=={"api_ready":True,"tickets_created":0},"bootstrap receipt")
    invoke([*command,"restart","glpi"],timeout=120)
    port=int(private["GLPI_LAB_PORT"])
    # Only session establishment may be retried after restart. Never retry a ticket POST.
    for i in range(60):
        client=LabGLPI(port,private["AIOPS_GLPI_APP_TOKEN"],private["AIOPS_GLPI_USER_TOKEN"])
        try:
            client.__enter__()
            break
        except (OSError,ValueError,KeyError):
            if i==59: raise RuntimeError("GLPI REST readiness failed") from None
            time.sleep(2)
    try:
        try:
            tid=create_ticket(client,fields)
            ticket,followups=client.read_ticket(tid)
        except (OSError,ValueError,KeyError):
            raise RuntimeError("GLPI native ticket outcome unverified; no automatic replay") from None
        require(ticket["name"]==fields["name"] and int(ticket["status"])==1
                and all(part in ticket["content"] for part in fields["content"].splitlines())
                and not followups,"native ticket readback")
        canonical=hashlib.sha256(json.dumps([ticket,followups],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    finally:
        client.__exit__(None,None,None)
    identity()
    require(intake_path.read_bytes()==raw,"intake receipt changed")
    return {"classification":"V3_FULL_ENTERPRISE_NATIVE_GLPI_INTAKE_PROJECTION_ONLY",
            "result":"PASS","source_sha":source,"receiver_daemon":daemon,"bom_sha256":bom,"archive_sha256":archive,
            "intake_receipt_sha256":digest(raw),"run_id":intake["canonical"]["run_id"],"incident_id":INCIDENT,
            "ticket_id":tid,"ticket_status":1,"native_ticket_sha256":canonical,"native_rest_created":True,
            "native_rest_readback":True,"root_cause":"UNKNOWN","action_authorized":False,
            "production_authorized":False,"runtime_qualified":False}
