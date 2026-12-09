"""Offline witness for signed support; live Docker observations are modeled."""
import argparse, hashlib, importlib, json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from e32_cache_receiver_overlay import ROLES


parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("support_zip",type=Path)
parser.add_argument("receiver_zip",type=Path)
cli=parser.parse_args()
SUPPORT, RECEIVER = cli.support_zip, cli.receiver_zip
support_digest = "be58eb7c85daf69f2c48593efd60ef102e2540c31211a339b39f277f460bb890"
receiver_digest = "005dc18f951d8ec8a84778059dcb16b8fc26d4ab7bfef7f16c086d131058ff65"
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
with TemporaryDirectory(dir=".") as name, verify_zip(SUPPORT,support_digest,76) as p, verify_zip(RECEIVER,receiver_digest,9) as r:
    root=Path(name).resolve()
    extract_support(p,root/"receiver-inbox")
    out=root/"full-receiver-proof";out.mkdir()
    for n in ("receipt.json","cold-images.json"):
        [entry]=[e for e in r.namelist() if PurePosixPath(e).name==n]
        (out/n).write_bytes(r.read(entry))
    sealed=json.loads((out/"cold-images.json").read_bytes())
    coldid="62dd6bbd-42a8-443a-8a1e-567bfd803341"
    refs={v["reference"]:v for v in sealed.values()}
    steps=[]
    tamper = False
    compose = root/"receiver-inbox/bundle/compose.yml"
    original = compose.read_bytes()
    def modeled_docker(*x):
        steps.append(x[:2])
        if x == ("info","--format","{{.ID}}"):
            if tamper and steps.count(("info","--format")) == 2:
                compose.write_bytes(original + b"\n# changed after admission\n")
            return coldid
        if x in (("container","ls","-aq"),("volume","ls","-q")): return ""
        if x[:2]==("image","inspect"):
            row=refs[x[2]]
            return json.dumps([dict(Id=row["engine_image_id"],Os="linux",Architecture="amd64",RepoDigests=[x[2]])])
        raise ValueError("unexpected command")
    proxy=SimpleNamespace(ROOT=root,SOURCE=cold.SOURCE,PRODUCER_RUN=cold.PRODUCER_RUN,
                          admit=cold.admit,docker=modeled_docker)
    # This is deliberately not a test of the actual live-runner/daemon guard.
    with patch.object(adapter,"require_isolated_ci"):
        result=adapter.full_overlay(args,proxy)
        require(result["classification"]=="E32_FULL_SIGNED_RECEIVER_LOCAL_OVERLAY_ONLY"
                and result["cold_preflight"]["images"]==24
                and result["cold_preflight"]["receiver_daemon"]==coldid
                and result["action_authorized"] is result["runtime_qualified"] is False
                and result["start_services"]==list(ROLES)
                and steps.count(("image","inspect"))==24,"bounded overlay result")
        tamper=True
        steps.clear()
        try: adapter.full_overlay(args,proxy)
        except ValueError as exc:
            require(str(exc)=="signed Compose changed after admission","wrong rejection")
        else: raise ValueError("altered Compose accepted")
        compose.write_bytes(original)
        tamper=False
        sig=root/"receiver-inbox/proof/auth/manifest.sig"
        data=sig.read_bytes()
        sig.write_bytes(bytes([data[0]^1])+data[1:])
        steps.clear()
        try: adapter.full_overlay(args,proxy)
        except ValueError:
            require(("image","inspect") not in steps,"signature precedes image observations")
        else: raise ValueError("altered signature accepted")
    summary=dict(classification="AUTHENTIC_SUPPORT_OFFLINE_OVERLAY_ONLY",
                 original_support_sha256=support_digest,receiver_proof_sha256=receiver_digest,
                 signed_support_pass=True, altered_signature_rejected=True, altered_compose_rejected=True, images=24,
                 docker_observations_modeled=True,runtime_qualified=False,action_authorized=False,
                 production_authorized=False)
    print(json.dumps(summary,sort_keys=True))
