"""Offline contract tests. These fixtures are not a live Docker qualification."""
from copy import deepcopy
import unittest
from e32_full_cold_metadata_preflight import (CLASSIFICATION, FULL_ENTERPRISE_SERVICES,
                                              validate_cold_readback)

def sha(ch):
    return "sha256:"+ch*64

def fixture():
    source = "a"*40
    bom = {}
    sealed = {}
    local = {}
    for i, role in enumerate(sorted(FULL_ENTERPRISE_SERVICES)):
        ref = f"lab/{role}@sha256:{i:064x}"
        bom[role] = {"reference": ref, "config_digest": sha("b")}
        image_id = f"sha256:{i+30:064x}"
        sealed[role] = {**bom[role], "engine_image_id": image_id}
        local[role] = {"Id": image_id, "Os": "linux", "Architecture": "amd64", "RepoDigests": [ref]}
    receipt = dict(classification=CLASSIFICATION, result="PASS", source_sha=source,
                   producer_run=123, producer_daemon="producer", receiver_daemon="cold",
                   bom_sha256=sha("d"), archive_sha256=sha("e"), images=24,
                   restored_manifests=24, application_containers_started=0, product_build=False,
                   signature_verified=True, support_verified=True, sbom_verified=True,
                   runtime_qualified=False, cold_install_qualified=False, production_authorized=False)
    return dict(receipt=receipt, admitted_bom={"source_sha": source, "production_authorized": False,
                    "images": bom}, sealed=sealed, live_images=local, source=source,
                producer_run=123, producer_daemon="producer", bom_digest=sha("d"),
                archive_digest=sha("e"), daemon_before="cold", daemon_after="cold",
                containers=[], volumes=[])

class TestColdMetadata(unittest.TestCase):
    def test_scoped_success(self):
        f=fixture()
        original=deepcopy(f)
        r=validate_cold_readback(**f)
        self.assertEqual(f,original)
        self.assertEqual(r["images"],24)
        self.assertIs(r["action_authorized"],False)
        self.assertIs(r["runtime_qualified"],False)
        self.assertIs(r["production_authorized"],False)

    def test_wrong_boundary(self):
        for key,value in {"daemon_after":"different","producer_daemon":"cold",
                          "containers":["even-stopped"],"volumes":["state"],
                          "producer_run":True,"bom_digest":"d"*64}.items():
            with self.subTest(key=key):
                f=fixture()
                f[key]=value
                with self.assertRaises(ValueError):
                    validate_cold_readback(**f)

    def test_invalid_receipts(self):
        for key,value in {"classification":"V3_ENTERPRISE_CONSOLE_COLD_RECEIVER","images":17,
                          "application_containers_started":False,"signature_verified":1,
                          "support_verified":False,"runtime_qualified":True,
                          "production_authorized":True,"archive_sha256":sha("f")}.items():
            with self.subTest(key=key):
                f=fixture()
                f["receipt"][key]=value
                with self.assertRaises(ValueError):
                    validate_cold_readback(**f)

    def test_foreign_roles_and_local_image(self):
        paths=[("sealed","enterprise-owner","engine_image_id",sha("c")),
               ("sealed","enterprise-owner","config_digest",sha("f")),
               ("live_images","enterprise-owner","Architecture","arm64"),
               ("live_images","enterprise-owner","RepoDigests",[])]
        for container,role,key,value in paths:
            with self.subTest(key=key):
                f=fixture()
                f[container][role][key]=value
                with self.assertRaises(ValueError):
                    validate_cold_readback(**f)
        f=fixture()
        f["sealed"]["foreign"]=f["sealed"].pop("enterprise-owner")
        with self.assertRaises(ValueError):
            validate_cold_readback(**f)

if __name__=="__main__":
    unittest.main()
