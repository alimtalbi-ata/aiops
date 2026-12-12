"""Receiver adapter for the existing signed Storage context codec.

No listener, action, publication or inference. Only the trusted receiver owns
the private read callback and the admitted offline Node bridge.
"""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from storage_p2_twin_context import CORE,RUN,HEX,matched,prepare,need

def private_storage_loader(binding, read, *, bridge, clock=lambda:datetime.now(timezone.utc)):
    """Return the existing AdvisoryRuntime loader tuple, using fixed private reads."""
    pin=deepcopy(binding)
    need(callable(read) and callable(clock) and type(pin) is dict
         and set(pin)=={"classification","storage_binding","evidence_ref","reference_root","topology_sha256"}
         and pin["classification"]=="RELATED_LAB_STORAGE_CONTEXT_NOT_ASSET_EQUIVALENCE")
    core,ref=pin["storage_binding"],pin["evidence_ref"]
    need(type(core) is dict and set(core)==CORE and matched(core["run_id"],RUN)
         and core["mode"]=="DEMO" and core["synthetic"] is True and core["status"]=="CREATED"
         and core["scenario_id"]=="SAN_REPLICATION_LAG" and core["target"]=="lab-array-01"
         and type(ref) is dict and set(ref)=={"run_id","evidence_id","payload_hash"}
         and ref["run_id"]==core["run_id"] and matched(ref["evidence_id"],r"EVD-[A-F0-9]{16}")
         and matched(ref["payload_hash"],HEX))
    path=Path(bridge)
    need(path.is_absolute() and path.name=="storage-p2-native-readback.mjs"
         and path.is_file() and path.resolve()==path)
    rid=core["run_id"]
    def read_core():
        result=read("CORE",rid)
        need(type(result) is dict and set(result)=={"classification","selection","production_authorized",
              "action_authorized","tenant_acl_qualified"}
             and result["classification"]=="V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY"
             and all(result[k] is False for k in ("production_authorized","action_authorized","tenant_acl_qualified"))
             and type(result["selection"]) is dict and set(result["selection"])==CORE
             and result["selection"]==core)
        return deepcopy(result["selection"])
    def load():
        before=read_core()
        snapshot=read("EVIDENCE",rid)
        need(type(snapshot) is dict and set(snapshot)=={"items"})
        items=snapshot["items"]
        need(type(items) is list and len(items)==1 and type(items[0]) is dict
             and items[0].get("evidence_id")==ref["evidence_id"] and items[0].get("payload_hash")==ref["payload_hash"])
        row=deepcopy(items[0])
        after=read_core()
        payload=json.dumps({"run_id":rid,"ref":ref,"before":before,"after":after,"evidence":row},
                           separators=(",",":"),allow_nan=False).encode()
        need(len(payload)<=131072)
        try:
            result=subprocess.run(["node",str(path)],input=payload,capture_output=True,timeout=5,check=True)
            need(0<len(result.stdout)<=65536 and not result.stderr)
            observation=json.loads(result.stdout)
        except (OSError,subprocess.SubprocessError,ValueError):
            raise ValueError("private_storage_projection_unavailable") from None
        need(type(observation) is dict and observation.get("storage_binding")==core
             and observation.get("evidence_ref")==ref)
        graph=deepcopy(read("TWIN",rid))
        result=(observation,deepcopy(pin),graph)
        # Reuse actual signed context validation, including freshness and graph digest.
        prepare(*result,clock())
        return result
    return load
