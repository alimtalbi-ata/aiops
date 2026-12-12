"""Trusted signed receiver host adapter; no Docker socket in any LAB service.

Called only after the existing cold signature/manifest/claim checks and the
owner job exit. The caller must pass the private directory of this invocation.
A changed runtime after the write invalidates the proof, not the transaction.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from e32_cache_receiver_overlay import ROLES
from e32_receiver_runtime_identity import runtime_identity, require_same_runtime
from e32_runtime_confirmation_pipe import exchange
from e32_temporal_capture_diagnostics import CaptureFailure, decode_phase

PROJECT = "v3-e32-signed-action"
NETWORK = PROJECT + "_backend"
VOLUME = PROJECT + "-owner-state"
_PHASE = "receiver_guard"
_WRITER_CONFIRMED = False
_WRITER_REPLY_PARSED = False
_ON_FAILURE_READBACK = None


def phase(value):
    global _PHASE
    _PHASE = value



def require(ok):
    if not ok:
        raise ValueError("unverified native receiver job")


def read(path, limit=524288):
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    require(0 < len(raw) <= limit)
    def unique(rows):
        out = {}
        for k,v in rows:
            require(k not in out)
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=unique)


def docker(*args):
    return subprocess.check_output(["docker", *args], timeout=30, stderr=subprocess.PIPE).decode()


def inspect_one(identifier):
    row, = json.loads(docker("inspect", identifier))
    return row


def observe(cold, sealed, source, producer, *, profile="legacy17"):
    rows = {}
    for role in ROLES:
        ids = docker("ps", "--no-trunc", "-q",
            "--filter", "label=com.docker.compose.project="+PROJECT,
            "--filter", "label=com.docker.compose.service="+role).splitlines()
        require(len(ids)==1)
        row = inspect_one(ids[0])
        require(set(row["NetworkSettings"]["Networks"]) == {NETWORK}
                and not row["HostConfig"]["Privileged"]
                and not row["HostConfig"]["PortBindings"])
        rows[role] = row
    require(docker("network","inspect","--format","{{.Internal}}",NETWORK).strip()=="true")
    return runtime_identity(cold=cold,sealed_images=sealed,live=rows,
        daemon_id=docker("info","--format","{{.ID}}").strip(),
        source_sha=source,producer_run=producer,profile=profile)


def terminal_readback(result, view):
    """Check the existing Core API projection, not the writer's return alone."""
    run = view["run"]
    require(result["classification"] == "E32_CORE_RECONCILIATION_RECORDED"
            and run["run_id"] == result["run_id"]
            and run["incident_id"] == result["incident_id"]
            and run["mode"] == "DEMO" and run["scenario_id"] == "CI-INGEST"
            and run["status"] == result["status"]
            and run["version"] == result["final_version"]
            and result["final_version"] == result["expected_version"] + 3)
    events = [e for e in view["events"] if e["event_type"] == "E32_OUTCOME_RECONCILED"]
    require(len(events) == 1)
    event = events[0]
    binding = {k:v for k,v in result.items() if k != "idempotent"}
    stage = "PASS" if run["status"] == "RESOLVED" else "BLOCKED"
    require(event["payload"] == binding and event["stage"] == "RECONCILE"
            and event["status"] == stage
            and event["decision"] == result["component_verdict"]
            and type(event["evidence_ids"]) is list
            and len(event["evidence_ids"]) == 3
            and len(set(event["evidence_ids"])) == 3
            and sorted(event["evidence_ids"]) == result["original_evidence_ids"])
    stages = {row["stage"]:row["state"] for row in view["stages"]}
    require(len(stages) == len(view["stages"]) and stages.get("RECONCILE") == stage)
    return {"classification":"E32_CORE_TERMINAL_API_READBACK_ONLY",
            "source_sha":result["source_sha"],"run_id":run["run_id"],
            "incident_id":run["incident_id"],"temporal_run_id":result["temporal_run_id"],
            "status":run["status"],"version":run["version"],
            "component_verdict":result["component_verdict"],
            "reconcile_stage":stage,"event_sequence":event["sequence"],
            "original_evidence_ids":result["original_evidence_ids"],
            "joined_receipt_sha256":result["joined_receipt_sha256"],
            "production_authorized":False,"learn_eligible":False}



