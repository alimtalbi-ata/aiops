import subprocess
import json
import zipfile
from pathlib import Path
import tempfile
import unittest
from lab_signature_audit import check_signature,archive_hash,verify_sidecars,exact_archive_members
from lab_product_gap_audit import digest,SERVICES

class LabSignatureTests(unittest.TestCase):
    def test_ephemeral_ed25519_and_mutations(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(p/"key.pem")],check=True,capture_output=True)
            subprocess.run(["openssl","pkey","-in",str(p/"key.pem"),"-pubout","-outform","DER","-out",str(p/"public.der")],check=True,capture_output=True)
            raw=b'{"production_authorized":false}'
            (p/"message").write_bytes(raw)
            subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(p/"key.pem"),"-rawin","-in",str(p/"message"),"-out",str(p/"signature")],check=True,capture_output=True)
            key=(p/"public.der").read_bytes();sig=(p/"signature").read_bytes()
            check_signature(raw,sig,key)
            for m,s,k in ((raw+b" ",sig,key),(raw,bytes([sig[0]^1])+sig[1:],key),(raw,sig,key[:-1]),(raw,sig[:-1],key)):
                with self.subTest(lengths=(len(m),len(s),len(k))),self.assertRaises(ValueError):
                    check_signature(m,s,k)
    def test_archive_digest_binding(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"archive.zip";p.write_bytes(b"fixture")
            archive_hash(p,digest(b"fixture"))
            for expected in ("sha256:"+"f"*64,"unverified"):
                with self.assertRaises(ValueError):archive_hash(p,expected)
    def test_detached_sidecar_content_binding(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);sha="a"*40
            def raw(obj):return json.dumps(obj,sort_keys=True).encode()
            def archive(name,entries):
                path=p/name
                with zipfile.ZipFile(path,"w") as z:
                    for key,data in entries.items():z.writestr(key,data)
                return path,digest(path.read_bytes())
            docs={name:raw({"spdxVersion":"SPDX-2.3","packages":[{"name":name}]}) for name in SERVICES}
            index=raw({"source_sha":sha,"production_authorized":False,"vulnerability_scan":"NOT_RUN",
                "images":{n:{"report_sha256":digest(d),"packages":1} for n,d in docs.items()}})
            payload=b"fixture support"
            support=raw({"classification":"V3_E17_RUNTIME_SUPPORT","source_sha":sha,"production_authorized":False,
                "files":{"fixture.py":{"sha256":digest(payload),"bytes":len(payload)}}})
            statement=raw({"source_sha":sha,"production_authorized":False,"sbom_index_sha256":digest(index),
                "support_manifest_sha256":digest(support)})
            subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(p/"key.pem")],check=True,capture_output=True)
            subprocess.run(["openssl","pkey","-in",str(p/"key.pem"),"-pubout","-outform","DER","-out",str(p/"public.der")],check=True,capture_output=True)
            (p/"message").write_bytes(statement)
            subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(p/"key.pem"),
                "-rawin","-in",str(p/"message"),"-out",str(p/"signature")],check=True,capture_output=True)
            entries={"auth/manifest.json":statement,"auth/manifest.sig":(p/"signature").read_bytes(),
                "auth/public.der":(p/"public.der").read_bytes(),"sbom/index.json":index}
            cold,_=archive("cold.zip",{"distribution-proof/"+k:v for k,v in entries.items()}|
                {"runtime-support/runtime-manifest.json":support})
            distribution={**entries,**{"sbom/"+n+".spdx.json":v for n,v in docs.items()}}
            support_entries={"runtime-manifest.json":support,"fixture.py":payload}
            d,dh=archive("d.zip",distribution);s,sh=archive("s.zip",support_entries)
            out=verify_sidecars(cold,d,s,sha,dh,sh)
            self.assertEqual((out["spdx_documents_verified"],out["support_files_verified"]),(11,1))
            self.assertFalse(out["payload_bytes_reverified"])
            for altered in ({**distribution,"sbom/core.spdx.json":docs["core"]+b" "},
                            {**distribution,"unexpected.txt":b"x"}):
                bad,bh=archive("bad.zip",altered)
                with self.assertRaises(ValueError):verify_sidecars(cold,bad,s,sha,bh,sh)
            bad,bh=archive("bad-support.zip",{**support_entries,"fixture.py":b"changed"})
            with self.assertRaises(ValueError):verify_sidecars(cold,d,bad,sha,dh,bh)
if __name__=="__main__":unittest.main()
