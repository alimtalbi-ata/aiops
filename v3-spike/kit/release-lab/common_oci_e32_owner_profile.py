"""Test the signed E32 Owner's private input gate without invoking any backend."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from common_oci_cold_receiver import COLD, E32_OWNER_PROFILE_BRANCH, IDENTITY, exact_pins, require_disposable
from runtime_payload import read_regular, require

PAYLOAD = r"""
from copy import deepcopy
import hashlib,json,os,signal,sys
from pathlib import Path
import dependency_cache_native_job as native
from dependency_cache_native_job import run_private_job
signal.alarm(20)
source=sys.argv[1]
stamp=Path("/lab/source-sha").read_text().strip()
if os.getuid()!=1000 or stamp!=source:
    raise SystemExit("foreign image profile")
module=Path(native.__file__).resolve()
code=module.read_bytes()
blob=hashlib.sha1(("blob "+str(len(code))+"\0").encode()+code).hexdigest()
if module!=Path("/lab/qa/dependency_cache_native_job.py") or blob!="fb241b6a3579c6b86cbdb55e568d5b7b0aee1595":
    raise SystemExit("foreign private job source")
base=dict(os.environ)
rid=base["V3_E32_RUN_ID"]
iid=base["V3_E32_INCIDENT_ID"]
pin=base["V3_E32_TEMPORAL_RUN_ID"]
handoff=dict(run_id=rid,incident_id=iid)
driver=dict(run_id=rid,incident_id=iid,source_sha=source,temporal_history=dict(temporal_run_id=pin))
owner=dict(recipe_expected_verdict=base["V3_E32_EXPECTED_VERDICT"],source_sha=source,owner_handoff=handoff)
pair=[owner,driver]
calls=0
def never_confirm(*a,**k):
    raise RuntimeError("QA witness must not confirm or perform a write")
def witness(actual,incident,**kw):
    global calls
    calls+=1
    if actual!=rid or incident!=iid or kw["source_sha"]!=source or kw["temporal_run_id"]!=pin:
        raise RuntimeError("foreign arguments reached the offline witness")
    if kw["read_job_completion"](rid,pin)!=(owner,driver):
        raise RuntimeError("foreign completion")
    try:
        kw["read_job_completion"](rid,pin)
    except ValueError:
        pass
    else:
        raise RuntimeError("completion reused")
    return "PROFILE_AND_PAIR_VALIDATED_NO_BACKEND"
def gate(env, data):
    return run_private_job(data,env,stamp,confirm_runtime=never_confirm,reconcile=witness)
def encode(doc):
    return json.dumps(doc,separators=(",",":")).encode()
if gate(base,encode(pair))!="PROFILE_AND_PAIR_VALIDATED_NO_BACKEND" or calls!=1:
    raise SystemExit("unexpected acceptance")
bad=deepcopy(pair)
bad[1]["temporal_history"]["temporal_run_id"]="dddddddd-dddd-4ddd-8ddd-dddddddddddd"
bad_incident=deepcopy(pair)
bad_incident[0]["owner_handoff"]["incident_id"]="INC-CI-INGEST-"+"c"*32
negative=(
    ("token_mismatch",dict(base,AIOPS_INTERNAL_TOKEN="c"*64),encode(pair)),
    ("forbidden_owner_setting",dict(base,ADMIN_TOKEN="fixture-only"),encode(pair)),
    ("source_stamp_mismatch",dict(base,V3_CLIENT_SOURCE_SHA="0"*40),encode(pair)),
    ("foreign_temporal_pin",base,encode(bad)),
    ("foreign_incident_pin",base,encode(bad_incident)),
    ("duplicate_input_key",base,b'[{"source_sha":"x","source_sha":"y"},{}]'),
)
names=[]
for name,env,body in negative:
    try:
        gate(env,body)
    except ValueError:
        if calls!=1:
            raise RuntimeError("invalid input reached the offline witness")
        names.append(name)
    else:
        raise RuntimeError("invalid input was accepted")
print(json.dumps(dict(profile_accepted=True,negative_rejected=names,witness_calls=calls,
                      runtime_confirmation=False,backend_calls=0)))
