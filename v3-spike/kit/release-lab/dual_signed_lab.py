"""Hosted LAB only: independently authenticate two retained signed kits,
restore their disjoint repositories to one loopback registry and prepare
the existing build-free AIOps bundle. No model invocation or fault.
"""
import argparse,json,os,runpy,subprocess
from pathlib import Path
from distribution_manifest import verify as verify_signature,sha,read_regular,require
from runtime_payload import verify as verify_support
from sbom_contract import verify as verify_sbom
from oci_transport import read_bom
from oci_envelope import unpack
from oci_import import restore
from novashop_signed_distribution import authenticate,consume,guard,docker

A_SOURCE="4535904b5c6ae58cb35aa5de2c30f34f0970b873"
A_PRODUCER="8aa75066-a4cc-45ac-b88e-ddec3dd84b10"
A_KEY="sha256:97e7735369f71756136de06db1513672dc80c31424db3810e26919708535928d"
A_BOM="sha256:e69bdd77f60981ef3e3ad9e5b00fc5084232191dae639c82f4bcc6295d10aba3"
N_SOURCE="941d9e70cb5452013614420ff3b0d86e6d48c6e0"
N_PRODUCER="f5c8a4f0-e844-4a68-8e0e-aef6d6f4d520"
N_KEY="sha256:930e3df2d44c7fd32698a282433cb14934012b00b8d493ac73eca4c361929df5"
N_BOM="sha256:126a90810254cd65f3b185de798b36a6cf33fd94a5bd0c5f090a75d22748d5bd"

def _aiops_pin(converged, *, terminal=False):
    require(type(converged) is bool and type(terminal) is bool and (not terminal or converged),
            "explicit LAB kit selection required")
    if terminal:
        require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
                and os.getenv("GITHUB_REF_NAME")=="archive/v3-novashop-e34-signed-terminal-commit-20261213"
                and os.getenv("NOVASHOP_E34_SIGNED_PERSIST")=="1","foreign terminal LAB receiver")
        return ("172f00da2ececaeef99b0406c15037f616adc1a0",
                "af2463b3-cc94-42cb-b229-8a312f1b2743",
                "sha256:fc9cea3e4e185130be25fe97ec53c41e5c0eaf8b9d8c5f3ef1cbcdeea2ca3f4a",
                "sha256:c42547217994f10262cc207128ec64197d39e2b26e96fc84996aecb8bb707c74")
    if converged:
        return ("d68fb41dcffc7b973b777d5f6cf9bda780a936de",
                "15830d43-b222-41ba-a2d6-7801b45de943",
                "sha256:dffcd348154d6559f79eb89c0b11589789ba17fbdf68e0b6ea3104973e2e3d8d",
                "sha256:2500b09b1ab6f19151f5d04906063c230f2bd4155a423192f7ab62c3892d8252")
    return A_SOURCE,A_PRODUCER,A_KEY,A_BOM


def receiver(root, *, converged=False,terminal=False):
    _,producer,_,_=_aiops_pin(converged,terminal=terminal)
    guard()
    daemon=docker("info","--format","{{.ID}}")
    require(bool(daemon),"Docker engine identity unavailable; no import attempted")
    require(daemon!=producer,"receiver equals AIOps producer; no import attempted")
    require(daemon!=N_PRODUCER,"receiver equals NovaShop producer; no import attempted")
    require(not root.exists() and docker("info","--format","{{.Swarm.LocalNodeState}}")=="inactive","fresh LAB required")
    return daemon

