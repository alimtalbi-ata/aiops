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
from full_enterprise_producer_pins import NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json
from gamma_v2_base_identity import base_identity
from verify_gamma_status_v2_transport import IDENTITY
from importlib import import_module

SOURCE="b812ad4b412b55571aadc262c4fdd3e6d490e252"
INCIDENT="INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1"

def project(intake,daemon,bom,archive):
    """Preserve the previously qualified historical projection."""
    return _project(intake,daemon,bom,archive,SOURCE)


def project_retained_named(intake, daemon, expected_run):
    """Build fields only for the current signed LAB tuple, not a ticket or permission.

    The caller must pass the Run and daemon from the same verified installation.
    This does not start the historical bootstrap, open a session or make writes.
    """
    repo = Path(__file__).resolve().parents[3]
    pins = read_json(repo / ".github/lab-pins/e17-named-ab91c2c9.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode()).hexdigest() == RETAINED_NAMED_PINS_SHA256,
            "foreign retained pins")
    require(type(daemon) is str and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", daemon)
            and daemon != pins["producer_daemon_id"]
            and type(expected_run) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", expected_run),
            "foreign daemon or Run")
    fields = _project(intake, daemon, pins["bom_sha256"], pins["content_tar_sha256"], NAMED_SOURCE)
    require(intake["canonical"]["run_id"] == expected_run, "unexpected Run in ticket projection")
    return fields