def terminal_sql_readback(identity, result, api):
    """Read only the same private PostgreSQL instance; export allowlisted fields."""
    rid = result["run_id"]
    require(re.fullmatch(r"RUN-[A-F0-9]{16}", rid) is not None)
    postgres_id, = [row[1] for row in identity.containers if row[0]=="postgres"]
    sql = """
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '5s';
SELECT json_build_object(
 'read_only', current_setting('transaction_read_only'),
 'run', (SELECT row_to_json(r) FROM
     (SELECT run_id,incident_id,mode,scenario_id,status,version
      FROM aiops.runs WHERE run_id=:'rid') r),
 'events', (SELECT coalesce(json_agg(row_to_json(e) ORDER BY e.sequence),'[]'::json)
     FROM (SELECT sequence,stage,status,decision,evidence_ids,
                  payload->>'joined_receipt_sha256' AS joined_receipt_sha256,
                  payload->>'temporal_run_id' AS temporal_run_id,
                  payload->>'source_sha' AS source_sha
           FROM aiops.run_events
           WHERE run_id=:'rid' AND event_type='E32_OUTCOME_RECONCILED') e),
 'stages', (SELECT coalesce(json_agg(row_to_json(s)),'[]'::json)
     FROM (SELECT stage,state,attempt FROM aiops.run_stage_state
           WHERE run_id=:'rid' AND stage='RECONCILE') s)
);
ROLLBACK;
"""
    # Local socket in the already verified container. No password argument,
    # raw payload, extra port, container, or network access.
    proc = subprocess.run(
        ["docker","exec","-i",postgres_id,"psql","-X","-qAt",
         "-v","ON_ERROR_STOP=1","-v","rid="+rid,"-U","aiops","-d","aiops"],
        input=sql.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=15, check=True)
    require(0 < len(proc.stdout) <= 32768)
    data = json.loads(proc.stdout)
    require(data["read_only"]=="on")
    require(data["run"]=={"run_id":rid,"incident_id":result["incident_id"],
                         "mode":"DEMO","scenario_id":"CI-INGEST",
                         "status":result["status"],"version":result["final_version"]})
    event, = data["events"]
    require(event["sequence"]==api["event_sequence"]
            and event["stage"]=="RECONCILE"
            and event["status"]==api["reconcile_stage"]
            and event["decision"]==result["component_verdict"]
            and sorted(event["evidence_ids"])==result["original_evidence_ids"]
            and event["joined_receipt_sha256"]==result["joined_receipt_sha256"]
            and event["temporal_run_id"]==result["temporal_run_id"]
            and event["source_sha"]==result["source_sha"])
    require(data["stages"]==[{"stage":"RECONCILE","state":api["reconcile_stage"],"attempt":1}])
    return {"classification":"E32_POSTGRES_TERMINAL_READBACK_ONLY",
            "source_sha":result["source_sha"],"producer_run":identity.producer_run,
            "receiver_daemon":identity.daemon_id,"bom_sha256":identity.bom_sha256,
            "postgres_container_id":postgres_id,"run":data["run"],"event":event,
            "stage":data["stages"][0],"transaction_read_only":True,
            "matches_core_api":True,"production_authorized":False,"learn_eligible":False}



