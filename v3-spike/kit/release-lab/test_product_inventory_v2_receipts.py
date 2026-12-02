"""Synthetic receipt bytes; no registry, signature or scan claim."""
import copy
import hashlib
import json
import unittest
from product_inventory_v2_receipts import bind_bytes,FIELDS
from test_product_inventory_v2_candidate import fixtures,PREFIX,SHA

def encoded(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
def h(raw):
    return hashlib.sha256(raw).hexdigest()

def corpus():
    bom,proof=fixtures();receipts={}
    for i,name in enumerate(sorted(bom["services"]),1):
        descriptor={"mediaType":"application/vnd.oci.image.config.v1+json",
                    "digest":"sha256:"+format(i,"064x"),"size":100}
        raw=encoded({"schemaVersion":2,"mediaType":"application/vnd.oci.image.manifest.v1+json",
                     "config":descriptor,"layers":[]})
        row=dict(zip(FIELDS,(raw,encoded({"spdxVersion":"SPDX-2.3","packages":[{"SPDXID":"SPDXRef-Example"}]}),
                             b"synthetic scan bytes "+name.encode(),b"synthetic signature bytes "+name.encode())))
        receipts[name]=row
        image=bom["services"][name]["image"].split("@")[0]+"@sha256:"+h(raw)
        bom["services"][name]["image"]=image
        proof["images"][name].update(image=image,**{k:h(v) for k,v in row.items()})
    return bom,proof,receipts

class ReceiptBindingTests(unittest.TestCase):
    def check(self,b,p,r):
        return bind_bytes(b,p,r,approved_registries=PREFIX,expected_source=SHA)
    def test_exact_bytes_never_grant_release(self):
        b,p,r=corpus();result=self.check(b,p,r)
        self.assertEqual(result["receipt_count"],36)
        self.assertTrue(result["manifest_digest_consistency"])
        self.assertTrue(result["receipt_byte_integrity"])
        for flag in ("registry_verified","signature_verified","vulnerability_scan_verified",
                     "license_clearance_verified","runtime_qualified","production_authorized"):
            self.assertIs(result[flag],False)
        self.assertEqual(result["product_bom"],"NOT_QUALIFIED")
    def test_byte_mutations_missing_and_swapped(self):
        for field in FIELDS:
            b,p,r=corpus();r["core"][field]+=b" "
            with self.assertRaises(ValueError):self.check(b,p,r)
        b,p,r=corpus();r.pop("twin")
        with self.assertRaises(ValueError):self.check(b,p,r)
        b,p,r=corpus();r["core"]["scan_receipt_sha256"]=r["gamma"]["scan_receipt_sha256"]
        with self.assertRaises(ValueError):self.check(b,p,r)
        b,p,r=corpus();r["core"]["signature_receipt_sha256"]=b""
        with self.assertRaises(ValueError):self.check(b,p,r)
    def test_rehashed_manifest_still_must_match_image(self):
        b,p,r=corpus()
        r["core"]["registry_receipt_sha256"]+=b" "
        p["images"]["core"]["registry_receipt_sha256"]=h(r["core"]["registry_receipt_sha256"])
        with self.assertRaises(ValueError):self.check(b,p,r)
    def test_invalid_manifest_even_with_matching_hash(self):
        for raw in (b'{"schemaVersion":2,"schemaVersion":2}',encoded({"schemaVersion":1}),
                    encoded({"schemaVersion":2,"mediaType":"foreign"}),
                    encoded({"schemaVersion":2,"mediaType":"application/vnd.oci.image.manifest.v1+json","config":{},"layers":[]})):
            b,p,r=corpus();r["core"]["registry_receipt_sha256"]=raw
            image=b["services"]["core"]["image"].split("@")[0]+"@sha256:"+h(raw)
            b["services"]["core"]["image"]=image
            p["images"]["core"].update(image=image,registry_receipt_sha256=h(raw))
            with self.assertRaises(ValueError):self.check(b,p,r)
    def test_rehashed_invalid_spdx(self):
        for raw in (b'{}',encoded({"spdxVersion":"SPDX-2.3","packages":[]}),
                    encoded({"spdxVersion":"SPDX-2.3","packages":[{"SPDXID":"SPDXRef-X"},{"SPDXID":"SPDXRef-X"}]})):
            b,p,r=corpus();r["core"]["sbom_sha256"]=raw;p["images"]["core"]["sbom_sha256"]=h(raw)
            with self.assertRaises(ValueError):self.check(b,p,r)

if __name__=="__main__":
    unittest.main()
