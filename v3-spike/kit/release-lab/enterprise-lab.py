#!/usr/bin/env python3
"""Explicit operator launcher for one independently verified, persistent local LAB.

No product build, business replay, volume removal, Docker socket mount or production authorization.
The dedicated rootless daemon and exact original archives must already be available.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile

from distribution_manifest import verify, ENTERPRISE_CONSOLE_CLASSIFICATION, read_regular
from e32_cache_producer_pins import check_zip
from e32_cache_receiver_stage import extract

SOURCE="5b3c3a0efd0f1f11110053a6d483cfa2439616ed"
RUN=47819922463
KEY="sha256:aadcf19917baef5e27929750be60b58e4a3d82bc00ca6a26588c975629d37b55"
PRODUCER="6b558e72-7d63-4878-81d1-20f370c0229e"
BOM="sha256:8b933e21a96d891039d4fcf73a9036e0970a0a9cd9d87105b8a6904020f9662b"
ARCHIVE="sha256:fe1cba4e3facff124487213c7a3c3cad989d0886777eb7d5c10066ed9db54705"
ZIPS=(
    dict(size_in_bytes=5523267,digest="sha256:166d18a92cc00a66394b040c94b4bbc63b2076be5c37a368606683c44821c12e"),
    dict(size_in_bytes=2159034090,digest="sha256:baecf9f44d87e5039f17f8b50e5277153631928916c9ee971b0784ee4f1db70b"))
PROJECT="v3-console-cold-ci"
SERVICES=set("postgres core twin evidence policy temporal-postgres temporal worker gamma temporal-ui prometheus grafana alertmanager".split())
PORTS={"gamma":"18080/tcp","grafana":"3000/tcp","prometheus":"9090/tcp","temporal-ui":"8080/tcp","alertmanager":"9093/tcp"}
CREDENTIALS={"V3_DB_PASSWORD":48,"V3_LAB_TOKEN":64,"V3_GRAFANA_PASSWORD":64}

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(path):
    require(path.is_file() and not path.is_symlink(),"regular file required")
    with path.open("rb") as f: return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()

def load(path,limit=1048576):
    return json.loads(read_regular(path,limit))

def docker(*args):
    return subprocess.check_output(["docker",*args],stderr=subprocess.PIPE,timeout=300,text=True).strip()

def boundary():
    require(os.getuid()!=0 and os.getenv("GITHUB_ACTIONS")!="true","local nonroot operator only")
    require(os.getenv("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock"
            and not os.getenv("DOCKER_CONTEXT") and not os.getenv("DOCKER_TLS_VERIFY"),"explicit local rootless socket required")
    root=Path.home().resolve()/".local/share/aiops-v3-lab"
    info=root.lstat()
    require(root.resolve()==root and stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid()
            and stat.S_IMODE(info.st_mode)==0o700,"dedicated private LAB root required")
    daemon=json.loads(docker("info","--format","{{json .}}"))
    require("name=rootless" in " ".join(daemon["SecurityOptions"])
            and daemon["DockerRootDir"]==str(root/"docker-data") and daemon["ID"]!=PRODUCER,"foreign daemon")
    require(daemon["OSType"]=="linux" and daemon["Architecture"] in ("x86_64","amd64"),"Linux AMD64 required")
    return root,daemon["ID"]

def stage(root, paths):
    targets=("receiver-inbox","receiver-archive")
    require(all(not os.path.lexists(root/name) for name in (*targets,"receiver-proof","receiver-content","operator-credentials.json")),"installation already exists or partial; inspect before retry")
    # Verify the exact original outer ZIPs. Retained originals can be used after
    # their initial Actions expiry: no synthesized GitHub metadata is needed.
    for p,pin in zip(paths,ZIPS):
        check_zip(p,pin)
    with tempfile.TemporaryDirectory(dir=root,prefix="operator-stage.") as tmp:
        parent=Path(tmp)
        for i,name in enumerate(targets):
            extract(paths[i],parent/name,oci=i==1)
        for name in targets:
            (parent/name).rename(root/name)

def install(root, paths):
    require(all(not docker(*args) for args in (("image","ls","-aq"),("container","ls","-aq"),("volume","ls","-q"))),"dedicated daemon must be empty")
    stage(root,paths)
    # Call the same receiver, with an explicit local branch of its gate.
    # No CI environment variables are synthesized.
    receiver=runpy.run_path(str(Path(__file__).with_name("console-cold-receiver.py")))
    old=sys.argv
    try:
        sys.argv=["console-cold-receiver.py","--enterprise","--expected-tuple",
                  SOURCE,SOURCE,KEY,PRODUCER,BOM,ARCHIVE,str(RUN)]
        receiver["main"](operator_root=root)
    finally:
        sys.argv=old

def private_credentials(root):
    p=root/"operator-credentials.json"; s=p.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,"private credential file required")
    values=load(p,4096)
    require(set(values)==set(CREDENTIALS)
            and all(type(values[k]) is str and re.fullmatch(r"[a-f0-9]{%d}"%n,values[k]) for k,n in CREDENTIALS.items()),"credential contract")
    return values

def verified_bundle(root, daemon):
    inbox=root/"receiver-inbox"; bundle=inbox/"bundle"; proof=inbox/"proof"
    require(all(not p.is_symlink() for p in inbox.rglob("*")),"linked signed input")
    auth=proof/"auth"
    s=verify(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",KEY,SOURCE,PRODUCER,
             classification=ENTERPRISE_CONSOLE_CLASSIFICATION)["statement"]
    require(s["bom_sha256"]==BOM and s["archive_sha256"]==ARCHIVE
            and sha(bundle/"enterprise-console-bom.json")==sha(proof/"image-bom.json")==BOM
            and sha(bundle/"console-distribution-manifest.json")==s["support_manifest_sha256"],"signed tuple")
    m=load(bundle/"console-distribution-manifest.json")
    actual={p.relative_to(bundle).as_posix():sha(p)[7:] for p in bundle.rglob("*") if p.is_file() and p.name!="console-distribution-manifest.json"}
    require(actual==m["files"] and m["source_sha"]==m["producer_checkout_sha"]==SOURCE and m["production_authorized"] is False,"signed bundle closure")
    receipt=load(root/"receiver-proof/receipt.json")
    require(receipt["result"]=="PASS" and receipt["source_sha"]==receipt["producer_checkout_sha"]==SOURCE
            and receipt["producer_run"]==RUN and receipt["receiver_daemon"]==daemon
            and receipt["producer_daemon"]==PRODUCER and receipt["bom_sha256"]==BOM and receipt["archive_sha256"]==ARCHIVE
            and receipt["production_authorized"] is False and receipt["gamma_archive_signed_readback"] is True,"exact local cold receipt")
    b=load(bundle/"enterprise-console-bom.json")
    inventory=load(root/"receiver-proof/cold-images.json")
    require(set(inventory)==set(b["images"]) and len(inventory)==17,"image inventory")
    for role,row in b["images"].items():
        image,=json.loads(docker("image","inspect",row["reference"]))
        require(image["Id"]==inventory[role]["engine_image_id"] and inventory[role]["reference"]==row["reference"]
                and inventory[role]["config_digest"]==row["config_digest"] and row["reference"] in image["RepoDigests"],"wrong local image "+role)
    ids=load(root/"receiver-proof/containers.json")
    g=load(root/"receiver-proof/gamma-archive.json")
    require(set(ids)==SERVICES and g["source_sha"]==SOURCE and g["receiver_daemon"]==daemon and g["producer_run"]==RUN
            and g["result"]=="PASS" and g["initial_gamma_container"]==ids["gamma"]["container_id"]
            and g["image_id"]==inventory["gamma"]["engine_image_id"] and g["default_disabled_before_after"] is True
            and g["non_gamma_containers_unchanged"] is True and g["production_authorized"] is False,"final stock GAMMA receipt")
    ids["gamma"]["container_id"]=g["restored_gamma_container"]
    expected={k:v["container_id"] for k,v in ids.items()}
    require(len(set(expected.values()))==13 and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in expected.values()),"container identities")
    return bundle,inventory,expected

def inspect_services(inventory, expected):
    actual=set(docker("ps","-aq","--no-trunc","--filter","label=com.docker.compose.project="+PROJECT).splitlines())
    require(actual==set(expected.values()),"project container set changed")
    result={}
    for role,cid in sorted(expected.items()):
        row,=json.loads(docker("inspect",cid))
        cfg=row["Config"]; host=row["HostConfig"]
        require(row["Id"]==cid and row["Image"]==inventory[role]["engine_image_id"] and cfg["Image"]==inventory[role]["reference"]
                and cfg["Labels"]["com.docker.compose.project"]==PROJECT and cfg["Labels"]["com.docker.compose.service"]==role
                and not host["Privileged"] and not any("docker.sock" in str(v) for v in row["Mounts"]),"container boundary "+role)
        if role=="gamma":
            require(cfg["User"]=="1000:1000" and host["ReadonlyRootfs"]
                    and not any(e.startswith(("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB=","AIOPS_V3_GAMMA_HISTORY_LAB=")) for e in cfg["Env"]),"stock GAMMA required")
        require(all(p["HostIp"]=="127.0.0.1" for pp in (host["PortBindings"] or {}).values() for p in pp),"non-loopback exposure")
        state=row["State"]
        result[role]={"running":state["Running"],"health":state.get("Health",{}).get("Status")}
        if role in PORTS and state["Running"]:
            bindings=row["NetworkSettings"]["Ports"][PORTS[role]]
            binding,=bindings
            require(binding["HostIp"]=="127.0.0.1" and re.fullmatch(r"[0-9]{1,5}",binding["HostPort"])
                    and 0<int(binding["HostPort"])<=65535,"console port")
            result[role]["url"]="http://127.0.0.1:"+binding["HostPort"]
    return result

def control(root,daemon,command):
    bundle,inventory,expected=verified_bundle(root,daemon)
    before=inspect_services(inventory,expected)
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","V3_"))}
    env.update(private_credentials(root))
    compose=["docker","compose","--project-name",PROJECT,"-f",str(bundle/"compose.yml"),"-f",str(bundle/"compose.consoles.yml")]
    # The exact existing project is restarted, never recreated; volumes remain.
    if command in ("start","stop"):
        args=["start","--wait","--wait-timeout","300"] if command=="start" else ["stop","--timeout","30"]
        subprocess.run([*compose,*args],env=env,cwd=bundle,check=True,timeout=420,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    after=inspect_services(inventory,expected)
    if command=="start":
        require(all(r["running"] and (k in PORTS and k!="gamma" or r["health"]=="healthy") for k,r in after.items()),"not all services healthy")
    if command=="stop":
        require(all(not r["running"] for r in after.values()),"not all services stopped")
    return {"classification":"V3_ENTERPRISE_LOCAL_OPERATOR_STATUS","source_sha":SOURCE,"producer_run":RUN,
            "command":command,"services":after,"credentials_path":str(root/"operator-credentials.json"),
            "production_authorized":False,"business_campaign_executed":False,"volumes_deleted":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("install");p.add_argument("metadata_zip",type=Path);p.add_argument("oci_zip",type=Path)
    for name in ("start","status","stop"): sub.add_parser(name)
    a=parser.parse_args()
    os.umask(0o077)
    try:
        root,daemon=boundary()
        if a.command=="install":
            install(root,(a.metadata_zip,a.oci_zip))
            command="status"
        else:
            command=a.command
        print(json.dumps(control(root,daemon,command),sort_keys=True,indent=2))
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError) as e:
        # No raw Docker output or environment: preserve partial LAB for diagnosis.
        print("ENTERPRISE LAB command failed:",type(e).__name__,file=sys.stderr)
        raise SystemExit(1) from None

if __name__=="__main__":
    main()