def terminal_temporal_readback(identity, ref, result, driver):
    """Read the exact completed execution in the signed LAB, never submit/replay."""
    history = driver["temporal_history"]
    rid, pin = result["run_id"], result["temporal_run_id"]
    require(history["workflow_id"]==rid and history["temporal_run_id"]==pin
            and driver["source_sha"]==result["source_sha"]==identity.source_sha
            and driver["incident_id"]==result["incident_id"])
    code = """
import asyncio,json,sys
from pathlib import Path
from temporalio.client import Client
from dependency_cache_temporal_readback import verify_execution,temporal_history_proof
from dependency_component_archive import digest,require
from worker.v3_autonomous_contract import match

async def main():
    raw=sys.stdin.buffer.read(32769)
    require(0<len(raw)<=32768,"bounded pins")
    p=json.loads(raw)
    rid,pin=p["run_id"],p["temporal_run_id"]
    require(match(rid,r"RUN-[A-F0-9]{16}")
            and match(pin,r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
            and Path("/lab/source-sha").read_text().strip()==p["source_sha"],"foreign pins")
    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)
    handle=client.get_workflow_handle(rid,run_id=pin)
    history=await asyncio.wait_for(handle.fetch_history(),timeout=10)
    verify_execution(history,rid,pin)
    action=await asyncio.wait_for(handle.result(follow_runs=False),timeout=10)
    require(digest(action)==p["action_sha256"],"foreign action")
    proof={**temporal_history_proof(rid,action,history),"temporal_run_id":pin}
    require(proof==p["history"],"changed native history")
    rows=[]
    for event in history.events:
        enum=event.DESCRIPTOR.fields_by_name["event_type"].enum_type
        rows.append({"event_id":event.event_id,
                     "event_type":enum.values_by_number[event.event_type].name,
                     "event_time_utc":event.event_time.ToJsonString()})
    require(len(rows)==proof["history_event_count"],"history size")
    print(json.dumps({"history":proof,"events":rows},sort_keys=True))

asyncio.run(main())
"""
    pins={"run_id":rid,"temporal_run_id":pin,"source_sha":identity.source_sha,
          "action_sha256":driver["action_sha256"],"history":history}
    cmd=["docker","run","--rm","-i","--network",NETWORK,"--pull","never",
         "--user","1000:1000","--read-only","--cap-drop","ALL",
         "--security-opt","no-new-privileges","--entrypoint","python",ref,"-B","-c",code]
    proc=subprocess.run(cmd,input=json.dumps(pins).encode(),stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,timeout=40,check=True)
    require(0<len(proc.stdout)<=65536)
    data=json.loads(proc.stdout)
    require(data["history"]==history and len(data["events"])==history["history_event_count"]
            and [e["event_id"] for e in data["events"]]==sorted({e["event_id"] for e in data["events"]})
            and all(set(e)=={"event_id","event_type","event_time_utc"} for e in data["events"]))
    return {"classification":"E32_TEMPORAL_NATIVE_EVENT_METADATA_READBACK_ONLY",
            "source_sha":identity.source_sha,"producer_run":identity.producer_run,
            "receiver_daemon":identity.daemon_id,"bom_sha256":identity.bom_sha256,
            "incident_id":result["incident_id"],"run_id":rid,"temporal_run_id":pin,
            "history":history,"events":data["events"],"raw_payload_exported":False,
            "native_ui_capture":False,"production_authorized":False,"learn_eligible":False}



