"""Private hosted LAB connection to the already installed E34 Core.

The boot controller owns the Docker receiver, PostgreSQL pin and live journals.
The child uses only the signed Core code and its own DATABASE_URL. A bounded
anonymous stdin/stdout conversation supplies live owner reads; no HTTP route,
archive input, credential export, source mount or remediation action is provided.
The optional closure uses only the packaged, locked-plan Core writer.
"""
import json
import os
import re
import selectors
import subprocess
import sys
import time
from pathlib import Path

from novashop_s3_closure_acquire import _acquire_live, read_temporal
from novashop_s3_admission import require
from shared.novashop_s3_contract import digest
from novashop_s3_verify import history_valid

_LIMIT=256*1024
_CHILD=r"""
import json,os,sys
sys.path.insert(0,'/app')
import psycopg
from core.v3_novashop_s3_installed_pg import (
    _InstalledPostgresPin,_check_database,_prepare_with_installed_peer)
from shared.novashop_s3_contract import digest,require
def recv():
    raw=sys.stdin.buffer.readline(256*1024+1)
    require(0<len(raw)<=256*1024 and raw.endswith(b'\n'))
    return json.loads(raw)
def send(value):
    print(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False),flush=True)
def ask(op):
    send({"op":op})
    reply=recv()
    require(type(reply) is dict and set(reply)=={"value"})
    return reply["value"]
cfg=recv()
require(type(cfg) is dict and set(cfg)=={"pin","run_id","incident_id","expected_oci_image","persist"})
require(type(cfg["persist"]) is bool)
pin=_InstalledPostgresPin(**cfg["pin"])
with psycopg.connect(os.environ["DATABASE_URL"],autocommit=True,connect_timeout=4,
        options="-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=3000") as conn:
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        require(_check_database(conn,pin))
        row=conn.execute("SELECT version FROM aiops.runs WHERE run_id=%s AND incident_id=%s AND status='CREATED'",
                         (cfg["run_id"],cfg["incident_id"])).fetchone()
        require(row is not None and type(row[0]) is int)
    plan=_prepare_with_installed_peer(conn,cfg["run_id"],row[0],pin=pin,
        read_owner=lambda:tuple(ask("owners")),expected_oci_image=cfg["expected_oci_image"],
        confirm_runtime=lambda:ask("runtime"))
    if not cfg["persist"]:
        send({"op":"result","value":plan})
    else:
        send({"op":"prepared","value":plan})
        reply=recv()
        require(type(reply) is dict and reply=={"value":digest(plan)})
        from core.v3_novashop_s3_installed_write import _record_installed_original
        from core.v3_novashop_s3_installed_terminal import _read_terminal
        with psycopg.connect(os.environ["DATABASE_URL"],autocommit=True,connect_timeout=4,
                options="-c default_transaction_read_only=off -c statement_timeout=5000 -c lock_timeout=3000") as writer:
            recorded=_record_installed_original(conn,writer,pin=pin,reviewed_plan=plan,
                read_owner=lambda:tuple(ask("owners")),expected_oci_image=cfg["expected_oci_image"],
                confirm_runtime=lambda:ask("runtime"))
        terminal=_read_terminal(conn,recorded,admit_database=lambda c:c is conn and _check_database(c,pin),
                                confirm_runtime=lambda:ask("runtime"))
        send({"op":"committed","value":{"recorded":recorded,"postgres_status":terminal["terminal_status"],
                                      "version":terminal["version"],"terminal":terminal}})
"""

def _send(pipe,value):
    raw=json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n"
    require(0<len(raw)<=_LIMIT)
    view=memoryview(raw)
    while view:
        written=pipe.write(view)
        require(type(written) is int and written>0)
        view=view[written:]
    pipe.flush()

def _receive(pipe,deadline):
    with selectors.DefaultSelector() as selector:
        selector.register(pipe,selectors.EVENT_READ)
        raw=bytearray()
        while True:
            remaining=deadline-time.monotonic()
            require(remaining>0 and bool(selector.select(remaining)))
            chunk=os.read(pipe.fileno(),min(4096,_LIMIT+1-len(raw)))
            require(bool(chunk))
            raw.extend(chunk)
            require(len(raw)<=_LIMIT)
            if b"\n" in raw:
                require(raw.endswith(b"\n") and raw.count(b"\n")==1)
                return json.loads(raw)

def _check_plan(plan, report, installation):
    pins={"original_evidence_sha256":"evidence_sha256","policy_sha256":"policy_sha256",
          "effect_sha256":"effect_sha256","temporal_history_sha256":"history_sha256","verify_sha256":"verify_sha256"}
    verdict=report["component_verdict"]
    require(type(plan) is dict and plan.get("classification")=="NOVASHOP_E34_SIGNED_CORE_READ_ONLY_PLAN"
            and plan.get("run_id")==report["run_id"] and plan.get("incident_id")==report["incident_id"]
            and plan.get("installation_sha256")==installation
            and all(plan.get(k)==report[v] for k,v in pins.items())
            and verdict in ("RECOVERED","NOT_RECOVERED") and plan.get("component_verdict")==verdict
            and plan.get("proposed_transitions")==["RUNNING","RESOLVED" if verdict=="RECOVERED" else "BLOCKED"]
            and type(plan.get("expected_version")) is int and 1<=plan["expected_version"]<2**31-2
            and all(plan.get(k) is True for k in ("requires_live_installation_binding","requires_atomic_version_check"))
            and all(plan.get(k) is False for k in ("provider_attested","core_write_performed","action_authorized",
                                                  "learn_eligible","production_authorized")))