"""

NEGATIVE=["token_mismatch","forbidden_owner_setting","source_stamp_mismatch",
          "foreign_temporal_pin","foreign_incident_pin","duplicate_input_key"]


def run(pins_path,digest):
    require_disposable(E32_OWNER_PROFILE_BRANCH)
    pin,_=exact_pins(pins_path,digest)
    source,producer,_=IDENTITY
    root=COLD.ROOT
    require(os.getenv("V3_ROOT")==str(root),"unexpected receiver root")
    seed=json.loads(read_regular(root/"full-receiver-proof"/"receipt.json",65536))
    images=json.loads(read_regular(root/"full-receiver-proof"/"cold-images.json",65536))
    daemon=COLD.docker("info","--format","{{.ID}}")
    require(seed["source_sha"]==source and seed["producer_run"]==producer
            and seed["receiver_daemon"]==daemon!=pin["producer_daemon_id"]
            and seed["bom_sha256"]==pin["bom_sha256"] and seed["archive_sha256"]==pin["content_tar_sha256"]
            and seed["classification"]=="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY" and seed["result"]=="PASS"
            and seed["images"]==seed["restored_manifests"]==len(images)==24
            and seed["application_containers_started"]==0 and seed["production_authorized"] is False
            and all(seed[k] is True for k in ("signature_verified","sbom_verified","support_verified"))
            and COLD.docker("info","--format","{{.DockerRootDir}}")==str(root/"docker-data"),
            "foreign cold restore")
    owner=images["enterprise-owner"]
    ref=owner["reference"]
    require(type(ref) is str and re.fullmatch(r"[a-z0-9][a-z0-9./:_-]*@sha256:[a-f0-9]{64}",ref) is not None,
            "invalid Owner reference")
    info,=json.loads(COLD.docker("image","inspect",ref))
    require(info["Id"]==owner["engine_image_id"] and ref in info["RepoDigests"]
            and (info["Os"],info["Architecture"])==("linux","amd64"),"foreign Owner image")
    def clean():
        require(COLD.docker("info","--format","{{.ID}}")==daemon and
                not COLD.docker("container","ls","-aq") and
                not COLD.docker("volume","ls","-q"),"foreign or nonempty receiver")
    clean()
    # Synthetic placeholders only. Preserve the environment shape, not any live secret.
    env=dict(AIOPS_V3_E32_NATIVE_RECONCILE_JOB="1",V3_CLIENT_SOURCE_SHA=source,
             V3_E32_INSTALLATION_ID=daemon,V3_E32_EXPECTED_VERDICT="RECOVERED",
             V3_E32_RUN_ID="RUN-C100000000000001",V3_E32_INCIDENT_ID="INC-CI-INGEST-"+"a"*32,
             V3_E32_TEMPORAL_RUN_ID="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
             AIOPS_INTERNAL_TOKEN="a"*64,V3_LAB_TOKEN="a"*64,
             DATABASE_URL="postgresql://aiops:"+"b"*64+"@postgres:5432/aiops")
    args=["run","--rm","--pull","never","--network","none","--read-only","--user","1000:1000",
          "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64"]
    for k,v in sorted(env.items()):
        args.extend(("-e",k+"="+v))
    args.extend(("--entrypoint","python",ref,"-O","-B","-c",PAYLOAD,source))
    result=json.loads(COLD.docker(*args))
    require(result==dict(profile_accepted=True,negative_rejected=NEGATIVE,witness_calls=1,
                        runtime_confirmation=False,backend_calls=0),"incomplete profile proof")
    clean()
    proof=dict(result,classification="V3_E32_SIGNED_OWNER_OFFLINE_PROFILE_ONLY",result="PASS",
               source_sha=source,producer_run=producer,receiver_daemon=daemon,
               receiver_checkout=os.getenv("GITHUB_SHA"),owner_image=ref,
               owner_config_digest=owner["config_digest"],
               owner_private_job_blob="fb241b6a3579c6b86cbdb55e568d5b7b0aee1595",
               bom_sha256=pin["bom_sha256"],archive_sha256=pin["content_tar_sha256"],
               application_containers_started=0,volumes_created=False,incident_replayed=False,
               action_authorized=False,remediation_executed=False,production_authorized=False)
    with (root/"e32-signed-owner-profile-receipt.json").open("x") as f:
        json.dump(proof,f,sort_keys=True)
        f.write("\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pins",type=Path)
    p.add_argument("digest")
    p.add_argument("--authorized-lab",action="store_true",required=True)
    a=p.parse_args()
    os.umask(0o077)
    try:
        run(a.pins,a.digest)
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
        raise SystemExit("E32_SIGNED_OWNER_PROFILE_FAILED_"+type(err).__name__) from None