def install(proof,support,archive,nova,root, *, converged=False,terminal=False):
    source,producer,key,bom_sha=_aiops_pin(converged,terminal=terminal)
    daemon=receiver(root,converged=converged,terminal=terminal)
    root.mkdir(mode=0o700)
    auth=proof/"auth"
    signed=verify_signature(auth/"manifest.json",auth/"manifest.sig",auth/"public.der",key,source,producer)
    doc=signed["statement"]
    require(doc["bom_sha256"]==bom_sha,"wrong AIOps BOM")
    verifier=support/"v3-spike/kit/release-lab/runtime_payload.py"
    require(sha(read_regular(verifier,8*1024**2))==doc["support_verifier_sha256"],"wrong support verifier")
    verify_support(support,doc["support_manifest_sha256"],source)
    unpack(archive,root/"aiops-store",doc["archive_sha256"],bom_sha)
    abom=read_bom(read_regular(root/"aiops-store/image-bom.json",1024**2))
    require(abom["source_sha"]==source and len(abom["images"])==11,"wrong AIOps image inventory")
    require(sha(read_regular(proof/"sbom/index.json",64*1024**2))==doc["sbom_index_sha256"],"wrong signed SBOM index")
    sbom=verify_sbom(root/"aiops-store/image-bom.json",proof/"sbom")
    require(sbom["result"]=="PASS" and len(sbom["images"])==11,"SBOM verification failed")
    ndoc=authenticate(nova,N_KEY,N_SOURCE,N_PRODUCER)
    nbom=read_bom(read_regular(nova/"support/image-bom.json",1024**2),novashop=True)
    require(ndoc["support_files"]["image-bom.json"]==N_BOM and len(nbom["images"])==8
            and not set(abom["images"])&set(nbom["images"]),"overlapping or foreign BOM")
    for row in [*abom["images"].values(),*nbom["images"].values()]:
        require(subprocess.run(["docker","image","inspect",row["reference"]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0,"cached target image")
    # NovaShop's existing authenticated import bootstraps the local registry.
    # AIOps uses disjoint repository names in that same registry.
    nr=consume(nova,root/"nova",N_SOURCE,N_PRODUCER,N_KEY)
    ar=restore(root/"aiops-store",bom_sha,port=15080)
    require(ar["manifests"]=={k:v["manifest_digest"] for k,v in abom["images"].items()},"AIOps manifest readback differs")
    read_config=runpy.run_path(str(support/"v3-spike/kit/poc-image-bom.py"))["platform_config"]
    for row in abom["images"].values():
        ref=row["reference"]
        subprocess.run(["docker","pull","--platform","linux/amd64",ref],check=True,timeout=240)
        require(read_config(ref,root)==row["config_digest"],"AIOps imported config changed")
        row["engine_image_id"]=docker("image","inspect","--format","{{.Id}}",ref)
    runtime={**abom,"classification":"DISPOSABLE_POC_IMAGE_BOM",
             "images":{k:v for k,v in abom["images"].items() if k not in ("e17-target","capacity-client")}}
    require(len(runtime["images"])==9,"wrong AIOps runtime size")
    bom_path=root/"runtime-bom.json";bom_path.write_text(json.dumps(runtime,sort_keys=True))
    subprocess.run(["python3","-B",str(support/"v3-spike/kit/release-lab/assemble.py"),str(bom_path),str(root/"aiops")],check=True)
    require(verify_support(support,doc["support_manifest_sha256"],source)["result"]=="PASS","support changed")
    result={"classification":"V3_DUAL_SIGNED_LAB_IMPORT","result":"PASS","consumer_daemon_id":daemon,
            "aiops_source":source,"novashop_source":N_SOURCE,"aiops_bom":bom_sha,"novashop_bom":N_BOM,
            "aiops_manifests":ar["manifests"],"novashop_manifests":nr["restore"]["manifests"],
            "images":19,"aiops_runtime_services":9,"novashop_runtime_services":9,
            "shared_registry":"127.0.0.1:15080","rebuild_performed":False,"production_authorized":False}
    (root/"dual-import.json").write_text(json.dumps(result,sort_keys=True,indent=2))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("proof","support","archive","nova","root"):p.add_argument(name,type=Path)
    p.add_argument("--converged",action="store_true")
    p.add_argument("--terminal",action="store_true")
    a=p.parse_args();print(json.dumps(install(a.proof,a.support,a.archive,a.nova,a.root,converged=a.converged,terminal=a.terminal),sort_keys=True))
