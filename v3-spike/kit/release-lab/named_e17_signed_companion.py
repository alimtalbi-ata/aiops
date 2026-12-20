"""Admit an exact local signed companion identity; never fetch replacements."""
import json
import os
import re
from runtime_payload import require, read_regular, safe_path, safe_root, sha, json_unique

def source_allowed(source,signed):
    if not signed:
        return (os.getenv("GITHUB_REF_NAME")=="archive/v3-e17-glpi-native-live-20261209"
                and os.getenv("GITHUB_SHA")==source)
    from named_e17_current_gate import select_runtime_tuple
    if not (os.getenv("E17_SIGNED_COLD")=="1" and os.getenv("E17_SIGNED_CONSOLES")=="1"):
        return False
    try:
        selected_source, _, _ = select_runtime_tuple(
            os.getenv("E17_SIGNED_PROFILE", "historical"), os.getenv("GITHUB_REF_NAME"))
    except ValueError:
        return False
    return source == selected_source

def admit_images(docker,images,roles,source):
    require(set(images)==set(roles),"exact signed roles required")
    result={}
    for role,expected in images.items():
        ref=expected["reference"]
        require(re.fullmatch(r"127[.]0[.]0[.]1:15080/aiops-v3/"+role+r"@sha256:[a-f0-9]{64}",ref)
                and re.fullmatch(r"sha256:[a-f0-9]{64}",expected["engine_image_id"]),"foreign reference")
        row,=json.loads(docker("image","inspect",ref))
        require(ref in row["RepoDigests"] and row["Id"]==expected["engine_image_id"]
                and row["Os"]=="linux" and row["Architecture"]=="amd64","foreign restored image")
        if role=="enterprise-browser":
            require(row["Config"]["Labels"]["org.opencontainers.image.revision"]==source,"foreign browser source")
        result[role]=dict(expected)
    return result

def signed_asset(bundle,support_sha,name,source):
    safe_root(bundle)
    raw=read_regular(safe_path(bundle,"console-distribution-manifest.json"))
    require(sha(raw)==support_sha,"foreign support manifest")
    manifest=json_unique(raw)
    require(manifest["classification"]=="V3_FULL_ENTERPRISE_BUNDLE_CONTENT"
            and manifest["source_sha"]==source and manifest["production_authorized"] is False,"foreign signed source")
    raw=read_regular(safe_path(bundle,name))
    require(sha(raw)=="sha256:"+manifest["files"][name],"unsigned asset")
    return raw
