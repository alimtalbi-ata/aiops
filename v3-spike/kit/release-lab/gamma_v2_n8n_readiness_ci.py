"""Read-only admission and LAB-only startup proof for signed V2 n8n."""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep
from types import SimpleNamespace

from assemble import SERVICES
from bind_gamma_v2_status_acceptance import read_json
from cold_gamma_v2_receiver import COLD
from e17_base_lifecycle import operate
from e17_lab_status import docker
from gamma_v2_base_identity import base_identity
from gamma_v2_observability_ci import PORTS, PROJECT, run as run_observability, snapshot
from oci_transport import require
from runtime_payload import json_unique, read_regular, safe_path, sha
from verify_gamma_status_v2_transport import IDENTITY

HERE=Path(__file__).resolve().parent
ROLES={"n8n","n8n-intake"}
ASSETS=("compose.n8n.yml","n8n-incident-to-run.json")
SQL="""BEGIN READ ONLY;
SELECT json_build_array((SELECT count(*) FROM aiops.runs),
                        (SELECT count(*) FROM aiops.incidents),
                        (SELECT count(*) FROM aiops.execution_receipts));
COMMIT;"""
HTTP_JS="""fetch('http://127.0.0.1:5678/healthz/readiness',
  {redirect:'error',signal:AbortSignal.timeout(3500)})
  .then(r=>{if(r.status!==200)process.exitCode=1;else console.log('200')})
  .catch(()=>{process.exitCode=1});"""
TCP_JS="""const s=require('node:net').createConnection(8188,'n8n-intake');
  s.setTimeout(3000);s.on('connect',()=>{console.log('connected');s.end()});
  s.on('timeout',()=>s.destroy(new Error('timeout')));
  s.on('error',()=>{process.exitCode=1});"""


def admit(root, pins, *, common_pins=None):
    from common_oci_business_scope import common_profile
    require(common_pins is None or pins is None,"ambiguous profile")
    source, expected=common_profile(common_pins) if common_pins else base_identity(HERE.parents[2]/".github/lab-pins/e17-named-ab91c2c9.json",v2_pins=pins)
    signed,_,bom,_=COLD.admit(root,expected,source=source,named_e17=True)
    inbox=root/"receiver-inbox"/"bundle"
    raw=read_regular(safe_path(inbox,"console-distribution-manifest.json"))
    require(sha(raw)==signed["statement"]["support_manifest_sha256"],"foreign support")
    files=json_unique(raw)["files"]
    content={}
    for n in ASSETS:
        b=read_regular(safe_path(inbox,n))
        require(sha(b)[7:]==files[n],"unsigned n8n asset")
        content[n]=b
    profile=json_unique(content[ASSETS[0]])
    require(set(profile["services"])==ROLES,"unexpected n8n roles")
    for role,svc in profile["services"].items():
        require(svc["image"]==bom["images"][role]["reference"] and svc["profiles"]==["n8n-lab"]
                and not any(svc.get(k) for k in ("ports","build","privileged","network_mode")),
                "foreign n8n service binding")
    # Existing validator accepts an inert dummy token, validates the inactive
    # manual workflow in memory, and never invokes the n8n CLI.
    import_module("full-enterprise-n8n-intake").imports(content[ASSETS[1]],"0"*64)
    return {n:sha(b) for n,b in content.items()}


def counts(cid):
    row=json.loads(docker("exec",cid,"psql","-qAt","-v","ON_ERROR_STOP=1",
                          "-U","aiops","-d","aiops","-c",SQL))
    require(len(row)==3 and all(type(x) is int and x>=0 for x in row),"foreign data counts")
    return row


def probe(cid, script, expected):
    cutoff=monotonic()+80
    while monotonic()<cutoff:
        try:
            if docker("exec",cid,"node","-e",script)==expected:
                return
        except subprocess.CalledProcessError:
            pass
        sleep(3)
    raise ValueError("internal n8n readiness or gateway listener unavailable")


def run(pins, *, common_pins=None):
    from common_oci_cold_receiver import IDENTITY as COMMON
    identity=COMMON if common_pins else IDENTITY
    historical=None if common_pins else pins
    root=COLD.ROOT
    assets=admit(root,historical,common_pins=common_pins)
    run_observability(historical,common_pins=common_pins)  # keeps its exact existing receiver/rootless guard
    cold=read_json(root/"full-receiver-proof"/"receipt.json")
    images=read_json(root/"full-receiver-proof"/"cold-images.json")
    daemon=cold["receiver_daemon"]
    prior=set(SERVICES)|set(PORTS)
    before=snapshot(images,prior,daemon)
    before_counts=counts(before["postgres"][0])
    operate(SimpleNamespace(operation="enable-n8n",receiver=root,project=PROJECT),v2_pins=historical,common_pins=common_pins,common_business=common_pins is not None,
            v2_observability=True,v2_n8n=True)
    after=snapshot(images,prior|ROLES,daemon)
    require(all(before[n]==after[n] for n in prior),"existing service recreated")
    probe(after["n8n"][0],HTTP_JS,"200")
    probe(after["n8n"][0],TCP_JS,"connected")
    require(after==snapshot(images,prior|ROLES,daemon),"service identity changed")
    current=counts(after["postgres"][0])
    require(current==before_counts,"unexpected Core database writes")
    report={"classification":"V3_SIGNED_N8N_READINESS_ONLY","source_sha":identity[0],
            "receiver_daemon":daemon,"same_receiver":True,"services":sorted(ROLES),
            "signed_assets":assets,"previous_containers_preserved":len(prior),
            "n8n_readiness_http":200,"intake_listener":True,"host_ports":0,
            "core_counts_before":before_counts,"core_counts_after":current,
            "workflow_imported":False,"workflow_executed":False,"incident_replayed":False,
            "functional_qualification":False,"production_authorized":False}
    with (root/"gamma-v2-n8n-readiness-receipt.json").open("x") as f:
        json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    run(a.pins)
