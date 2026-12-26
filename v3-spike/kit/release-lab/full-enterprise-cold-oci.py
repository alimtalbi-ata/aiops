"""Full Enterprise cold OCI readback, not a service installer or campaign.

Run only after trusted producer metadata and original ZIPs have been staged.
All expected identities are independently supplied; never infer trust from inbox.
"""
import argparse
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
from distribution_manifest import verify, FULL_ENTERPRISE_CLASSIFICATION, read_regular
from oci_transport import read_bom, digest, require, FULL_ENTERPRISE_PROFILE, FULL_ENTERPRISE_SERVICES
from oci_envelope import unpack
from oci_import import restore
from sbom_contract import verify as verify_sbom
from full_enterprise_producer_pins import NAMED_SOURCE, NAMED_RUN, NAMED_RECEIVER

ROOT=Path("/tmp/aiops-v3-rootless-ci")
BRANCH="archive/v3-full-enterprise-retained-receiver-prep-20261208"
SOURCE="b812ad4b412b55571aadc262c4fdd3e6d490e252"
PRODUCER_RUN=48168782921
support=importlib.import_module("verify-full-enterprise-support")

def docker(*args):
    return subprocess.check_output(["docker",*args],timeout=300,text=True,stderr=subprocess.PIPE).strip()

def write(path,value):
    with path.open("x") as f:
        json.dump(value,f,sort_keys=True,indent=2);f.write("\n")

def admit(root,args,*,source=SOURCE,named_e17=False,expanded_keep=False):
    inbox=root/"receiver-inbox";proof=inbox/"proof";bundle=inbox/"bundle"
    require(all(p.is_file() or p.is_dir() for p in inbox.rglob("*"))
            and all(not p.is_symlink() for p in inbox.rglob("*")),"unsafe inbox")
    auth=proof/"auth"
    signed=verify(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",
                  args.key_sha,source,args.producer_daemon,classification=FULL_ENTERPRISE_CLASSIFICATION)
    doc=signed["statement"]
    require(doc["bom_sha256"]==args.bom_sha and doc["archive_sha256"]==args.archive_sha,"foreign tuple")
    checked=support.validate(bundle,proof/"full-enterprise-support.py",auth/"manifest.json",
                             auth/"manifest.sig",auth/"public.der",args.key_sha,source,args.producer_daemon)
    require(checked["images"]==24 and checked["bom_sha256"]==args.bom_sha,"wrong support scope")
    # Historical candidate retains its exact nine-file inventory. New candidates
    # must be explicitly pinned before selecting the expanded support profile.
    if source=="cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3":
        names=("keep_adapter.py","keep_demo_bridge.py","keep_owned_publication.py",
               "keep_replay.py","event_store.py","event.schema.json","KEEP-ADAPTER.md",
               "KEEP-PROVIDERS.md","KEEP-OCI-GATES.md")
        inventory=json.loads(read_regular(bundle/"console-distribution-manifest.json",1024**2))["files"]
        require({k for k in inventory if k.startswith("keep-lab/")}==
                {"keep-lab/"+name for name in names},"Keep support inventory")
        for name in names:
            key="keep-lab/"+name
            require(digest(read_regular(bundle/key,1024**2))=="sha256:"+inventory[key],
                    "Keep support digest")
    if expanded_keep:
        require(source!="cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3","historical Keep profile")
        from keep_support_inventory import verify_expanded
        inventory=json.loads(read_regular(bundle/"console-distribution-manifest.json",1024**2))["files"]
        checked["keep_support"]=verify_expanded(bundle,inventory)
    raw=read_regular(proof/"image-bom.json",1024**2)
    require(digest(raw)==args.bom_sha and raw==read_regular(bundle/"full-enterprise-bom.json",1024**2),"BOM binding")
    bom=read_bom(raw)
    require(bom["source_sha"]==source and bom["classification"]==FULL_ENTERPRISE_PROFILE
            and set(bom["images"])==FULL_ENTERPRISE_SERVICES,"wrong full inventory")
    receipt=json.loads(read_regular(proof/"receipt.json",8192))
    require(receipt["classification"]=="V3_FULL_ENTERPRISE_SIGNED_PRODUCER_ONLY"
            and receipt["source_sha"]==receipt["producer_checkout_sha"]==source
            and receipt["result"]=="PASS" and receipt["images"]==24
            and receipt["bom_sha256"]==args.bom_sha and receipt["archive_sha256"]==args.archive_sha
            and receipt["public_key_sha256"]==args.key_sha
            and receipt["production_authorized"] is receipt["runtime_qualified"] is False,"producer receipt")
    require(digest(read_regular(proof/"sbom/index.json",64*1024**2))==doc["sbom_index_sha256"],"foreign SBOM")
    sbom=verify_sbom(proof/"image-bom.json",proof/"sbom")
    require(set(sbom["images"])==FULL_ENTERPRISE_SERVICES,"SBOM inventory")
    if named_e17:
        require(receipt.get("named_e17_schema") is True
                and receipt.get("named_migrations_sealed") is True
                and receipt.get("named_target_context_sealed") is True,"missing named producer proofs")
    return signed,checked,bom,sbom

