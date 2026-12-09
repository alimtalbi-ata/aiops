"""Render named E17 from an independently trusted signed Full Enterprise kit.

No Docker, execution of downloaded scripts, product source checkout, secret
material or action grants. Only copy the original base manifest closure after
the existing signature/support admission, then reuse the trusted renderer.
"""
import argparse
import json
from importlib import import_module
from pathlib import Path
import runpy
from assemble import NAMED_SQL, SERVICES
from named_e17_compose import main as render
from runtime_payload import json_unique, read_regular, require, safe_path, safe_root, sha

HERE=Path(__file__).resolve().parent
support=import_module("verify-full-enterprise-support")


def project_base(bundle, destination, source, full, signed_files):
    safe_root(bundle)
    safe_root(destination.parent)
    require(not destination.exists() and not destination.is_symlink(),"fresh base projection")
    expected=runpy.run_path(str(HERE/"install-ci.py"))["FILES"] | {"sql/"+name for name in NAMED_SQL}
    raw=read_regular(safe_path(bundle,"manifest.json"))
    manifest=json_unique(raw)
    require(manifest["classification"]=="V3_DISPOSABLE_LAB_KIT"
            and manifest["source_sha"]==source
            and manifest["production_authorized"] is False
            and set(manifest["files"])==expected
            and signed_files["manifest.json"]==sha(raw)[7:],
            "foreign base manifest")
    payload={"manifest.json":raw}
    for name in sorted(expected):
        value=read_regular(safe_path(bundle,name))
        require(sha(value)[7:]==manifest["files"][name]==signed_files[name],
                "base file is not sealed: "+name)
        payload[name]=value
    base=json_unique(payload["image-bom.json"])
    require(base["classification"]=="DISPOSABLE_POC_IMAGE_BOM"
            and base["source_sha"]==full["source_sha"]==source
            and base["production_authorized"] is full["production_authorized"] is False
            and set(base["images"])==set(SERVICES)
            and all(base["images"][name]==full["images"][name] for name in SERVICES),
            "base does not match signed image inventory")
    destination.mkdir(mode=0o700)
    for name,value in payload.items():
        path=destination/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:f.write(value)
        if name.startswith("sql/"):path.chmod(0o644)
    return sha(raw)


def main(bundle, verifier, manifest, signature, key, key_sha, source, daemon, out):
    safe_root(bundle)
    safe_root(out.parent)
    require(not out.exists() and not out.is_symlink()
            and bundle not in out.parents and out not in bundle.parents,"separate fresh output")
    checked=support.validate(bundle,verifier,manifest,signature,key,key_sha,source,daemon)
    require(checked["result"]=="VERIFIED_FULL_ENTERPRISE_SUPPORT_ONLY"
            and checked["source_sha"]==source and checked["images"]==24
            and checked["production_authorized"] is False,"signed Full Enterprise required")
    # Bind this second read to the independently verified signed statement.
    from distribution_manifest import verify, FULL_ENTERPRISE_CLASSIFICATION
    signed=verify(manifest,signature,key,key_sha,source,daemon,classification=FULL_ENTERPRISE_CLASSIFICATION)
    pins=signed["statement"]
    raw=read_regular(safe_path(bundle,"console-distribution-manifest.json"))
    require(sha(raw)==pins["support_manifest_sha256"],"support changed")
    files=json_unique(raw)["files"]
    raw=read_regular(safe_path(bundle,"full-enterprise-bom.json"))
    require(sha(raw)==pins["bom_sha256"],"BOM changed")
    full=json_unique(raw)
    target=safe_path(bundle,"named-e17-target-bom.json")
    context=safe_path(bundle,"named-e17-context-report.json")
    target_raw=read_regular(target); context_raw=read_regular(context)
    require(sha(target_raw)[7:]==files[target.name]
            and sha(context_raw)[7:]==files[context.name],"unsealed named target input")
    target_doc=json_unique(target_raw)
    require(target_doc["source_sha"]==source
            and target_doc["images"]=={"e17-target":full["images"]["e17-target"]},
            "target differs from signed BOM")
    out.mkdir(mode=0o700)
    bundle_sha=project_base(bundle,out/"base",source,full,files)
    render(out/"base",target,context,out/"profile",bundle_sha,sha(target_raw),sha(context_raw))
    receipt={"classification":"V3_E17_SIGNED_NAMED_RENDER_ONLY","source_sha":source,
             "statement_sha256":signed["statement_sha256"],"bom_sha256":pins["bom_sha256"],
             "base_manifest_sha256":bundle_sha,"target_bom_sha256":sha(target_raw),
             "target_context_sha256":sha(context_raw),
             "profile_sha256":sha(read_regular(out/"profile"/"compose.named.json")),
             "result":"PASS","runtime_qualified":False,"cold_install_qualified":False,
             "production_authorized":False}
    with (out/"receipt.json").open("x") as f:json.dump(receipt,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(receipt,sort_keys=True))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","verifier","manifest","signature","key"):p.add_argument(name,type=Path)
    for name in ("key_sha","source","daemon"):p.add_argument(name)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    main(args.bundle,args.verifier,args.manifest,args.signature,args.key,args.key_sha,args.source,args.daemon,args.out)
