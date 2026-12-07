"""Read-only, two-pin comparison; never qualifies installed E17 or runs a fixture."""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

import yaml

PINS = (
    ("46e217695fb4fa7302ee7c742eb5ee01877f2d88",
     5519470, "096b366ea0fba7c7a21ffeabf3ed46505a6ebbc989175a304c0dd8757889fd94",
     "59a121f3a4f3f494da691b6a830c621eb30b4f6b0545a88e498800340e2429fc",
     "81021f78f51d75df615790773172b18a0df982286ca99cec82f5fefd15178e52"),
    ("559d6863cefb941b1b184ed08600509214844cbf",
     5519564, "5b6209cd13cede4de0574569f7d422db4366f522ff232c5d7694aa5ddcefc932",
     "3f2009cfc2d4e29b4cf07edb2ad48b409c4c5ade5765ceb1dea040120f10d455",
     "d081d056f4390742a0bcb4f287b1b2627a652e03669fd1816b970d3b7b543f3b"),
)
ROLES = {"postgres","core","twin","evidence","policy","temporal-postgres","temporal","e17-target"}
BINDINGS = {
    "bom_sha256": "bundle/enterprise-console-bom.json",
    "support_manifest_sha256": "bundle/console-distribution-manifest.json",
    "support_verifier_sha256": "proof/console-release-bind.py",
    "sbom_index_sha256": "proof/sbom/index.json",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def verified(path, pin):
    src, size, archive, der, bom = pin
    require(path.stat().st_size == size and sha(path.read_bytes()) == archive, "ZIP pin")
    with ZipFile(path) as z, tempfile.TemporaryDirectory() as work:
        require(len(z.namelist()) == len(set(z.namelist())) == 61 and z.testzip() is None, "ZIP entries")
        for name in ("manifest.json", "manifest.sig", "public.der"):
            (Path(work) / name).write_bytes(z.read("proof/auth/" + name))
        require(sha((Path(work) / "public.der").read_bytes()) == der, "key pin")
        r = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", "public.der",
                            "-keyform", "DER", "-rawin", "-in", "manifest.json", "-sigfile", "manifest.sig"],
                           cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=15, check=False)
        require(r.returncode == 0, "Ed25519 signature")
        statement = json.loads((Path(work) / "manifest.json").read_bytes())
        require(statement["source_sha"] == src and statement["bom_sha256"] == "sha256:" + bom
                and statement["classification"] == "V3_ENTERPRISE_CONSOLE_LAB_DISTRIBUTION"
                and statement["production_authorized"] is False, "signed scope")
        for key, name in BINDINGS.items():
            require(statement[key] == "sha256:" + sha(z.read(name)), key)
        inventory = json.loads(z.read(BINDINGS["bom_sha256"]))
        support = json.loads(z.read(BINDINGS["support_manifest_sha256"]))
        require(inventory["source_sha"] == support["source_sha"] == src
                and len(inventory["images"]) == 17 and ROLES <= inventory["images"].keys(), "inventory shape")
        for name in ("compose.yml","sql/poc-seed.sql"):
            require(support["files"][name] == sha(z.read("bundle/"+name)), "signed recipe input")
        return (inventory["images"], {k:support["files"][k] for k in ("compose.yml","sql/poc-seed.sql")},
                yaml.safe_load(z.read("bundle/compose.yml")))


def compare(old, new):
    (a, support_a, compose_a), (b, support_b, compose_b) = verified(old, PINS[0]), verified(new, PINS[1])
    require(compose_a.keys() == compose_b.keys()
            and all(compose_a[k] == compose_b[k] for k in compose_a if k != "services"),
            "changed top-level Compose configuration")
    sa, sb = compose_a["services"], compose_b["services"]
    require(sa.keys() == sb.keys(), "changed Compose services")
    for role in sa:
        require(all({k:v for k,v in spec.items() if k != "image"} ==
                    {k:v for k,v in peer.items() if k != "image"}
                    and spec["image"] == images[role]["reference"]
                    for spec, peer, images in ((sa[role], sb[role], a),(sb[role], sa[role], b))),
                "Compose configuration or signed image mismatch: " + role)
    keys = ("reference", "manifest_digest", "config_digest")
    def triple(row):
        return tuple(row[k] for k in keys)
    return {
        "classification":"E17_PREAPPROVAL_PACKAGE_DELTA_ONLY",
        "compose_services_with_different_image":sorted(k for k in sa if sa[k]["image"] != sb[k]["image"]),
        "unchanged_witness_roles":sorted(k for k in ROLES if triple(a[k])==triple(b[k])),
        "changed_witness_roles":sorted(k for k in ROLES if triple(a[k])!=triple(b[k])),
        "changed_signed_support":sorted(k for k in support_a if support_a[k]!=support_b[k]),
        "unchanged_signed_support":sorted(k for k in support_a if support_a[k]==support_b[k]),
        "runtime_qualified":False,
        "operational_operator_attested":False,
        "production_authorized":False,
    }


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("old",type=Path)
    p.add_argument("new",type=Path)
    a=p.parse_args()
    print(json.dumps(compare(a.old,a.new),sort_keys=True))