def stage_admitted_incremental(root, args, content, *, source, port=15080, named_e17=True, expanded_keep=True):
    """Stage an admitted full Enterprise archive; no service or tag activation.
    Caller must provide isolated LAB registry and independently pinned identities.
    """
    signed, checked, bom, sbom = admit(root, args, source=source,
                                      named_e17=named_e17, expanded_keep=expanded_keep)
    restored = restore(content, args.bom_sha, port=port, incremental=True)
    require(restored["manifests"] == {k:v["manifest_digest"] for k,v in bom["images"].items()}
            and restored["source_sha"] == source and restored["activated"] is False,
            "incremental manifest closure")
    return {**restored, "signature_verified": True, "support_verified": True,
            "sbom_verified": True, "runtime_qualified": False,
            "production_authorized": False}



def reconstruct_admitted_delta(baseline_root, baseline_args, target_root, target_args,
                               archive, destination, delta_statement, delta_signature,
                               *, baseline_source, source, delta_archive_sha, delta_sha):
    """Offline admission of both releases before publishing reconstructed content."""
    from oci_delta_unpack import reconstruct_signed
    from oci_transport import verify as verify_content
    admit(baseline_root, baseline_args, source=baseline_source, named_e17=True)
    signed, checked, bom, sbom = admit(target_root, target_args, source=source,
                                      named_e17=True, expanded_keep=True)
    baseline = baseline_root / "full-receiver-content"
    verify_content(baseline, baseline_args.bom_sha)
    public = target_root / "receiver-inbox" / "proof" / "auth" / "public.der"
    report = reconstruct_signed(baseline, archive, destination, delta_statement,
                                delta_signature, public, target_args.key_sha, source,
                                target_args.producer_daemon, baseline_args.bom_sha,
                                target_args.bom_sha, delta_archive_sha, delta_sha,
                                signed["statement_sha256"])
    require(report["source_sha"] == source and report["images"] == 24,
            "reconstructed Enterprise scope")
    return {**report, "target_support_admitted": True, "baseline_admitted": True,
            "sbom_verified": True, "runtime_qualified": False,
            "production_authorized": False}


def main(args):
    integration=getattr(args,"integration_keep",None)
    if integration is not None:
        require(not (args.keep or args.named_e17 or args.expanded_keep),"exclusive integration Keep profile")
        import re
        source,run=integration
        require(re.fullmatch(r"[a-f0-9]{40}",source) is not None and re.fullmatch(r"[1-9][0-9]{0,15}",run) is not None,"invalid reviewed integration identity")
        require(source not in {"cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3","20c2b526ed80b3a1b4c021e9b311b355f913dc30"} and run not in {"51362614485","51385399652"},"historical producer rejected")
        return readback(args,source=source,producer_run=int(run),
                        branch="integration/v3-enterprise-keep-learn-20261223",
                        named_e17=True,expanded_keep=True)
    expanded=getattr(args,"expanded_keep",None)
    if expanded is not None:
        require(not (args.keep or args.named_e17),"exclusive expanded Keep profile")
        source,run=expanded
        require(source=="20c2b526ed80b3a1b4c021e9b311b355f913dc30"
                and run=="51385399652","unreviewed expanded Keep identity")
        return readback(args,source=source,producer_run=int(run),
                        branch="lab/keep-gamma-oci-convergence-20261223",
                        named_e17=True,expanded_keep=True)
    if args.keep:
        require(not args.named_e17,"exclusive Keep profile")
        return readback(args, source="cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3",
                        producer_run=51362614485,
                        branch="lab/keep-gamma-oci-convergence-20261223", named_e17=True)
    named_e17=args.named_e17
    source,producer_run,branch=(NAMED_SOURCE,NAMED_RUN,NAMED_RECEIVER) if named_e17 else (SOURCE,PRODUCER_RUN,BRANCH)
    readback(args, source=source, producer_run=producer_run, branch=branch, named_e17=named_e17)


