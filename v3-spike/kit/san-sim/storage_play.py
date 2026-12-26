"""Run one selected LAB storage scenario on the already installed Demo only.

Called by the authenticated addonctl play command. No Enterprise calls,
no Docker lifecycle/volume changes (except ephemeral observer), no retries.
"""
import argparse
import base64
import hashlib
import json
import re
import secrets
import subprocess
from pathlib import Path

from multivendor_catalog import catalog

ROOT = Path(__file__).resolve().parent
COMPOSE = ["docker", "compose", "-p", "aiops-demo-lab",
           "-f", "compose.yml", "-f", "compose.mock.yml",
           "-f", "compose.observer.yml", "-f", "compose.offline.yml"]
CATCHUP = {"replication-link", "replication-lag", "snapshot-copy-lag"}
CONTROLLER = """
import {readFileSync} from 'node:fs';
console.error('controller_stage=entered');
const [run,operation,revision,profile,scenario]=process.argv.slice(2);
if(!/^RUN-[A-F0-9]{16}$/.test(run))throw Error('invalid run');
const create=operation==='create';
if(!create&&!['fault','restore','converge'].includes(operation))throw Error('invalid operation');
let key;
try { key=readFileSync('/run/secrets/sim_controller','utf8').trim(); }
catch { throw Error('controller_stage=secret_read'); }
if(!/^[a-f0-9]{64}$/.test(key))throw Error('invalid controller secret');
console.error('controller_stage=authenticated');
let response;
try { response=await fetch('http://127.0.0.1:8080/v1/runs/'+run+(create?'':'/'+operation),{
 method:create?'PUT':'POST', redirect:'error', signal:AbortSignal.timeout(3000),
 headers:{authorization:'Bearer '+key,'content-type':'application/json'},
 body:JSON.stringify(create?{profile,scenario}:{revision:Number(revision)})
}); } catch { throw Error('controller_stage=fetch'); }
console.error('controller_stage=response');
if(response.status!==(create?201:200))throw Error('controller rejected operation status='+response.status);
console.log(JSON.stringify(await response.json()));
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def execute(arguments, runner, *, script=None):
    result = runner(COMPOSE + arguments, cwd=ROOT, check=True,
                    capture_output=True, text=True, timeout=60, input=script)
    require(len(result.stdout) <= 262144, "oversized Demo response")
    return json.loads(result.stdout)


def view_identity(doc, run, row, phase, revision, instance=None):
    require(isinstance(doc, dict) and doc.get("run_id") == run
            and doc.get("profile") == row["profile"]
            and doc.get("scenario") == row["simulator_scenario"]
            and doc.get("phase") == phase and type(doc.get("revision")) is int and doc["revision"] == revision
            and isinstance(doc.get("simulator_instance"), str)
            and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", doc["simulator_instance"])
            and (instance is None or instance == doc["simulator_instance"])
            and doc.get("simulated") is True
            and doc.get("physical_io_verified") is False
            and doc.get("production_authorized") is False, "controller identity mismatch")
    return doc["simulator_instance"]


def observe(row, run, instance, revision, runner):
    doc = execute(["--profile", "collect", "run", "--rm", "--no-deps", "-T", "--pull", "never",
                   "storage-observer", row["profile"], run, instance,
                   str(revision), "--prepare-evidence"], runner)
    require(doc.get("result") == "STORAGE_EVIDENCE_DRAFT_ONLY"
            and all(doc.get(k) is False for k in ("submitted", "core_written",
                    "evidence_written", "action_authorized", "physical_io_verified",
                    "production_authorized")), "invalid observation authority")
    request = doc["evidence_request"]
    payload, provenance = request["payload"], request["provenance"]
    identity = {"sim_run_id": run, "simulator_instance": instance,
                "revision": revision, "profile": row["profile"]}
    require(all(payload.get(k) == provenance.get(k) == v for k,v in identity.items())
            and request.get("external_id") == f"{run}:{instance}:{revision}"
            and type(payload.get("revision")) is int and type(provenance.get("revision")) is int
            and request.get("source") == "aiops-storage-sim-lab/v1"
            and payload.get("schema") == "aiops-storage-evidence-draft/v1"
            and provenance.get("source_contract") == "aiops-storage-mock/v1"
            and provenance.get("synthetic") is True and provenance.get("scope") == "LAB"
            and "run_id" not in provenance and payload.get("scenario") == row["simulator_scenario"],
            "foreign observation identity")
    encoded = payload.get("source_packet_base64")
    require(isinstance(encoded, str) and 0 < len(encoded) <= 87384,
            "missing or oversized source packet")
    raw = base64.b64decode(encoded, validate=True)
    require(0 < len(raw) <= 65536, "invalid source packet")
    digest = hashlib.sha256(raw).hexdigest()
    packet = json.loads(raw)
    require(digest == payload.get("input_sha256") == provenance.get("input_sha256")
            and packet.get("run_id") == run and packet.get("profile") == row["profile"]
            and packet.get("scenario") == row["simulator_scenario"]
            and packet.get("simulator_instance") == instance and packet.get("revision") == revision
            and packet.get("api_version") == "aiops-storage-mock/v1" and packet.get("resource") == "bundle"
            and packet.get("vendor_api_compatible") is False
            and packet.get("simulated") is True and packet.get("physical_io_verified") is False
            and packet.get("production_authorized") is False, "invalid observation bytes")
    return doc


def check_symptom(row, phase, draft):
    """Check selected symptom separately from the controller phase label."""
    sig = draft["evidence_request"]["payload"]["signals"]
    scenario = row["simulator_scenario"]
    is_nas = row["family"] == "nas"
    rpo = "replication_within_rpo" if is_nas else "target_within_rpo"
    healthy = phase in ("BASELINE", "RESTORED")
    if phase == "CATCHING_UP":
        require(sig[rpo] is False and sig["replication_link_up"] is True,
                "premature recovery claim")
        return
    if scenario == "capacity":
        good = sig["pool_free_bytes"] >= sig["pool_min_free_bytes"]
    elif scenario == "path-loss":
        good = sig["active_paths"] == 2
        require(good or sig["active_paths"] == 1, "unexpected path count")
    elif scenario in ("nfs-unavailable", "smb-unavailable"):
        good = sig[scenario[:3] + "_available"]
    elif scenario == "quota-exhaustion":
        good = sig["quota_free_bytes"] > 0
    elif scenario == "snapshot-failure":
        good = sig["snapshot_job_state"] == "READY"
    elif scenario in CATCHUP:
        good = sig[rpo]
        if scenario == "replication-link":
            require(sig["replication_link_up"] is healthy, "unexpected link state")
    else:
        raise ValueError("unrecognized symptom")
    require(good is healthy, "observed symptom does not match phase")


class PlayInterrupted(RuntimeError):
    def __init__(self, receipt, cause):
        super().__init__(f"Demo scenario interrupted: {receipt['sim_run_id']}; inspect before retry ({cause})")
        self.receipt = receipt


def play(scenario_id, *, stop_at_fault=False, runner=subprocess.run, run_id=None):
    require(type(stop_at_fault) is bool, "invalid scenario mode")
    rows = [r for r in catalog()["scenarios"] if r["id"] == scenario_id]
    require(len(rows) == 1, "unknown scenario")
    row = rows[0]
    run = run_id or "RUN-" + secrets.token_hex(8).upper()
    require(isinstance(run, str) and re.fullmatch(r"RUN-[A-F0-9]{16}", run), "invalid run")
    phases = []
    instance = None
    current_operation = "not_started"
    def step(operation, phase, revision):
        nonlocal instance, current_operation
        current_operation = operation
        # Send the controller via stdin. Only bounded identifiers enter argv.
        doc = execute(["exec", "-T", "san-sim", "node", "--input-type=module", "-",
                       run, operation, str(revision - 1), row["profile"],
                       row["simulator_scenario"]], runner, script=CONTROLLER)
        instance = view_identity(doc, run, row, phase, revision, instance)
        draft = observe(row, run, instance, revision, runner)
        check_symptom(row, phase, draft)
        phases.append({"phase": phase, "revision": revision, "draft": draft})
    def receipt(complete):
        return {"schema": "aiops.demo.storage-play-receipt.v1",
                "classification": "SYNTHETIC_LAB_OBSERVATIONS",
                "scenario_id": scenario_id, "simulator_scenario": row["simulator_scenario"],
                "sim_run_id": run, "simulator_instance": instance, "phases": phases,
                "complete": complete,
                "last_observed_phase": phases[-1]["phase"] if phases else None,
                "final_phase": phases[-1]["phase"] if complete else None,
                "enterprise_ingested": False, "canonical_incident_admitted": False,
                "physical_io_verified": False, "production_authorized": False}
    try:
        step("create", "BASELINE", 1)
        step("fault", "DEGRADED", 2)
        if not stop_at_fault:
            catching_up = row["simulator_scenario"] in CATCHUP
            step("restore", "CATCHING_UP" if catching_up else "RESTORED", 3)
            if catching_up:
                step("converge", "RESTORED", 4)
    except Exception as exc:
        # Never retry/restore after an ambiguous command or receipt failure.
        # Only expose bounded operation/exit metadata; never leak subprocess stderr,
        # command arguments, or secret-bearing controller responses into CI logs.
        cause = type(exc).__name__
        if isinstance(exc, subprocess.CalledProcessError):
            cause += f"(exit={exc.returncode})"
            # The bundled controller emits a fixed status marker; never relay raw stderr.
            match = re.search(r"controller rejected operation status=(\d{3})", exc.stderr or "")
            if match:
                cause += f"(http={match.group(1)})"
            stage = re.findall(r"controller_stage=(entered|authenticated|response|secret_read|fetch)", exc.stderr or "")
            if stage:
                cause += f"(stage={stage[-1]})"
            # Whitelist error classes only; never publish stderr or runtime paths.
            stderr = exc.stderr or ""
            # Report only channel lengths; never reveal captured subprocess output.
            cause += f"(stderr_chars={len(stderr)},stdout_chars={len(exc.stdout or '')})"
            for marker, category in (
                ("SyntaxError:", "node_syntax"),
                ("ReferenceError:", "node_reference"),
                ("TypeError:", "node_type"),
                ("ERR_MODULE_NOT_FOUND", "node_module"),
                ("ERR_INVALID_ARG_VALUE", "node_argument"),
                ("no such service", "compose_service"),
                ("is not running", "compose_not_running"),
                ("executable file not found", "exec_missing"),
                ("invalid run", "invalid_run_argument"),
                ("invalid operation", "invalid_operation_argument"),
                ("invalid controller secret", "invalid_controller_secret"),
                ("ERR_INVALID_ARG_TYPE", "node_argument_type"),
                ("unknown option", "node_option"),
                ("bad option", "node_option"),
                ("Cannot find module", "node_module"),
                ("permission denied", "permission_denied"),
                ("Permission denied", "permission_denied"),
                ("no configuration file provided", "compose_configuration"),
                ("Cannot connect to the Docker daemon", "docker_unavailable"),
                ("Error response from daemon", "docker_daemon_error"),
                ("unknown flag:", "compose_unknown_flag"),
                ("unknown shorthand flag:", "compose_unknown_flag"),
                ("unknown command", "compose_unknown_command"),
                ("invalid option", "invalid_option"),
                ("not found", "not_found"),
                ("No such container", "container_missing"),
                ("No such service", "compose_service"),
                ("Error: ", "generic_error"),
                ("Error:", "generic_error"),
                ("error:", "generic_error"),
                ("failed", "generic_failure"),
                ("permission", "permission"),
                ("docker:", "docker_cli"),


            ):
                if marker in stderr:
                    cause += f"(category={category})"
                    break
        raise PlayInterrupted(receipt(False), f"{current_operation}: {cause}") from None
    return receipt(True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--stop-at-fault", action="store_true")
    args = parser.parse_args()
    try:
        result = play(args.scenario, stop_at_fault=args.stop_at_fault)
    except PlayInterrupted as error:
        print(json.dumps(error.receipt, sort_keys=True))
        raise SystemExit(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
