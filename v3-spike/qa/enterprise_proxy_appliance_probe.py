"""Networkless import-only appliance probe; no runtime qualification."""
import importlib
import json
import os
from pathlib import Path
import re
import sys

def require(condition):
    if not condition:
        raise ValueError("enterprise appliance import boundary mismatch")

def main(source):
    root=Path("/lab")
    require(re.fullmatch(r"[a-f0-9]{40}",source) is not None)
    require((root/"source-sha").read_text().strip()==source)
    require(Path("/.dockerenv").is_file() and os.getuid()==1000)
    require(not any(k in os.environ for k in ("V3_LAB_TOKEN","AIOPS_INTERNAL_TOKEN",
        "V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN","V3_ENTERPRISE_PROXY_READBACK_TOKEN","ENTERPRISE_PROXY_OWNER_INTERNAL_LAB")))
    sys.path[:0]=["/app","/lab/vertical","/lab/qa"]
    names={"enterprise_proxy_product_worker_campaign":"qa","enterprise_proxy_restart_replay":"qa",
           "enterprise_proxy_campaign_diagnostics":"qa","enterprise_proxy_resolution_memory":"vertical",
           "enterprise_proxy_gamma_history":"vertical","enterprise_proxy_owner_http":"vertical"}
    for name,directory in names.items():
        module=importlib.import_module(name)
        require(Path(module.__file__).resolve()==root/directory/(name+".py"))
    for name in ("worker.v3_e17_activity","policy.lab_admission_journal"):
        module=importlib.import_module(name)
        require(Path(module.__file__).resolve()==Path("/app")/(name.replace(".","/")+".py"))
    print(json.dumps({"classification":"ENTERPRISE_PROXY_PREBUILT_IMPORT_PROBE",
          "source_sha":source,"result":"PASS","imports":sorted(names),
          "runtime_qualified":False,"production_authorized":False,
          "inferences":0,"submissions":0,"actions":0},sort_keys=True))

if __name__=="__main__":
    require(len(sys.argv)==2)
    main(sys.argv[1])
