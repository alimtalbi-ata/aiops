"""Synthetic V2 contract tests; no actual product BOM or registry claim."""
import copy
import unittest
from product_topology_candidate import RUNTIME, CAPABILITIES
from product_inventory_v2_candidate import validate

SHA="a"*40
PREFIX=frozenset({"registry.example.invalid/aiops"})
def fixtures():
    bom={"schema":2,"source_sha":SHA,"capabilities":dict(CAPABILITIES),"services":{}}
    proof={"schema":2,"source_sha":SHA,"images":{}}
    for i,name in enumerate(sorted(RUNTIME),1):
        image=f"registry.example.invalid/aiops/{name}@sha256:{i:064x}"
        bom["services"][name]={"image":image,"profile":"default","secrets":["LAB_TEST_SECRET"],
                "migration_owner":"application" if name=="core" else "orchestration" if name=="temporal" else None}
        proof["images"][name]={"image":image,"source":"synthetic fixture only","license":"synthetic fixture only",
                **{k:"b"*64 for k in ("registry_receipt_sha256","sbom_sha256","scan_receipt_sha256","signature_receipt_sha256")}}
    return bom,proof

class InventoryV2Tests(unittest.TestCase):
    def check(self,b,p,registries=PREFIX,source=SHA):
        return validate(b,p,approved_registries=registries,expected_source=source)
    def test_exact_inventory_never_qualifies_product(self):
        b,p=fixtures()
        r=self.check(b,p)
        self.assertEqual(r["runtime_services"],9)
        self.assertEqual(r["product_bom"],"NOT_QUALIFIED")
        for key in ("registry_verified","signature_verified","vulnerability_scan_verified","license_clearance_verified","runtime_qualified","production_authorized"):
            self.assertIs(r[key],False)
        self.assertEqual(r["operational_decision"],"DENY")
    def test_runtime_and_capability_mutations(self):
        for mutation in (
            lambda b:b["services"].pop("twin"),
            lambda b:b["services"].update(hitl=copy.deepcopy(b["services"]["gamma"])),
            lambda b:b["services"].update({"capacity-client":copy.deepcopy(b["services"]["worker"])}),
            lambda b:b["capabilities"].update(hitl="core"),
            lambda b:b["capabilities"].pop("hitl"),
            lambda b:b["services"]["gamma"].update(migration_owner="application"),
            lambda b:b["services"]["temporal"].update(migration_owner=None),
            lambda b:b["services"]["core"].update(profile="demo"),
            lambda b:b["services"]["core"].update(secrets=["password=123"]),
            lambda b:b["services"]["core"].update(secrets=["DUP","DUP"]),
            lambda b:b.update(schema=1),
            lambda b:b.update(schema=True),
            lambda b:b.update(source_sha="c"*40),
        ):
            with self.subTest(mutation=mutation):
                b,p=fixtures();mutation(b)
                with self.assertRaises(ValueError):self.check(b,p)
    def test_image_and_registry_mutations(self):
        for image in (
            "registry.example.invalid/aiops/core:latest",
            "registry.example.invalid/aiops-evil/core@sha256:"+"a"*64,
            "localhost/aiops/core@sha256:"+"a"*64,
            "127.0.0.1/aiops/core@sha256:"+"a"*64,
            "registry.example.invalid/aiops/../core@sha256:"+"a"*64,
            "registry.example.invalid/aiops/core@sha256:abc",
        ):
            b,p=fixtures();b["services"]["core"]["image"]=p["images"]["core"]["image"]=image
            with self.assertRaises(ValueError):self.check(b,p)
        for registries in (frozenset(),frozenset({"127.0.0.1/aiops"}),frozenset({"registry.local/aiops"}),frozenset({"registry.example.invalid/../aiops"}),{"registry.example.invalid/aiops"}):
            b,p=fixtures()
            with self.assertRaises(ValueError):self.check(b,p,registries)
    def test_provenance_mutations(self):
        for mutation in (
            lambda p:p.update(schema=1),
            lambda p:p.update(source_sha="c"*40),
            lambda p:p.update(verified=True),
            lambda p:p["images"].pop("gamma"),
            lambda p:p["images"]["core"].update(image="foreign"),
            lambda p:p["images"]["core"].update(license=" "),
            lambda p:p["images"]["core"].update(source=""),
            lambda p:p["images"]["core"].update(scan_receipt_sha256=None),
            lambda p:p["images"]["core"].update(signature_receipt_sha256="bad"),
            lambda p:p["images"]["core"].pop("sbom_sha256"),
        ):
            b,p=fixtures();mutation(p)
            with self.assertRaises(ValueError):self.check(b,p)

if __name__=="__main__":
    unittest.main()
