"""Offline witness for signed support; live Docker observations are modeled."""
import argparse, hashlib, importlib, json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

PARENT = "b0691e62405cdc6b8e837b3f0bb301e2f98c493b"
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("support_zip",type=Path)
parser.add_argument("receiver_zip",type=Path)
cli=parser.parse_args()
SUPPORT, RECEIVER = cli.support_zip, cli.receiver_zip
support_digest = "be58eb7c85daf69f2c48593efd60ef102e2540c31211a339b39f277f460bb890"
receiver_digest = "abead9fe16d720a81671875cc1fa87bfb1fc9d9c886044cff73430fa5ba58450"
def require(ok, message):
    if not ok: raise ValueError(message)
def verify_zip(path,want,n):
    require(hashlib.sha256(path.read_bytes()).hexdigest()==want, "archive digest")
    z=ZipFile(path)
    require(len(z.infolist())==n and len(set(z.namelist()))==n and
            sum(x.file_size for x in z.infolist())<70*1024**2 and z.testzip() is None,"archive shape")
    return z
def extract_support(z,dest):
    for entry in z.infolist():
        n=PurePosixPath(entry.filename)
        require(not n.is_absolute() and ".." not in n.parts and len(n.parts)>1
                and n.parts[0] in ("proof","bundle") and not entry.is_dir(),"stray entry")
        p=dest.joinpath(*n.parts)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(z.read(entry))
cold = importlib.import_module("full-enterprise-cold-oci")
adapter = importlib.import_module("e32-full-cold-readback")
args=SimpleNamespace(key_sha="sha256:6e0484496aab7b7366665bd78d9108e54ae7a6de49ffd292544b26a651457cd3",
 producer_daemon="f2fc19b1-b50b-4211-8947-c720beb255cc",
 bom_sha="sha256:c0bf8404d11c6513892cfee833e40be5fe0698a4fa1e02375525453dcd42503d",
 archive_sha="sha256:e00a66062a8f5c9edb1bc65e2a93da910cb141a15bba761e542b88cf71e3217b")
with TemporaryDirectory(dir=".") as name, verify_zip(SUPPORT,support_digest,76) as p, verify_zip(RECEIVER,receiver_digest,25) as r:
    root=Path(name).resolve()
    extract_support(p,root/"receiver-inbox")
    out=root/"full-receiver-proof";out.mkdir()
    for n in ("receipt.json","cold-images.json"):
        [entry]=[e for e in r.namelist() if PurePosixPath(e).name==n]
        (out/n).write_bytes(r.read(entry))
    sealed=json.loads((out/"cold-images.json").read_bytes())
    coldid="acb7f369-41c8-4062-8ac1-b3c28ca0e20b"
    refs={v["reference"]:v for v in sealed.values()}
    steps=[]
    def modeled_docker(*x):
        steps.append(x[:2])
        if x == ("info","--format","{{.ID}}"): return coldid
        if x in (("container","ls","-aq"),("volume","ls","-q")): return ""
        if x[:2]==("image","inspect"):
            row=refs[x[2]]
            return json.dumps([dict(Id=row["engine_image_id"],Os="linux",Architecture="amd64",RepoDigests=[x[2]])])
        raise ValueError("unexpected command")
    proxy=SimpleNamespace(ROOT=root,SOURCE=cold.SOURCE,PRODUCER_RUN=cold.PRODUCER_RUN,
                          admit=cold.admit,docker=modeled_docker)
    # This is deliberately not a test of the actual live-runner/daemon guard.
    with patch.object(adapter,"require_isolated_ci"):
        result=adapter.readback(args,proxy)
        require(result["images"]==24 and result["action_authorized"] is False
                and steps.count(("image","inspect"))==24,"bounded preflight result")
        (root/"result.json").write_text(json.dumps(result,sort_keys=True))
        sig=root/"receiver-inbox/proof/auth/manifest.sig"
        data=sig.read_bytes()
        sig.write_bytes(bytes([data[0]^1])+data[1:])
        steps.clear()
        try: adapter.readback(args,proxy)
        except ValueError:
            require(("image","inspect") not in steps,"signature precedes image observations")
        else: raise ValueError("altered signature accepted")
    summary=dict(classification="AUTHENTIC_SUPPORT_OFFLINE_CONTRACT_ONLY",adapter_commit=PARENT,
                 original_support_sha256=support_digest,receiver_proof_sha256=receiver_digest,
                 signed_support_pass=True, altered_signature_rejected=True, images=24,
                 docker_observations_modeled=True,runtime_qualified=False,action_authorized=False,
                 production_authorized=False)
    print(json.dumps(summary,sort_keys=True))
