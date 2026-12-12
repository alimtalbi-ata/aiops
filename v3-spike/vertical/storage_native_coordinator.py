"""Explicit, single-Run LAB coordinator using existing native loader and ledger.

No HTTP listener or new orchestrator. Config files are owned by this user.
No simulator mutation, Core admission or action authorization.
"""
import argparse
import json
import os
from pathlib import Path
import stat
from ai_runtime import AdvisoryRuntime,read_config
from ai_invocation_ledger import InvocationLedger
from dual_model_advisory import strict_json
from storage_p2_native_loader import storage_loader

BRIDGE=Path(__file__).resolve().parents[1]/"kit/san-sim/storage-p2-native-readback.mjs"

def private_binding(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not (stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
                and not st.st_mode&0o077 and st.st_nlink==1 and 0<st.st_size<=8192):
            raise ValueError("private Storage binding required")
        raw=f.read(8193)
        if len(raw)!=st.st_size:
            raise ValueError("Storage binding changed")
    return strict_json(raw)

def execute(root,core_port,evidence_port,twin_port,token):
    root=Path(root)
    if (os.getenv("AIOPS_V3_STORAGE_COORDINATOR_LAB")!="1" or os.getuid()==0
            or not root.is_absolute() or root.resolve()!=root or not root.is_dir()
            or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077):
        raise ValueError("explicit nonroot private LAB coordinator required")
    if not isinstance(token,str) or not 32<=len(token)<=256 or any(not 33<=ord(c)<=126 for c in token):
        raise ValueError("private LAB Core token required")
    binding=private_binding(root/"storage-binding.json")
    providers=read_config(root)
    if providers is None:
        raise ValueError("explicit AI configuration required")
    # Validate binding and local ports before initializing the ledger.
    load=storage_loader(core_port,token,evidence_port,twin_port,binding,bridge=BRIDGE)
    ledger=InvocationLedger(root)
    runtime=AdvisoryRuntime(ledger.clock,providers,forbidden_ports=(core_port,evidence_port,twin_port))
    return runtime.execute_storage_persisted(load)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    for service in ("core","evidence","twin"):
        parser.add_argument("--"+service+"-port",type=int,required=True)
    args=parser.parse_args()
    try:
        result=execute(args.root,args.core_port,args.evidence_port,args.twin_port,os.getenv("V3_LAB_TOKEN"))
    except Exception as exc:
        # Fixed classification; never echo credentials or external response contents.
        print(json.dumps({"classification":"STORAGE_COORDINATOR_UNVERIFIED","error_class":type(exc).__name__,
                          "production_authorized":False,"action_authorized":False}))
        return 1
    print(json.dumps({"classification":result["classification"],"run_id":result["run_id"],
                      "record_sha256":result["record_sha256"],"state":result["record"]["review"]["state"],
                      "production_authorized":False,"action_authorized":False},sort_keys=True))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