def readback(args, *, source, producer_run, branch, named_e17, expanded_keep=False):
    """Reuse the cold receiver after choosing an audited, explicit profile."""
    os.umask(0o077)
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
            and os.environ.get("GITHUB_REF_NAME")==branch and os.getuid()!=0
            and os.environ.get("V3_ROOT")==str(ROOT)
            and os.environ.get("DOCKER_HOST")==f"unix:///run/user/{os.getuid()}/docker.sock","isolated CI only")
    require(ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid() and ROOT.stat().st_mode & 0o777==0o700,"private receiver root")
    require("name=rootless" in docker("info","--format","{{json .SecurityOptions}}")
            and docker("info","--format","{{.DockerRootDir}}")==str(ROOT/"docker-data"),"wrong daemon")
    cold=docker("info","--format","{{.ID}}")
    require(cold!=args.producer_daemon and all(not docker(*a) for a in
            (("image","ls","-aq"),("container","ls","-aq"),("volume","ls","-q"))),"receiver not cold")
    signed,checked,bom,sbom=admit(ROOT,args,source=source,named_e17=named_e17,expanded_keep=expanded_keep)
    out=ROOT/"full-receiver-proof";out.mkdir(mode=0o700)
    write(out/"signature.json",signed);write(out/"support.json",checked);write(out/"sbom.json",sbom)
    if named_e17:
        from named_e17_signed_render import main as render
        inbox=ROOT/"receiver-inbox";proof=inbox/"proof";auth=proof/"auth"
        render(inbox/"bundle",proof/"full-enterprise-support.py",auth/"manifest.json",
               auth/"manifest.sig",auth/"public.der",args.key_sha,source,args.producer_daemon,
               ROOT/"named-receiver-profile")
    content=ROOT/"full-receiver-content"
    unpacked=unpack(ROOT/"receiver-archive"/"content.tar",content,args.archive_sha,args.bom_sha)
    require(unpacked["source_sha"]==source and unpacked["images"]==24,"archive scope")
    write(out/"unpack.json",unpacked)
    reg=signed["statement"]["registry_reference"]
    require(re.fullmatch(r"docker\.io/library/registry@sha256:[a-f0-9]{64}",reg),"registry reference")
    docker("pull","--platform","linux/amd64",reg)
    cid=docker("run","-d","--pull","never","--name","v3-full-enterprise-cold-registry","-p","127.0.0.1:15080:5000",reg)
    require(re.fullmatch(r"[a-f0-9]{64}",cid),"registry identity")
    try:
        for i in range(30):
            try:
                with build_opener(ProxyHandler({})).open("http://127.0.0.1:15080/v2/",timeout=3) as response:
                    require(response.status==200,"registry not ready")
                break
            except OSError:
                if i==29: raise
                time.sleep(1)
        restored=restore(content,args.bom_sha,port=15080)
        require(restored["manifests"]=={k:v["manifest_digest"] for k,v in bom["images"].items()},"restored manifest closure")
        write(out/"restore.json",restored)
        # Reuse platform_config from the trusted receiver checkout, not from downloaded support.
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        reader=importlib.import_module("poc-image-bom").platform_config
        images={}
        for name,row in sorted(bom["images"].items()):
            ref=row["reference"]
            require(subprocess.run(["docker","image","inspect",ref],stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL).returncode!=0,"not a cold pull")
            docker("pull","--platform","linux/amd64",ref)
            info,=json.loads(docker("image","inspect",ref))
            require((info["Os"],info["Architecture"])==("linux","amd64")
                    and ref in info["RepoDigests"] and reader(ref,ROOT)==row["config_digest"],"foreign platform image")
            images[name]={"reference":ref,"config_digest":row["config_digest"],"engine_image_id":info["Id"]}
        require(set(images)==FULL_ENTERPRISE_SERVICES and docker("info","--format","{{.ID}}")==cold,"receiver identity")
        write(out/"cold-images.json",images)
    finally:
        docker("rm","-f","-v",cid)
    write(out/"receipt.json",{"classification":"V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY",
        "result":"PASS","source_sha":source,"producer_run":producer_run,"producer_daemon":args.producer_daemon,
        "receiver_daemon":cold,"bom_sha256":args.bom_sha,"archive_sha256":args.archive_sha,
        "images":24,"restored_manifests":24,"application_containers_started":0,"product_build":False,
        "signature_verified":True,"support_verified":True,"sbom_verified":True,
        "runtime_qualified":False,"cold_install_qualified":False,"production_authorized":False})

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("key_sha","producer_daemon","bom_sha","archive_sha"): p.add_argument(name)
    p.add_argument("--named-e17",action="store_true")
    p.add_argument("--keep",action="store_true")
    p.add_argument("--expanded-keep",nargs=2,metavar=("SOURCE","RUN"))
    p.add_argument("--integration-keep",nargs=2,metavar=("SOURCE","RUN"))
    main(p.parse_args())
