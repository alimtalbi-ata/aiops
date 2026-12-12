"""Connect the existing Storage advisory runtime to server-owned LAB read ports.

Only the trusted coordinator may provision the explicit binding and loopback ports.
No HTTP ingress, admission, database write, automatic binding or new orchestrator.
The Node bridge must be installed with the qualified Storage modules.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
from bounded_http_transport import get_json, get_ingestion_evidence
from lab_context import get

def need(ok):
    if not ok:
        raise ValueError("native_storage_context_unverified")


def storage_loader(core_port, token, evidence_port, twin_port, binding, *, bridge):
    """Return a loader for AdvisoryRuntime.execute_storage; explicit binding only."""
    from storage_p2_twin_context import CORE,RUN,HEX,matched
    pin=deepcopy(binding)
    need(type(pin) is dict and set(pin)=={"classification","storage_binding","evidence_ref",
         "reference_root","topology_sha256"}
         and pin["classification"]=="RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE")
    core=pin["storage_binding"]
    ref=pin["evidence_ref"]
    need(type(core) is dict and set(core)==CORE and matched(core["run_id"],RUN)
         and core["mode"]=="DEMO" and core["synthetic"] is True and core["status"]=="CREATED"
         and core["scenario_id"]=="SAN_REPLICATION_LAG" and core["target"]=="lab-array-01"
         and type(ref) is dict and set(ref)=={"run_id","evidence_id","payload_hash"}
         and ref["run_id"]==core["run_id"] and matched(ref["evidence_id"],r"EVD-[A-F0-9]{16}")
         and matched(ref["payload_hash"],HEX))
    need(all(type(p) is int and 1024<=p<=65535 and p not in (7770,7777,7790)
             for p in (core_port,evidence_port,twin_port))
         and len({core_port,evidence_port,twin_port})==3)
    path=Path(bridge)
    need(path.is_absolute() and path.name=="storage-p2-native-readback.mjs" and path.is_file()
         and path.resolve()==path)
    rid=core["run_id"]

    def read_core():
        result=get_json(core_port,token,"/api/noc/runs/"+rid+"/storage-selection")
        need(type(result) is dict and set(result)=={"classification","selection","production_authorized",
             "action_authorized","tenant_acl_qualified"} and result["classification"]=="V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY"
             and all(result[k] is False for k in ("production_authorized","action_authorized","tenant_acl_qualified"))
             and type(result["selection"]) is dict and set(result["selection"])==CORE
             and result["selection"]==core)
        return result["selection"]

    def load():
        before=read_core()
        snapshot=get_ingestion_evidence(evidence_port,rid)
        items=snapshot.get("items")
        # Current P2 is exactly one persisted observation; never choose from a truncated corpus.
        need(type(items) is list and len(items)==1 and type(items[0]) is dict
             and items[0].get("evidence_id")==ref["evidence_id"] and items[0].get("payload_hash")==ref["payload_hash"])
        after=read_core()
        payload=json.dumps({"run_id":rid,"ref":ref,"before":before,"after":after,"evidence":items[0]},
                           separators=(",",":"),allow_nan=False).encode()
        need(len(payload)<=131072)
        try:
            result=subprocess.run(["node",str(path)],input=payload,capture_output=True,timeout=5,check=True)
            need(0<len(result.stdout)<=65536 and not result.stderr)
            observation=json.loads(result.stdout)
        except (OSError,subprocess.SubprocessError,ValueError):
            raise ValueError("native_storage_projection_unavailable") from None
        need(type(observation) is dict and observation.get("storage_binding")==core
             and observation.get("evidence_ref")==ref)
        graph=get(twin_port,"/api/twin/graph")
        return observation,deepcopy(pin),graph

    return load
