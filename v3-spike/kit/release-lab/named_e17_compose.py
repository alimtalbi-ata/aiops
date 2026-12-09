"""Build the separate, private named E17 candidate topology from verified inputs.

This is a renderer, not an installer. A real LAB IdP must be provisioned on
the same isolated backend before starting the named owner. No grant is issued.
Only same-source base/target BOMs are admitted; never relabel an old image.
"""
import json
from pathlib import Path
import re
import runpy
import sys
import yaml
from assemble import NAMED_SQL, SERVICES
from product_topology_compose import validate, UniqueLoader
from runtime_payload import safe_root, safe_path, read_regular, json_unique, sha, require

HERE=Path(__file__).resolve().parent
PROFILE="E17_NAMED_DISPOSABLE_LAB_V1"
OPERATOR="e17-operator.lab.test"
IDP="e17-idp.lab.test"
ISSUER="https://"+IDP+"/realms/e17"
CLIENT="aiops-e17-lab"


def checked(path, expected):
    require(re.fullmatch(r"sha256:[a-f0-9]{64}",expected) is not None,"expected input digest required")
    raw=read_regular(path)
    require(sha(raw)==expected,"input digest mismatch")
    return json_unique(raw)


def image(name,row):
    require(type(row) is dict and row.get("os")=="linux" and row.get("architecture")=="amd64"
            and all(re.fullmatch(r"sha256:[a-f0-9]{64}",row.get(k,"")) for k in
                    ("manifest_digest","config_digest","engine_image_id"))
            and row.get("reference")=="127.0.0.1:15080/aiops-v3/"+name+"@"+row["manifest_digest"],
            "invalid pinned image")
    return row["reference"]


