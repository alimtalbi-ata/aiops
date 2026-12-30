"""Exercise the existing OCI byte transport with explicitly isolated NovaShop scope."""
import json
import unittest
from oci_transport import NOVASHOP_PROFILE,NOVASHOP_SERVICES,read_bom,export,verify,digest
from oci_envelope import pack,unpack
from oci_import import restore
import test_oci_transport as transport
import test_oci_import as importer

def nova_bom(old):
    row=next(iter(old["images"].values()))
    return {**old,"classification":NOVASHOP_PROFILE,
            "images":{s:{**row,"reference":"127.0.0.1:15080/aiops-v3/"+s+"@"+row["manifest_digest"]}
                      for s in NOVASHOP_SERVICES}}

class NovaShopTransportTests(unittest.TestCase):
    def source(self):
        f=transport.TransportTests("test_roundtrip");f.setUp();self.addCleanup(f.doCleanups)
        old=f.bom_path.read_bytes()
        nova=nova_bom(json.loads(old));f.bom_path.write_bytes(transport.encoded(nova))
        return f,old,nova
    def test_scopes_and_exact_inventory(self):
        f,old,nova=self.source()
        with self.assertRaises(ValueError):read_bom(old,novashop=True)
        with self.assertRaises(ValueError):read_bom(f.bom_path.read_bytes())
        self.assertEqual(read_bom(f.bom_path.read_bytes(),novashop=True),nova)
        with self.assertRaises(ValueError):export(f.bom_path,f.bundle,f.server.server_port)
        self.assertEqual(f.requests,[])
        for mutation in ("extra","missing","wrong_ref","wrong_class"):
            changed=nova_bom(json.loads(old))
            if mutation=="extra":changed["images"]["foreign"]=changed["images"]["nova-api"]
            elif mutation=="missing":changed["images"].pop("nova-s3")
            elif mutation=="wrong_ref":changed["images"]["nova-s3"]["reference"]=changed["images"]["nova-api"]["reference"]
            else:changed["classification"]="DISPOSABLE_POC_E17_IMAGE_BOM"
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                read_bom(transport.encoded(changed),novashop=True)
    def test_export_and_envelope(self):
        f,_,_=self.source();r=export(f.bom_path,f.bundle,f.server.server_port,novashop=True)
        self.assertEqual((r["images"],r["blobs"],len(f.requests)),(8,3,3))
        self.assertEqual(r["classification"],"V3_NOVASHOP_CONTENT_EXPORT")
        sha=r["bom_sha256"]
        self.assertEqual(verify(f.bundle,sha,novashop=True),r)
        with self.assertRaises(ValueError):verify(f.bundle,sha)
        archive=f.root/"nova.tar";receipt=pack(f.bundle,archive,sha,novashop=True)
        with self.assertRaises(ValueError):unpack(archive,f.root/"wrong",receipt["archive_sha256"],sha)
        self.assertFalse((f.root/"wrong").exists())
        self.assertEqual(unpack(archive,f.root/"restored",receipt["archive_sha256"],sha,novashop=True),receipt)
        self.assertEqual(receipt["classification"],"V3_NOVASHOP_OCI_ENVELOPE")
    def test_restore_exact_registry_protocol(self):
        f=importer.RestoreTests("test_roundtrip");f.setUp();self.addCleanup(f.doCleanups)
        path=f.root/"image-bom.json"
        raw=transport.encoded(nova_bom(json.loads(path.read_bytes())));path.write_bytes(raw)
        sha=digest(raw)
        with self.assertRaises(ValueError):restore(f.root,sha,f.port)
        self.assertEqual(f.writes,0)
        r=restore(f.root,sha,f.port,novashop=True)
        self.assertEqual(set(r["manifests"]),NOVASHOP_SERVICES)
        self.assertEqual((len(f.items),f.writes),(24,40))
        self.assertEqual(r["classification"],"V3_NOVASHOP_CONTENT_RESTORE")
        with self.assertRaises(ValueError):restore(f.root,sha,f.port,novashop=True)
        self.assertEqual(f.writes,40)
if __name__=="__main__":unittest.main()
