"""Bind business support to one exact full Enterprise producer checkout.

Staging only; no services, credentials, command registration or runtime grant.
GLPI and Mattermost must use distinct Compose projects; n8n extends the base.
"""
import json
from pathlib import Path
import re
import sys
import yaml
from oci_transport import merge_full_enterprise, parse, require
from importlib import import_module

addon=import_module("assemble-console-addon")
KIT=Path(__file__).resolve().parents[1]
REPO=KIT.parents[1]
SPECS=(
    ("compose.n8n.yml", KIT/"n8n/compose.installed.yml", {"n8n":"n8n","n8n-intake":"n8n-intake"}),
    ("compose.glpi.yml", KIT/"glpi-native.compose.yml", {"db":"glpi-db","glpi":"glpi"}),
    ("compose.mattermost.yml", KIT/"mattermost-installed.compose.yml", {"db":"mattermost-db","mattermost":"mattermost","callback":"mattermost-callback"}),
)

def pinned_profile(source, roles, images):
    raw=source.read_text()
    doc=yaml.safe_load(raw)
    require(set(doc["services"])==set(roles),"unexpected business services")
    for service,role in roles.items():
        row=doc["services"][service]
        row["image"]=images[role]["reference"]
        row["platform"]="linux/amd64"
        row["pull_policy"]="never"
        require(not row.get("privileged") and "build" not in row,"unsafe service")
        for port in row.get("ports",[]):
            require(isinstance(port,str) and port.startswith("127.0.0.1:"),"nonprivate port")
    return json.dumps(doc,sort_keys=True,indent=2)+"\n"

def historical_n8n_profile():
    """Only the fixed optional overlay; no new image or exposed listener."""
    path=KIT/"compose.gamma-n8n-history-lab.yml"
    raw=path.read_bytes()
    doc=yaml.safe_load(raw)
    require(doc=={
        "services":{"gamma":{
            "environment":{
                "AIOPS_V3_GAMMA_N8N_HISTORY_LAB":"1",
                "V3_GAMMA_N8N_RUN_ID":"${V3_GAMMA_N8N_RUN_ID:?exact canonical Run required}",
                "V3_GAMMA_N8N_GUARD_TOKEN":"${V3_GAMMA_N8N_GUARD_TOKEN:?existing guard identity required}"},
            "volumes":["n8n-history-journal:/state/n8n-journal:ro",
                       "n8n-history-guard:/state/n8n-guard:rw"]}},
        "volumes":{
            "n8n-history-journal":{"external":True,
                "name":"${V3_GAMMA_N8N_JOURNAL_VOLUME:?existing private journal volume required}"},
            "n8n-history-guard":{"external":True,
                "name":"${V3_GAMMA_N8N_GUARD_VOLUME:?existing private guard volume required}"}}}, 
        "unexpected n8n historical overlay")
    # Sign the validated projection, not untrusted duplicate YAML keys.
    return (json.dumps(doc,sort_keys=True,indent=2)+"\n").encode()


def main(bundle,business_path,source):
    require(re.fullmatch(r"[a-f0-9]{40}",source) is not None,"source")
    p=bundle/"console-distribution-manifest.json"
    manifest=parse(p.read_bytes())
    original=addon.files(bundle)
    require(manifest["classification"]=="V3_ENTERPRISE_CONSOLE_BUNDLE_CONTENT"
            and manifest["source_sha"]==source and manifest["production_authorized"] is False
            and manifest["files"]=={k:v for k,v in original.items() if k!=p.name},"technical closure")
    merged=merge_full_enterprise((bundle/"enterprise-console-bom.json").read_bytes(),business_path.read_bytes())
    require(merged["source_sha"]==source,"foreign business source")
    assets={name:pinned_profile(path,roles,merged["images"]).encode() for name,path,roles in SPECS}
    assets["full-enterprise-bom.json"]=(json.dumps(merged,sort_keys=True,indent=2)+"\n").encode()
    assets["business-addon-bom.json"]=business_path.read_bytes()
    assets["compose.gamma-n8n-history-lab.yml"]=historical_n8n_profile()
    assets["n8n-incident-to-run.json"]=(REPO/"integration/n8n/v3/incident-to-run.json").read_bytes()
    assets["BUSINESS-PROFILES.md"]=(
        "# Full Enterprise LAB business profiles\n\n"
        "The signed producer covers image transport and these support files, not installation. "
        "Use n8n with compose.yml and compose.consoles.yml; GLPI and Mattermost have separate project namespaces. "
        "The Mattermost real-backend private relay and command binding must be provisioned by a qualified receiver. "
        "Optional compose.gamma-n8n-history-lab.yml extends the signed GAMMA service for one retained Run. "
        "It requires original private, quiescent external journal and guard volumes and the original deployment guard identity; "
        "never combine it with the active owner or another historical profile. "
        "The journal is read-only and the guard allows SQLite transactional locking, not independent restore attestation. "
        "No state or credentials are provisioned by this overlay. "
        "Generate fresh isolated LAB credentials; never use customer data. "
        "No automatic action or production authorization is granted.\n").encode()
    require(not set(assets)&set(original),"support collision")
    for name,data in assets.items():
        with (bundle/name).open("xb") as f: f.write(data)
    manifest["classification"]="V3_FULL_ENTERPRISE_BUNDLE_CONTENT"
    manifest["files"]={k:v for k,v in addon.files(bundle).items() if k!=p.name}
    p.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"result":"ASSEMBLED_ONLY","images":24,"runtime_qualified":False,"production_authorized":False}))

if __name__=="__main__":
    if len(sys.argv)!=4: raise SystemExit("full-enterprise-support.py BUNDLE BUSINESS_BOM SOURCE")
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