def capture_temporal_ui(identity, bom, sealed, temporal_proof, private):
    """Optional LAB-only capture with the signed UI/browser, no host port."""
    import base64
    import hashlib
    name = "e32-temporal-ui-" + temporal_proof["run_id"][4:].lower()
    require(re.fullmatch(r"e32-temporal-ui-[a-f0-9]{16}",name) is not None)
    refs={}
    for role in ("temporal-ui","enterprise-browser"):
        ref=bom["images"][role]["reference"]
        require(re.fullmatch(r"[^\s]+@sha256:[a-f0-9]{64}",ref) is not None)
        image,=json.loads(docker("image","inspect",ref))
        require(image["Id"]==sealed[role]["engine_image_id"] and ref in image["RepoDigests"])
        refs[role]=ref
    require(not docker("ps","-aq","--filter","name=^/"+name+"$").strip())
    ui_id=docker("run","-d","--name",name,"--network",NETWORK,"--pull","never",
                 "--cap-drop","ALL","--security-opt","no-new-privileges",
                 "-e","TEMPORAL_ADDRESS=temporal:7233","-e","TEMPORAL_UI_PORT=8080",
                 "-e","TEMPORAL_DISABLE_WRITE_ACTIONS=true",refs["temporal-ui"]).strip()
    require(re.fullmatch(r"[a-f0-9]{64}",ui_id) is not None)
    code = """
import base64,http.client,json,re,sys,time
phase_name="BROWSER_IMPORT"
def bounded_error(_kind,_exc,_trace):
    print("E32_UI_PHASE="+phase_name,file=sys.stderr)
sys.excepthook=bounded_error
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from dependency_component_archive import require

phase_name="BROWSER_INPUT"
p=json.loads(sys.stdin.buffer.read(65537))
require(Path("/lab/source-sha").read_text().strip()==p["source_sha"],"foreign browser")
wid,rid=p["run_id"],p["temporal_run_id"]
host=p["ui_host"]
require(re.fullmatch(r"e32-temporal-ui-[a-f0-9]{16}",host) is not None
        and re.fullmatch(r"RUN-[A-F0-9]{16}",wid) is not None
        and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",rid) is not None,"foreign pins")
origin="http://"+host+":8080"
prefix="/api/v1/namespaces/default/workflows/"+wid
def get(path):
    c=http.client.HTTPConnection(host,8080,timeout=5)
    try:
        c.request("GET",path)
        resp=c.getresponse()
        raw=resp.read(8388609)
        require(resp.status==200 and len(raw)<=8388608,"UI readback")
        return json.loads(raw)
    finally:
        c.close()
def norm(t):
    return re.sub(r"[^a-z0-9]","",t.lower()).removeprefix("eventtype")
def verify():
    global phase_name
    phase_name="UI_WORKFLOW_READ"
    info=get(prefix)["workflowExecutionInfo"]
    require(info["execution"]=={"workflowId":wid,"runId":rid}
            and info["type"]["name"]=="DependencyAutonomousRecoveryWorkflow"
            and info["status"] in ("WORKFLOW_EXECUTION_STATUS_COMPLETED","Completed"),"foreign workflow")
    phase_name="UI_HISTORY_READ"
    try:
        data=get(prefix+"/history?execution.runId="+rid)
    except ValueError:
        data=get(prefix+"/executions/"+rid+"/history")
    rows=[(int(e["eventId"]),norm(e["eventType"])) for e in data["history"]["events"]]
    require(not data.get("nextPageToken") and rows==[(e["event_id"],norm(e["event_type"])) for e in p["events"]],"history differs")
for attempt in range(25):
    try:
        verify()
        break
    except (OSError,ValueError,KeyError):
        if attempt==24: raise
        time.sleep(2)
blocked=[]
writes=[]
phase_name="BROWSER_START"
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    try:
        ctx=browser.new_context(viewport={"width":1920,"height":1080},device_scale_factor=1,
                                locale="en-US",timezone_id="UTC",service_workers="block",accept_downloads=False)
        def fence(route):
            q=route.request
            u=urlsplit(q.url)
            local=(u.scheme,u.netloc)==("http",host+":8080")
            if local and q.method in ("GET","HEAD"):
                route.continue_()
            else:
                blocked.append(q.method)
                if local: writes.append(q.method)
                route.abort()
        ctx.route("**/*",fence)
        ctx.route_web_socket("**/*",lambda ws:ws.close())
        page=ctx.new_page()
        path="/namespaces/default/workflows/"+wid+"/"+rid+"/history"
        phase_name="BROWSER_NAVIGATE"
        response=page.goto(origin+path,wait_until="domcontentloaded",timeout=30000)
        require(response is not None and response.ok and urlsplit(page.url).path==path,"wrong page")
        # Use Playwright's visible text locators, not an inline JS predicate.
        # The API read before and after the screenshot still pins every event.
        phase_name="BROWSER_WORKFLOW_VISIBLE"
        page.get_by_text(wid,exact=True).filter(visible=True).first.wait_for(state="visible",timeout=30000)
        # Upstream renders the execution status as a badge, separately from
        # the history presentation. The native API check above pins the final
        # event independently of the timeline's human-readable labels.
        phase_name="BROWSER_COMPLETION_VISIBLE"
        completed=page.get_by_test_id("execution-status").filter(
            has_text=re.compile(r"^\\s*Completed\\s*$",re.I),visible=True)
        completed.first.wait_for(state="visible",timeout=20000)
        phase_name="BROWSER_HISTORY_VISIBLE"
        page.get_by_test_id("event-summary-table").filter(visible=True).first.wait_for(
            state="visible",timeout=20000)
        require(urlsplit(page.url).path==path,"workflow path changed")
        phase_name="SCREENSHOT"
        png=page.screenshot(animations="disabled")
        require(not writes,"local write attempted")
    finally:
        browser.close()
verify()
phase_name="BROWSER_REPLY"
print(json.dumps({"png":base64.b64encode(png).decode(),"blocked":len(blocked),"writes":len(writes)}))
"""
    try:
        row=inspect_one(ui_id)
        require(row["Image"]==sealed["temporal-ui"]["engine_image_id"]
                and set(row["NetworkSettings"]["Networks"])=={NETWORK}
                and not row["HostConfig"]["PortBindings"] and not row["HostConfig"]["Privileged"]
                and "TEMPORAL_DISABLE_WRITE_ACTIONS=true" in row["Config"]["Env"])
        pins={**temporal_proof,"ui_host":name}
        cmd=["docker","run","--rm","-i","--network",NETWORK,"--pull","never",
             "--user","1000:1000","--read-only","--cap-drop","ALL",
             "--security-opt","no-new-privileges","--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777",
             "--shm-size","256m","-e","HOME=/tmp","--entrypoint","python",refs["enterprise-browser"],"-B","-c",code]
        try:
            proc=subprocess.run(cmd,input=json.dumps(pins).encode(),stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,timeout=150,check=False)
        except subprocess.TimeoutExpired:
            raise CaptureFailure("PROCESS_TIMEOUT") from None
        if proc.returncode != 0:
            raise CaptureFailure(decode_phase(proc.stderr))
        require(0<len(proc.stdout)<=8_388_608)
        data=json.loads(proc.stdout)
        png=base64.b64decode(data["png"],validate=True)
        require(png[:8]==bytes.fromhex("89504e470d0a1a0a") and
                int.from_bytes(png[16:20],"big")==1920 and int.from_bytes(png[20:24],"big")==1080
                and data["writes"]==0)
        require(inspect_one(ui_id)["State"]["Running"] is True)
        with (private/"temporal-history.png").open("xb") as stream:
            stream.write(png)
        return {"classification":"E32_NATIVE_TEMPORAL_UI_CAPTURE_ONLY","result":"PASS",
                "source_sha":identity.source_sha,"run_id":pins["run_id"],"temporal_run_id":pins["temporal_run_id"],
                "history_sha256":pins["history"]["history_sha256"],"capture_sha256":hashlib.sha256(png).hexdigest(),
                "viewport":[1920,1080],"ui_image":refs["temporal-ui"],"browser_image":refs["enterprise-browser"],
                "same_origin_write_attempts":0,"forwarded_nonread_requests":0,
                "blocked_background_requests":data["blocked"],"execution_status_badge":"Completed",
                "history_table_visible":True,"production_authorized":False}
    finally:
        subprocess.run(["docker","rm","-f",ui_id],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30,check=True)


