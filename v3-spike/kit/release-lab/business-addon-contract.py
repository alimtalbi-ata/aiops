"""Validate a separate same-source business image inventory; no runtime grant."""
import json
from oci_transport import parse, require, valid_digest
import re

ROLES = frozenset(("glpi","glpi-db","n8n","n8n-intake","mattermost","mattermost-db","mattermost-callback"))
CLASSIFICATION = "DISPOSABLE_POC_BUSINESS_ADDON_IMAGE_BOM"

def validate(raw, expected_source):
    require(isinstance(expected_source,str) and re.fullmatch(r"[a-f0-9]{40}",expected_source),"expected source required")
    require(len(raw)<=1024**2,"oversize BOM")
    b=parse(raw)
    require(set(b)=={"schema_version","classification","source_sha","production_authorized","images"},"BOM fields")
    require(type(b["schema_version"]) is int and b["schema_version"]==1 and b["classification"]==CLASSIFICATION
            and b["source_sha"]==expected_source and b["production_authorized"] is False,"BOM scope")
    require(isinstance(b["images"],dict) and set(b["images"])==ROLES,"exact business inventory")
    for role,row in b["images"].items():
        require(all(valid_digest(row[k]) for k in ("manifest_digest","config_digest","engine_image_id")),"image digest")
        require(row["reference"]=="127.0.0.1:15080/aiops-v3/"+role+"@"+row["manifest_digest"],"image reference")
        require((row["os"],row["architecture"])==("linux","amd64"),"image platform")
    return b

if __name__=="__main__":
    import sys
    from pathlib import Path
    if len(sys.argv)!=3: raise SystemExit("business-addon-contract.py BOM EXPECTED_SOURCE")
    b=validate(Path(sys.argv[1]).read_bytes(),sys.argv[2])
    print(json.dumps({"result":"VALIDATED_STATIC_ONLY","images":len(b["images"]),"source_sha":b["source_sha"],
                      "runtime_qualified":False,"production_authorized":False},sort_keys=True))
