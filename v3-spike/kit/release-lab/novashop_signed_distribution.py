"""NovaShop-only signed disposable distribution; no product certification.
The producer trust anchor is carried by the CI job output, not the artifact.
Reuse the existing Ed25519 byte authentication and OCI transport.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import time
from urllib.request import build_opener,ProxyHandler
from distribution_manifest import authenticated_statement,canonical,write_new,read_regular,sha,DIGEST,SOURCE,DAEMON,require
from oci_transport import export,read_bom,verify
from oci_envelope import pack,unpack
from oci_import import restore

CLASS="V3_NOVASHOP_LAB_DISTRIBUTION"
FILES=("image-bom.json","compose.pinned.json","runtime-support.json","stack.pinned.json","stack.yml",
       "nginx/default.conf","prometheus.yml","blackbox.yml","grafana/datasource.yml",
       "grafana/provider.yml","grafana/dashboard.json")
BOOT="novashop-bootstrap:lab"

def docker(*args):
    return subprocess.check_output(["docker",*args],text=True,timeout=60).strip()

def guard():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("RUNNER_ENVIRONMENT")=="github-hosted"
            and not os.getenv("DOCKER_HOST") and not os.getenv("DOCKER_CONTEXT"),"disposable hosted local engine only")
    endpoint=json.loads(docker("context","inspect",docker("context","show")))[0]["Endpoints"]["docker"]["Host"]
    require(endpoint.startswith("unix://"),"local engine required")

def file_hash(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and 0<info.st_size<=limit,"invalid artifact member")
        return "sha256:"+hashlib.file_digest(f,"sha256").hexdigest()

def support_hashes(root):
    require(root.is_dir() and not root.is_symlink(),"invalid support")
    entries=list(root.rglob("*"))
    require(all(not p.is_symlink() for p in entries),"symlink support")
    require({p.relative_to(root).as_posix() for p in entries if p.is_file()}==set(FILES),"unexpected support inventory")
    return {name:sha(read_regular(root/name,1024**2)) for name in FILES}

def statement(source,daemon,files,archive,bootstrap,engine):
    require(isinstance(source,str) and SOURCE.fullmatch(source) and isinstance(daemon,str) and DAEMON.fullmatch(daemon),"invalid source or producer")
    require(type(files) is dict and set(files)==set(FILES),"invalid support inventory")
    require(all(isinstance(x,str) and DIGEST.fullmatch(x) for x in [*files.values(),archive,bootstrap,engine]),"invalid digests")
    return {"schema_version":1,"classification":CLASS,"source_sha":source,"producer_daemon_id":daemon,
            "platform":"linux/amd64","images":8,"services":9,"support_files":files,
            "archive_sha256":archive,"registry_archive_sha256":bootstrap,"registry_engine_image_id":engine,
            "production_authorized":False}

def authenticate(bundle,key_sha,source,producer,*,signature=None):
    raw,key=authenticated_statement(bundle/"distribution.json",signature or bundle/"distribution.sig",
                                    bundle/"public.der",key_sha)
    data=json.loads(raw)
    expected=statement(source,producer,data["support_files"],data["archive_sha256"],
                       data["registry_archive_sha256"],data["registry_engine_image_id"])
    require(raw==canonical(expected),"foreign or noncanonical distribution")
    require(support_hashes(bundle/"support")==expected["support_files"],"support differs from signature")
    require(file_hash(bundle/"images.tar",13*1024**3)==expected["archive_sha256"]
            and file_hash(bundle/"registry.tar",512*1024**2)==expected["registry_archive_sha256"],"archive differs from signature")
    bom=read_bom(read_regular(bundle/"support/image-bom.json",1024**2),novashop=True)
    require(bom["source_sha"]==source,"foreign BOM source")
    return expected

def produce(support,bundle,source):
    guard()
    require(not bundle.exists(),"new bundle required")
    bundle.mkdir(mode=0o700)
    import shutil,tempfile
    shutil.copytree(support,bundle/"support")
    files=support_hashes(bundle/"support")
    with tempfile.TemporaryDirectory(prefix="nova-blobs-") as work:
        root=Path(work)/"store"
        receipt=export(support/"image-bom.json",root,novashop=True)
        require(receipt["bom_sha256"]==files["image-bom.json"],"BOM mismatch")
        packed=pack(root,bundle/"images.tar",receipt["bom_sha256"],novashop=True)
    row,=json.loads(docker("inspect","novashop-oci-registry"))
    require(row["State"]["Running"] is True,"registry not running")
    engine=row["Image"]
    docker("tag",engine,BOOT)
    subprocess.run(["docker","image","save","--platform","linux/amd64","-o",str(bundle/"registry.tar"),BOOT],check=True,timeout=180)
    daemon=docker("info","--format","{{.ID}}")
    doc=statement(source,daemon,files,packed["archive_sha256"],
                  file_hash(bundle/"registry.tar",512*1024**2),engine)
    write_new(bundle/"distribution.json",canonical(doc))
    with tempfile.TemporaryDirectory(prefix="nova-key-") as work:
        key=Path(work)/"key.pem"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(key)],check=True)
        subprocess.run(["openssl","pkey","-in",str(key),"-pubout","-outform","DER","-out",str(bundle/"public.der")],check=True)
        subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(key),"-rawin","-in",str(bundle/"distribution.json"),"-out",str(bundle/"distribution.sig")],check=True)
    key_sha=sha(read_regular(bundle/"public.der",44))
    authenticate(bundle,key_sha,source,daemon)
    return {"producer_daemon_id":daemon,"key_sha":key_sha,"images":8,"blobs":packed["blobs"],"bytes":packed["bytes"]}

def consume(bundle,root,source,producer,key_sha):
    guard()
    require(docker("info","--format","{{.ID}}")!=producer,"independent engine required")
    require(docker("info","--format","{{.Swarm.LocalNodeState}}")=="inactive","fresh Swarm required")
    require(not root.exists(),"fresh destination required")
    doc=authenticate(bundle,key_sha,source,producer)
    # Negative signature control before any registry/container write.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="nova-sig-negative-") as tmp:
        altered=Path(tmp)/"bad.sig";raw=read_regular(bundle/"distribution.sig",64)
        write_new(altered,bytes([raw[0]^1])+raw[1:])
        try:authenticate(bundle,key_sha,source,producer,signature=altered)
        except ValueError:pass
        else:raise ValueError("altered signature accepted")
    root.mkdir(mode=0o700)
    import shutil
    shutil.copytree(bundle/"support",root/"support")
    bom_sha=doc["support_files"]["image-bom.json"]
    unpack(bundle/"images.tar",root/"store",doc["archive_sha256"],bom_sha,novashop=True)
    # Reject cached target references before restoring. No upstream image pull.
    bom=read_bom(read_regular(root/"support/image-bom.json",1024**2),novashop=True)
    for row in bom["images"].values():
        r=subprocess.run(["docker","image","inspect",row["reference"]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
        require(r.returncode!=0,"target reference already present")
    subprocess.run(["docker","image","load","-i",str(bundle/"registry.tar")],check=True,timeout=180)
    require(docker("image","inspect","--format","{{.Id}}",BOOT)==doc["registry_engine_image_id"],"registry image identity mismatch")
    subprocess.run(["docker","run","-d","--pull","never","--name","novashop-oci-registry","-p","127.0.0.1:15080:5000",BOOT],check=True,timeout=60)
    opener=build_opener(ProxyHandler({}))
    for _ in range(30):
        try:
            with opener.open("http://127.0.0.1:15080/v2/",timeout=2) as res:
                if res.status==200:break
        except OSError:pass
        time.sleep(1)
    else:raise ValueError("registry not ready")
    receipt=restore(root/"store",bom_sha,port=15080,novashop=True)
    require(receipt["manifests"]=={k:v["manifest_digest"] for k,v in bom["images"].items()},"manifest readback mismatch")
    for row in bom["images"].values():
        subprocess.run(["docker","pull",row["reference"]],check=True,timeout=240)
        require(docker("image","inspect","--format","{{.Id}}",row["reference"])==row["engine_image_id"],"restored engine image differs")
    require(support_hashes(root/"support")==doc["support_files"],"support changed")
    result={"classification":"NOVASHOP_SIGNED_LAB_IMPORT","result":"PASS","source_sha":source,
            "producer_daemon_id":producer,"consumer_daemon_id":docker("info","--format","{{.ID}}"),
            "public_key_sha256":key_sha,"archive_sha256":doc["archive_sha256"],"bom_sha256":bom_sha,
            "restore":receipt,"altered_signature_rejected":True,"fresh_target_references":True,
            "upstream_image_pull_performed":False,"network_isolation_attested":False,"production_authorized":False}
    write_new(root/"import-receipt.json",canonical(result))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("produce");a.add_argument("support",type=Path);a.add_argument("bundle",type=Path);a.add_argument("source")
    a=sub.add_parser("consume");a.add_argument("bundle",type=Path);a.add_argument("root",type=Path);a.add_argument("source");a.add_argument("producer");a.add_argument("key_sha")
    a=p.parse_args()
    r=produce(a.support,a.bundle,a.source) if a.mode=="produce" else consume(a.bundle,a.root,a.source,a.producer,a.key_sha)
    print(json.dumps(r,sort_keys=True))