def read_core_view(identity, rid):
    require(re.fullmatch(r"RUN-[A-F0-9]{16}",rid) is not None)
    core_id, = [row[1] for row in identity.containers if row[0]=="core"]
    # Fixed loopback on the already running exact Core image. No new container,
    # credentials in arguments, direct SQL, or publication of the raw response.
    script = ("import sys,urllib.request; "
              "r=urllib.request.urlopen('http://127.0.0.1:810/api/runs/'+sys.argv[1],timeout=10); "
              "sys.stdout.buffer.write(r.read(1048577))")
    raw = docker("exec",core_id,"python","-B","-c",script,rid)
    require(0 < len(raw.encode()) <= 1048576)
    return json.loads(raw)


def bounded_failure_readback(view, rid, incident):
    """Report only allow-listed terminal metadata; absence is not proof of rollback."""
    row=view["run"]
    require(row["run_id"]==rid and row["incident_id"]==incident
            and row["mode"]=="DEMO" and row["scenario_id"]=="CI-INGEST")
    allowed={"CREATED","WAITING","RUNNING","BLOCKED","RESOLVED","FAILED","READY","IN_PROGRESS"}
    require(row["status"] in allowed and type(row["version"]) is int and row["version"]>=0)
    events=[e for e in view["events"] if e["event_type"]=="E32_OUTCOME_RECONCILED"]
    require(len(events)<=1)
    if events:
        event=events[0]
        require(event["stage"]=="RECONCILE" and event["status"] in ("PASS","BLOCKED")
                and event["decision"] in ("RECOVERED","NOT_RECOVERED")
                and type(event["sequence"]) is int and event["sequence"]>0)
        return {"result":"OBSERVED","core_status":row["status"],"version":row["version"],
                "reconciled_events":1,"reconcile_stage":event["status"],"decision":event["decision"]}
    return {"result":"OBSERVED","core_status":row["status"],"version":row["version"],
            "reconciled_events":0}


