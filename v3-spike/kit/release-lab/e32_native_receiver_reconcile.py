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

PROJECT = "v3-e32-signed-action"
NETWORK = PROJECT + "_backend"
VOLUME = PROJECT + "-owner-state"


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


def observe(cold, sealed, source, producer):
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
        source_sha=source,producer_run=producer)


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


def run(root, private):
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
    cold=read(root/"receiver-proof/receipt.json")
    sealed=read(root/"receiver-proof/cold-images.json")
    claim=read(root/"e32-action-claimed/tuple.json")
    require(claim["source_sha"]==source and claim["producer_run"]==producer
            and claim["receiver_daemon"]==cold["receiver_daemon"]
            and claim["expected_verdict"]==expected
            and claim["production_authorized"] is False)
    bom=read(root/"receiver-inbox/bundle/enterprise-console-bom.json")
    ref=bom["images"]["enterprise-owner"]["reference"]
    require(re.fullmatch(r"[^\s]+@sha256:[a-f0-9]{64}",ref) is not None
            and bom["source_sha"]==source and bom["production_authorized"] is False)
    before=observe(cold,sealed,source,producer)
    owner_container=inspect_one("dependency-target")
    require(owner_container["Image"]==sealed["enterprise-owner"]["engine_image_id"]
            and owner_container["State"]["Running"] is False
            and owner_container["State"]["ExitCode"]==0
            and any(m["Type"]=="volume" and m["Name"]==VOLUME
                    and m["Destination"]=="/state" for m in owner_container["Mounts"]))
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
    require_same_runtime(before,observe(cold,sealed,source,producer))
    cmd=["docker","run","--rm","-i","--network",NETWORK,"--pull","never",
        "--user","1000:1000","--read-only","--cap-drop","ALL",
        "--security-opt","no-new-privileges","--mount",
        f"type=volume,source={VOLUME},target=/state,readonly"]
    for key in keys:
        cmd.extend(["-e",key])
    cmd.extend(["--entrypoint","python",ref,"-B","/lab/qa/dependency_cache_native_job.py"])
    # Re-observe the actual runtime on this host after the private job acquires
    # receipts and before it receives permission to enter Core's writer.
    def confirm_runtime():
        require_same_runtime(before,observe(cold,sealed,source,producer))
        return True
    output=exchange(cmd,json.dumps([owner,driver]).encode(),env=env,
                    confirm_runtime=confirm_runtime,timeout=120)
    require(0<len(output)<=65536)
    result=json.loads(output)
    require(result["run_id"]==rid and result["incident_id"]==incident
            and result["temporal_run_id"]==pin and result["source_sha"]==source
            and result["component_verdict"]==expected
            and result["status"]==("RESOLVED" if expected=="RECOVERED" else "BLOCKED")
            and result["production_authorized"] is False and result["learn_eligible"] is False)
    proof = terminal_readback(result,read_core_view(before,rid))
    require_same_runtime(before,observe(cold,sealed,source,producer))
    sql_proof = terminal_sql_readback(before,result,proof)
    require_same_runtime(before,observe(cold,sealed,source,producer))
    with (private/"postgres-terminal-readback.json").open("x") as stream:
        json.dump(sql_proof,stream,sort_keys=True)
        stream.write("\n")
    temporal_proof = terminal_temporal_readback(before,ref,result,driver)
    require_same_runtime(before,observe(cold,sealed,source,producer))
    with (private/"temporal-terminal-readback.json").open("x") as stream:
        json.dump(temporal_proof,stream,sort_keys=True)
        stream.write("\n")
    with (private/"core-terminal-readback.json").open("x") as stream:
        json.dump(proof,stream,sort_keys=True)
        stream.write("\n")
    return result


if __name__=="__main__":
    try:
        require(len(sys.argv)==3)
        result=run(Path(sys.argv[1]),Path(sys.argv[2]))
    except Exception:
        raise SystemExit("E32_NATIVE_RECEIVER_RECONCILIATION_REJECTED") from None
    print(json.dumps(result,sort_keys=True))