def _prepare_signed_original(witness, *, persist=False, **trusted):
    """Acquire one plan after Verify; write only in the explicit terminal LAB mode.
    The witness and journal objects must originate in the same live receiver.
    """
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.getenv("NOVASHOP_E34_SIGNED_READ")=="1")
    require(type(persist) is bool and (not persist or
            (os.getenv("NOVASHOP_E34_SIGNED_PERSIST")=="1"
             and os.getenv("GITHUB_REF_NAME")=="archive/v3-novashop-e34-signed-terminal-commit-20261213")))
    release=Path(__file__).resolve().parents[1]/"kit/release-lab"
    if str(release) not in sys.path:sys.path.insert(0,str(release))
    from novashop_e34_signed_boot import _SignedBootWitness
    require(type(witness) is _SignedBootWitness and witness._e34_ports is not None)
    acquisition=_acquire_live(**trusted)
    report=acquisition.report
    boot_pin=witness.database_pin()
    def runtime():
        return digest({"boot":witness.confirm(),"effect_runtime":acquisition.confirm_runtime()})
    initial=runtime()
    pin={**boot_pin,"installation_sha256":initial}
    cid=witness._boot["members"]["core"]["container"]
    require(re.fullmatch(r"[a-f0-9]{64}",cid))
    rid=report["run_id"]
    def owners():
        original,policy,effect,history,verify=acquisition.read_owner()
        require(digest(original["evidence"])==report["evidence_sha256"])
        current=read_temporal(trusted["worker"],rid)
        history_valid(current,rid,effect)
        require(digest(current)==digest(history))
        return policy,effect,current,verify
    cfg={"pin":pin,"run_id":rid,"incident_id":report["incident_id"],
         "expected_oci_image":trusted["installation"].pin,"persist":persist}
    deadline=time.monotonic()+(480 if persist else 240)
    command=["docker","exec","-i"]
    if persist:
        command+=["-e","NOVASHOP_E34_SIGNED_WRITE=1","-e","GITHUB_ACTIONS=true",
                  "-e","RUNNER_ENVIRONMENT=github-hosted"]
    command += [cid,"python","-I","-B","-c",_CHILD]
    with subprocess.Popen(command,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          bufsize=0) as child:
        try:
            _send(child.stdin,cfg)
            counts={"runtime":0,"owners":0}
            prepared=None
            while True:
                msg=_receive(child.stdout,deadline)
                require(type(msg) is dict)
                op=msg.get("op")
                if op=="prepared":
                    require(persist and prepared is None and set(msg)=={"op","value"}
                            and counts=={"runtime":2,"owners":2})
                    prepared=msg["value"]
                    _check_plan(prepared,report,initial)
                    require(runtime()==initial)
                    _send(child.stdin,{"value":digest(prepared)})
                    continue
                if op=="committed":
                    require(persist and prepared is not None and set(msg)=={"op","value"}
                            and counts=={"runtime":9,"owners":6})
                    received=msg["value"]; rec=received["recorded"]
                    require(type(received) is dict and set(received)=={"recorded","postgres_status","version","terminal"}
                            and rec["classification"]=="NOVASHOP_E34_PRIVATE_CLOSURE_RECORDED"
                            and all(rec[k]==prepared[k] for k in ("run_id","incident_id","installation_sha256",
                                "original_evidence_sha256","policy_sha256","effect_sha256","temporal_history_sha256","verify_sha256",
                                "expected_version","proposed_transitions"))
                            and rec["core_write_performed"] is True and rec["idempotent"] is False
                            and rec["action_authorized"] is False and rec["production_authorized"] is False
                            and received["version"]==rec["final_version"]==prepared["expected_version"]+2
                            and rec["terminal_status"]==received["postgres_status"]==prepared["proposed_transitions"][-1])
                    terminal=received["terminal"]
                    require(terminal["classification"]=="NOVASHOP_E34_TERMINAL_READBACK_ONLY" and terminal["result"]=="PASS"
                            and all(terminal[k]==rec[k] for k in ("run_id","incident_id","installation_sha256","terminal_status"))
                            and terminal["version"]==rec["final_version"]
                            and terminal["terminal_event_sha256"]==digest({k:v for k,v in rec.items() if k!="idempotent"})
                            and all(terminal[k] is False for k in ("readback_write_performed","action_authorized","production_authorized")))
                    child.stdin.close()
                    require(child.wait(timeout=10)==0 and runtime()==initial)
                    return {"classification":"NOVASHOP_E34_SIGNED_TERMINAL_BRIDGE","acquisition":report,
                            "plan":prepared,"readback":received,"core_write_performed":True,
                            "action_authorized":False,"production_authorized":False}
                if op=="result":
                    require(not persist and set(msg)=={"op","value"} and counts=={"runtime":2,"owners":2})
                    plan=msg["value"]
                    _check_plan(plan, report, initial)
                    child.stdin.close()
                    require(child.wait(timeout=10)==0 and runtime()==initial)
                    return {"classification":"NOVASHOP_E34_SIGNED_READ_BRIDGE","acquisition":report,
                            "plan":plan,"core_write_performed":False,"production_authorized":False}
                require(set(msg)=={"op"} and op in counts and counts[op]<((9 if op=="runtime" else 6) if persist and prepared is not None else 2))
                counts[op]+=1
                value=runtime() if op=="runtime" else owners()
                _send(child.stdin,{"value":value})
        finally:
            if child.poll() is None:
                child.kill();child.wait(timeout=10)