def render(bundle, target_bom, context_report, *, bundle_sha, target_sha, context_sha):
    safe_root(bundle)
    manifest=checked(bundle/"manifest.json",bundle_sha)
    old=runpy.run_path(str(HERE/"install-ci.py"))["FILES"]
    expected=old | {"sql/"+name for name in NAMED_SQL}
    require(manifest.get("classification")=="V3_DISPOSABLE_LAB_KIT"
            and manifest.get("production_authorized") is False
            and set(manifest["files"])==expected,"invalid named-schema kit manifest")
    require(all(not p.is_symlink() for p in bundle.rglob("*"))
            and {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}==expected|{"manifest.json"},
            "unexpected bundle inventory")
    for name in sorted(expected):
        require(sha(read_regular(safe_path(bundle,name)))=="sha256:"+manifest["files"][name],
                "kit file digest mismatch")
    bom=json_unique(read_regular(bundle/"image-bom.json"))
    target=checked(target_bom,target_sha)
    context=checked(context_report,context_sha)
    require(re.fullmatch(r"[a-f0-9]{40}",manifest["source_sha"]) is not None
            and bom.get("source_sha")==target.get("source_sha")==manifest["source_sha"]
            and bom.get("classification")==target.get("classification")=="DISPOSABLE_POC_IMAGE_BOM"
            and bom.get("production_authorized") is target.get("production_authorized") is False
            and set(bom["images"])==set(SERVICES) and set(target["images"])=={"e17-target"},
            "same-source LAB BOMs required")
    for name,row in bom["images"].items():
        image(name,row)
    target_ref=image("e17-target",target["images"]["e17-target"])
    runpy.run_path(str(HERE/"stage-e17-target.py"))["validate_report"](context,named_owner=True)
    require(context.get("worker_base")==bom["images"]["worker"]["reference"],"different Worker base")
    source=read_regular(bundle/"compose.yml").decode()
    validate(source,bom["images"],named_e17_schema=True)
    doc=yaml.load(source,Loader=UniqueLoader)
    # This is a new, isolated project; do not mutate the legacy kit.
    services=doc["services"]
    services["gamma"].pop("ports")
    services["gamma"]["networks"]=["backend"]
    del doc["networks"]["edge"]
    services["worker"]["environment"].update(
        AIOPS_V3_E17_TARGET="http://e17-target:816",
        V3_E17_ACTIVITY_TOKEN="${V3_E17_ACTIVITY_TOKEN:?required}")
    env={
        "GITHUB_ACTIONS":"true",
        "AIOPS_V3_E17_NAMED_PROFILE":PROFILE,
        "AIOPS_V3_E17_TARGET":"http://e17-target:816",
        "AIOPS_E17_LAB_TENANT":"${V3_E17_LAB_TENANT:?required}",
        "AIOPS_INTERNAL_TOKEN":"${V3_LAB_TOKEN:?required}",
        "V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}",
        "DATABASE_URL":services["core"]["environment"]["DATABASE_URL"],
        "AIOPS_PORTAL_OIDC_ISSUER":ISSUER,
        "AIOPS_PORTAL_OIDC_AUTHORIZATION_ENDPOINT":ISSUER+"/protocol/openid-connect/auth",
        "AIOPS_PORTAL_OIDC_TOKEN_ENDPOINT":ISSUER+"/protocol/openid-connect/token",
        "AIOPS_PORTAL_OIDC_CLIENT_ID":CLIENT,
        "AIOPS_PORTAL_OIDC_AUDIENCE":CLIENT,
        "AIOPS_PORTAL_OIDC_REDIRECT_URI":"https://"+OPERATOR+"/auth/oidc/callback",
        "AIOPS_PORTAL_OIDC_JWKS_JSON":"${V3_E17_JWKS_JSON:?required}",
        "AIOPS_PORTAL_OIDC_TENANT_GROUP_MAP_JSON":"${V3_E17_TENANT_GROUP_MAP_JSON:?required}",
        "AIOPS_PORTAL_OIDC_ROLE_GROUP_MAP_JSON":"${V3_E17_ROLE_GROUP_MAP_JSON:?required}",
        "SSL_CERT_FILE":"/run/e17-tls/ca.pem",
        "PYTHONDONTWRITEBYTECODE":"1",
        "NO_PROXY":"127.0.0.1,localhost,"+IDP,
    }
    services["e17-target"]={
        "image":target_ref,"user":"1000:1000","read_only":True,
        "tmpfs":["/tmp:mode=1777"],"cap_drop":["ALL"],
        "security_opt":["no-new-privileges:true"],
        "sysctls":{"net.ipv4.ip_unprivileged_port_start":"443"},
        "environment":env,"networks":{"backend":{"aliases":[OPERATOR]}},
        "depends_on":{name:{"condition":"service_healthy"}
                      for name in ("postgres","core","twin","evidence","policy","worker","temporal")},
        "volumes":[{"type":"volume","source":"e17-audit","target":"/audit"}]+[
            {"type":"bind","source":"${V3_E17_TLS_DIR:?required}/"+name,
             "target":"/run/e17-tls/"+name,"read_only":True,"bind":{"create_host_path":False}}
            for name in ("tls.crt","tls.key","ca.pem")],
    }
    doc["volumes"]["e17-audit"]={}
    require(doc["networks"]=={"backend":{"internal":True}}
            and all(not row.get("ports") and not row.get("privileged") and not row.get("build")
                    and not row.get("network_mode") for row in services.values()),"private topology required")
    raw=(json.dumps(doc,sort_keys=True,indent=2)+"\n").encode()
    receipt={"classification":"V3_E17_NAMED_COMPOSE_CANDIDATE","source_sha":manifest["source_sha"],
             "bundle_manifest_sha256":bundle_sha,"target_bom_sha256":target_sha,
             "target_context_sha256":context_sha,"compose_sha256":sha(raw),
             "worker_base":context["worker_base"],"target":target_ref,
             "runtime_services":sorted(services),"published_host_ports":0,
             "idp":"EXTERNAL_TO_THIS_PROFILE_NOT_PROVISIONED",
             "runtime":"NOT_RUN","production_authorized":False}
    return raw,receipt


def main(bundle,target_bom,context_report,out,bundle_sha,target_sha,context_sha):
    raw,receipt=render(bundle,target_bom,context_report,bundle_sha=bundle_sha,
                       target_sha=target_sha,context_sha=context_sha)
    safe_root(out.parent)
    require(not out.exists() and not out.is_symlink(),"fresh profile directory required")
    out.mkdir(mode=0o700)
    (out/"compose.named.json").write_bytes(raw)
    (out/"named-profile.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(json.dumps(receipt,sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)!=8:
        raise SystemExit("named_e17_compose.py BUNDLE TARGET_BOM CONTEXT_REPORT NEW_PROFILE BUNDLE_SHA TARGET_SHA CONTEXT_SHA")
    main(*map(Path,sys.argv[1:5]),*sys.argv[5:])