def _project(intake,daemon,bom,archive,source,incident=INCIDENT):
    require(intake["classification"]=="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY"
            and intake["result"]=="PASS" and intake["source_sha"]==source
            and intake["receiver_daemon"]==daemon and intake["bom_sha256"]==bom
            and intake["archive_sha256"]==archive and intake["executions"]==1
            and intake["execution_receipts"]==0 and intake["action_authorized"] is False
            and intake["production_authorized"] is False,"foreign intake")
    c=intake["canonical"]
    rid=c["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) is not None
            and c==dict(run_id=rid,incident_id=incident,mode="DEMO",status="CREATED",
                    scenario_id="N8N-SYNTHETIC-INTAKE",synthetic=True,tenant="synthetic-demo",
                    execution_receipts=0,nonpending_stages=0,gates=0),"canonical identity")
    require(intake["gateway_receipt"]==dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",
            incident_id=incident,run_id=rid,core_status="CREATED",execution_submitted=False,
            action_authorized=False,production_authorized=False),"gateway binding")
    title="[SYNTHETIC] VCENTER_API_DOWN — "+rid
    body="\n".join(("AIOPS V3 LAB — native n8n intake","Incident: "+incident,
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

RETAINED_TICKET_BRANCH = "archive/v3-glpi-retained-projection-20261210"
RETAINED_TICKET_PROJECT = "v3-lab-glpi-ticket-glpi"


def run_once(command,env,intake_path,glpi_identity,daemon,bom,archive):
    """Unchanged historical entry and scope."""
    return _run_once(command,env,intake_path,glpi_identity,daemon,bom,archive,
                     "archive/v3-full-enterprise-retained-receiver-prep-20261208",
                     "v3-full-glpi-ci", SOURCE, None)


def run_retained_once(command,env,intake_path,glpi_identity,daemon,bom,archive,expected_run):
    """Single fresh synthetic ticket in the exact disposable retained LAB."""
    return _run_once(command,env,intake_path,glpi_identity,daemon,bom,archive,
                     RETAINED_TICKET_BRANCH, RETAINED_TICKET_PROJECT, NAMED_SOURCE, expected_run)


def project_v2(intake,daemon,expected_run,pins):
    source,expected=base_identity(Path(__file__).resolve().parents[3]/
                                 ".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=pins)
    require(source==IDENTITY[0] and type(daemon) is str
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",daemon)
            and daemon!=expected.producer_daemon,"foreign V2 receiver")
    helper=import_module("full-enterprise-n8n-intake")
    require(intake["canonical"]["run_id"]==expected_run,"foreign V2 Run")
    return _project(intake,daemon,expected.bom_sha,expected.archive_sha,source,
                    helper.event_incident(helper.V2_EVENT))


def run_v2_once(command,env,intake_path,glpi_identity,daemon,bom,archive,expected_run,pins):
    """One synthetic ticket on C's disposable official V2 receiver only."""
    from cold_gamma_v2_receiver import RECEIVER_BRANCH
    from gamma_v2_observability_ci import PROJECT
    require(os.getenv("GITHUB_RUN_ATTEMPT")=="1" and os.getenv("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops",
            "exact first V2 attempt required")
    return _run_once(command,env,intake_path,glpi_identity,daemon,bom,archive,
                     RECEIVER_BRANCH,PROJECT+"-glpi",IDENTITY[0],expected_run,v2_pins=pins)


def project_common(intake,daemon,expected_run,pins,source,bom,archive):
    from common_oci_business_scope import common_profile
    actual,expected=common_profile(pins)
    n=import_module("full-enterprise-n8n-intake")
    require(source==actual and type(daemon) is str
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",daemon)
            and daemon!=expected.producer_daemon and bom==expected.bom_sha and archive==expected.archive_sha
            and intake["canonical"]["run_id"]==expected_run,"foreign common GLPI context")
    return _project(intake,daemon,bom,archive,source,n.event_incident(n.COMMON_EVENT))


def run_common_once(command,env,intake_path,glpi_identity,daemon,bom,archive,expected_run,pins):
    from common_oci_cold_receiver import BUSINESS_BRANCH, IDENTITY as COMMON
    from common_oci_business_scope import common_profile
    from gamma_v2_observability_ci import PROJECT
    source,_=common_profile(pins)
    require(source==COMMON[0],"foreign common source")
    return _run_once(command,env,intake_path,glpi_identity,daemon,bom,archive,
                     BUSINESS_BRANCH,PROJECT+"-glpi",source,expected_run,common_pins=pins)


def _run_once(command,env,intake_path,glpi_identity,daemon,bom,archive,branch,project_name,source,expected_run,*,v2_pins=None,common_pins=None):
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("GITHUB_REF_NAME")==branch
            and os.getuid()!=0 and os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
    require(command[:3]==["compose","--project-name",project_name],"private GLPI project")
    raw=intake_path.read_bytes()
    intake=json.loads(raw)
    if common_pins is not None:
        require(v2_pins is None,"ambiguous ticket projection")
        fields=project_common(intake,daemon,expected_run,common_pins,source,bom,archive)
    elif v2_pins is not None:
        fields=project_v2(intake,daemon,expected_run,v2_pins)
        require(intake["bom_sha256"]==bom and intake["archive_sha256"]==archive,"foreign V2 context")
    elif source == NAMED_SOURCE:
        fields = project_retained_named(intake, daemon, expected_run)
        require(intake["bom_sha256"] == bom and intake["archive_sha256"] == archive,
                "foreign retained ticket context")
    else:
        fields = project(intake,daemon,bom,archive)
    private={**env,"AIOPS_GLPI_DISPOSABLE":project_name,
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
                and info["Config"]["Labels"]["com.docker.compose.project"]==project_name,"foreign GLPI")
    identity()
    if source == NAMED_SOURCE or v2_pins is not None or common_pins is not None:
        require(intake_path.name == "n8n-installed-intake.json", "unexpected retained receipt name")
        with intake_path.with_name("glpi-ticket-attempt.json").open("x") as f:
            json.dump({"state": "RESERVED", "run_id": expected_run}, f, sort_keys=True)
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
            headers={"Session-Token":client.session}
            if v2_pins is not None or common_pins is not None:
                require(client._get("Ticket?range=0-9",headers)==[],"fresh GLPI required")
            tid=create_ticket(client,fields)
            ticket,followups=client.read_ticket(tid)
            if v2_pins is not None or common_pins is not None:
                listed=client._get("Ticket?range=0-9",headers)
                require(type(listed) is list and len(listed)==1 and listed[0].get("id")==tid,"expected exactly one native GLPI ticket")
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
            "intake_receipt_sha256":digest(raw),"run_id":intake["canonical"]["run_id"],"incident_id":intake["canonical"]["incident_id"],
            "ticket_id":tid,"ticket_status":1,"native_ticket_sha256":canonical,"native_rest_created":True,
            "native_rest_readback":True,"root_cause":"UNKNOWN","action_authorized":False,
            "production_authorized":False,"runtime_qualified":False}
