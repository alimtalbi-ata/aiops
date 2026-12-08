"""Bind original vendor images, mirrored OCI identities and packaged configuration."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import sys
import subprocess
from oci_transport import read_bom, require
addon=importlib.import_module("assemble-console-addon")

def write(path,obj):
    with path.open("x") as f: json.dump(obj,f,sort_keys=True,indent=2);f.write("\n")

def main(base,extra,bundle,out,expected_source=addon.SOURCE):
    require(isinstance(expected_source,str) and re.fullmatch(r'[a-f0-9]{40}',expected_source),'exact candidate source required')
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        and os.getuid()!=0,"disposable CI only")
    original=json.loads(base.read_text()); mirrored=json.loads(extra.read_text())
    require(original["source_sha"]==mirrored["source_sha"]==expected_source
        and original["classification"]==mirrored["classification"]=="DISPOSABLE_POC_IMAGE_BOM"
        and original["production_authorized"] is mirrored["production_authorized"] is False
        and set(original["images"])==set(addon.SERVICES) and set(mirrored["images"])==set(addon.IMAGES),"input BOM")
    # Verify the original vendor image's exact amd64 config against the mirror;
    # repo manifest digests may legitimately differ after single-platform push.
    sys.path.insert(0,str(addon.KIT))
    image_api=importlib.import_module("poc-image-bom")
    vendors={}
    for name,ref in addon.IMAGES.items():
        row=mirrored["images"][name]
        original_config=image_api.platform_config(ref,out)
        require(original_config==row["config_digest"],"vendor config changed")
        info=image_api.image_info(row["reference"])
        require(info["Id"]==row["engine_image_id"] and info["Os"]=="linux" and info["Architecture"]=="amd64","mirror identity")
        require(ref in image_api.image_info(ref)["RepoDigests"],"vendor digest missing")
        vendors[name]={"original":ref,"mirror":row["reference"],"config_digest":original_config}
    bom={"schema_version":1,"classification":"DISPOSABLE_POC_CONSOLE_IMAGE_BOM","source_sha":expected_source,
        "production_authorized":False,"images":{**original["images"],**mirrored["images"]}}
    write(out/"image-bom.json",bom)
    read_bom((out/"image-bom.json").read_bytes())
    # New package only; preserve the assembled-only receipt separately.
    manifest=json.loads((bundle/"console-addon.json").read_text())
    require(manifest["source_sha"]==expected_source and manifest["production_authorized"] is False
        and manifest["classification"]=="V3_TECHNICAL_CONSOLE_ADDON_ASSEMBLED_ONLY"
        and json.loads((bundle/"image-bom.json").read_text())==original,"candidate bundle identity")
    require(manifest["files"]=={k:v for k,v in addon.files(bundle).items() if k!="console-addon.json"},"addon closure")
    (bundle/"console-addon.json").rename(bundle/"console-addon-source.json")
    cfg=json.loads((bundle/"compose.consoles.yml").read_text())
    for name,row in mirrored["images"].items():
        require(cfg["services"][name]["image"]==addon.IMAGES[name],"foreign source overlay")
        cfg["services"][name]["image"]=row["reference"]
    (bundle/"compose.consoles.yml").write_text(json.dumps(cfg,sort_keys=True,indent=2)+"\n")
    write(bundle/"console-distribution-bom.json",bom)
    write(bundle/"vendor-image-binding.json",vendors)
    write(bundle/"console-distribution-manifest.json",{
        "classification":"V3_TECHNICAL_CONSOLE_BUNDLE_CONTENT","source_sha":expected_source,
        "producer_checkout_sha":os.environ["GITHUB_SHA"],"files":addon.files(bundle),
        "runtime_qualified":False,"cold_install_qualified":False,"production_authorized":False})
    print(json.dumps({"result":"CONTENT_ASSEMBLED","images":13,"production_authorized":False,"runtime_qualified":False}))

if __name__=="__main__":
    if len(sys.argv) not in (5,7) or (len(sys.argv)==7 and sys.argv[5]!="--source"):
        raise SystemExit("console-release-bind.py BASE EXTRA BUNDLE OUT [--source SHA]")
    main(*(Path(x) for x in sys.argv[1:5]),expected_source=sys.argv[6] if len(sys.argv)==7 else addon.SOURCE)