def run(root, private, *, profile="legacy17"):
    global _ON_FAILURE_READBACK
    _ON_FAILURE_READBACK = None
    expected=os.environ["E32_SIGNED_EXPECTED_VERDICT"]
    require(expected in ("RECOVERED","NOT_RECOVERED"))
    source=os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"]
    producer=int(os.environ["E32_SIGNED_EXPECTED_PRODUCER_RUN"])
    require(os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
            and root==Path("/tmp/aiops-v3-rootless-ci")
            and os.environ.get("V3_ROOT")==str(root)
            and os.getuid()!=0
            and os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and docker("info","--format","{{.DockerRootDir}}").strip()==str(root/"docker-data")
            and "name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and private.parent==root and private.resolve()==private
            and private.name.startswith("e32-action-private.")
            and private.stat().st_uid==os.getuid() and private.stat().st_mode & 0o777==0o700)
    require(profile in ("legacy17", "full24"))
    phase("claim_and_signed_context")
    claim=read(root/"e32-action-claimed/tuple.json")
    if profile == "full24":
        from e32_full_reconcile_context import load_full_context
        from e32_named_release_context import selected,pins_name
        pins = Path(__file__).resolve().parents[3]/".github/lab-pins"/(
            pins_name() if selected() else "full-enterprise-b812ad4b-capture-fix.json")
        cold, sealed, bom = load_full_context(root, private, pins, claim,
                                             source=source, producer=producer, expected=expected)
    else:
        cold=read(root/"receiver-proof/receipt.json")
        sealed=read(root/"receiver-proof/cold-images.json")
        require(claim["source_sha"]==source and claim["producer_run"]==producer
                and claim["receiver_daemon"]==cold["receiver_daemon"]
                and claim["expected_verdict"]==expected
                and claim["production_authorized"] is False)
        bom=read(root/"receiver-inbox/bundle/enterprise-console-bom.json")
    ref=bom["images"]["enterprise-owner"]["reference"]
    require(re.fullmatch(r"[^\s]+@sha256:[a-f0-9]{64}",ref) is not None
            and bom["source_sha"]==source and bom["production_authorized"] is False)
    phase("live_runtime_identity")
    before=observe(cold,sealed,source,producer,profile=profile)
    phase("owner_artifact_identity")
    owner_container=inspect_one("dependency-target")
    require(owner_container["Image"]==sealed["enterprise-owner"]["engine_image_id"]
            and owner_container["State"]["Running"] is False
            and owner_container["State"]["ExitCode"]==0
            and any(m["Type"]=="volume" and m["Name"]==VOLUME
                    and m["Destination"]=="/state" for m in owner_container["Mounts"]))
    phase("owner_driver_receipts")
    ready,owner,driver=(read(private/name) for name in ("ready.json","owner.json","driver.json"))
    rid,incident=ready["run_id"],ready["incident_id"]
    pin=driver["temporal_history"]["temporal_run_id"]
    require(owner.get("recipe_expected_verdict")==expected
            and ready["source_sha"]==owner["source_sha"]==driver["source_sha"]==source
            and owner["owner_handoff"]==ready and driver["run_id"]==rid
            and driver["incident_id"]==incident
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",pin) is not None)
    # This subprocess, unlike the action Owner, has the existing private Core DB
    # authority. No socket, action token, source mount or privileged mode.
    token=os.environ["V3_LAB_TOKEN"]
    password=os.environ["V3_DB_PASSWORD"]
    env=dict(os.environ, AIOPS_V3_E32_NATIVE_RECONCILE_JOB="1",
        V3_CLIENT_SOURCE_SHA=source,V3_E32_INSTALLATION_ID=before.daemon_id,
        V3_E32_EXPECTED_VERDICT=expected,
        V3_E32_RUN_ID=rid,V3_E32_INCIDENT_ID=incident,V3_E32_TEMPORAL_RUN_ID=pin,
        AIOPS_INTERNAL_TOKEN=token,DATABASE_URL=f"postgresql://aiops:{password}@postgres:5432/aiops")
    keys=("AIOPS_V3_E32_NATIVE_RECONCILE_JOB","V3_CLIENT_SOURCE_SHA",
        "V3_E32_INSTALLATION_ID","V3_E32_RUN_ID","V3_E32_INCIDENT_ID",
        "V3_E32_TEMPORAL_RUN_ID","V3_E32_EXPECTED_VERDICT","AIOPS_INTERNAL_TOKEN","V3_LAB_TOKEN","DATABASE_URL")
    require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
    cmd=["docker","run","--rm","-i","--network",NETWORK,"--pull","never",
        "--user","1000:1000","--read-only","--cap-drop","ALL",
        "--security-opt","no-new-privileges","--mount",
        f"type=volume,source={VOLUME},target=/state,readonly"]
    for key in keys:
        cmd.extend(["-e",key])
    cmd.extend(["--entrypoint","python",ref,"-B","/lab/qa/dependency_cache_native_job.py"])
    # Re-observe the actual runtime on this host after the private job acquires
    # receipts and before it receives permission to enter Core's writer.
    def failure_readback():
        require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
        status=bounded_failure_readback(read_core_view(before,rid),rid,incident)
        require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
        return status
    _ON_FAILURE_READBACK = failure_readback
    phase("private_writer_exchange")
    def confirm_runtime():
        global _WRITER_CONFIRMED
        phase("writer_host_confirmation")
        require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
        _WRITER_CONFIRMED = True
        phase("writer_reply_pending")
        return True
    output=exchange(cmd,json.dumps([owner,driver]).encode(),env=env,
                    confirm_runtime=confirm_runtime,timeout=120)
    require(0<len(output)<=65536)
    global _WRITER_REPLY_PARSED
    phase("writer_reply_contract")
    result=json.loads(output)
    require(result["run_id"]==rid and result["incident_id"]==incident
            and result["temporal_run_id"]==pin and result["source_sha"]==source
            and result["component_verdict"]==expected
            and result["status"]==("RESOLVED" if expected=="RECOVERED" else "BLOCKED")
            and result["production_authorized"] is False and result["learn_eligible"] is False)
    _WRITER_REPLY_PARSED = True
    phase("core_api_terminal_readback")
    proof = terminal_readback(result,read_core_view(before,rid))
    require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
    phase("postgres_terminal_readback")
    sql_proof = terminal_sql_readback(before,result,proof)
    require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
    with (private/"postgres-terminal-readback.json").open("x") as stream:
        json.dump(sql_proof,stream,sort_keys=True)
        stream.write("\n")
    phase("temporal_terminal_readback")
    temporal_proof = terminal_temporal_readback(before,ref,result,driver)
    require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
    with (private/"temporal-terminal-readback.json").open("x") as stream:
        json.dump(temporal_proof,stream,sort_keys=True)
        stream.write("\n")
    with (private/"core-terminal-readback.json").open("x") as stream:
        json.dump(proof,stream,sort_keys=True)
        stream.write("\n")
    if os.environ.get("E32_SIGNED_CAPTURE_TEMPORAL_UI")=="1":
        try:
            ui_proof=capture_temporal_ui(before,bom,sealed,temporal_proof,private)
        except Exception as exc:
            # A failed optional UI does not erase the already obtained receipts.
            # The shell must still fail the UI gate after exporting the receipts.
            ui_proof={"classification":"E32_NATIVE_TEMPORAL_UI_CAPTURE_ONLY","result":"FAIL",
                      "source_sha":source,"run_id":rid,"temporal_run_id":pin,
                      "error_type":type(exc).__name__,
                      "capture_phase":exc.phase if isinstance(exc,CaptureFailure) else "HOST_VALIDATION",
                      "production_authorized":False}
        require_same_runtime(before,observe(cold,sealed,source,producer,profile=profile))
        with (private/"temporal-ui-receipt.json").open("x") as stream:
            json.dump(ui_proof,stream,sort_keys=True)
            stream.write("\n")
    return result


if __name__=="__main__":
    try:
        require(len(sys.argv) == 3 or (len(sys.argv) == 4 and sys.argv[3] == "--full24"))
        profile = "full24" if len(sys.argv) == 4 else "legacy17"
        if profile == "full24":
            from e32_named_release_context import selected
            require(os.environ.get("GITHUB_REPOSITORY")=="alimtalbi-ata/aiops"
                    and (selected() or os.environ.get("GITHUB_REF_NAME")=="archive/v3-full-enterprise-retained-receiver-prep-20261208"))
        result=run(Path(sys.argv[1]),Path(sys.argv[2]),profile=profile)
    except Exception as exc:
        # Fixed stage, flags and a read-only observation, never raw content or errors.
        observed={"result":"UNAVAILABLE"}
        if _ON_FAILURE_READBACK is not None:
            try:
                observed=_ON_FAILURE_READBACK()
            except Exception:
                pass
        print(json.dumps({"classification":"E32_NATIVE_RECONCILIATION_DIAGNOSTIC_ONLY",
                          "stage":_PHASE,"error_type":type(exc).__name__,
                          "writer_confirmation_reached":_WRITER_CONFIRMED,
                          "writer_reply_contract_passed":_WRITER_REPLY_PARSED,
                          "core_failure_readback":observed,
                          "production_authorized":False},sort_keys=True),file=sys.stderr)
        raise SystemExit("E32_NATIVE_RECEIVER_RECONCILIATION_REJECTED") from None
    print(json.dumps(result,sort_keys=True))
