"""Offline mutations of artificial receipts; no installed runtime is asserted."""
from copy import deepcopy
from pathlib import Path
import unittest
from bind_gamma_v2_status_acceptance import bind, OBS, COLD, pinned_document, FULL_ENTERPRISE_SERVICES

PINS=Path(__file__).resolve().parents[3]/".github/lab-pins/gamma-status-v2-8fd050c6.json"

class Acceptance(unittest.TestCase):
    def setUp(self):
        p=pinned_document(PINS)
        cold=dict(classification=COLD,result="PASS",source_sha=p["source_sha"],producer_run=p["producer_run"],
                  producer_daemon=p["producer_daemon_id"],receiver_daemon="receiver-fixture",bom_sha256=p["bom_sha256"],
                  archive_sha256=p["content_tar_sha256"],images=24,restored_manifests=24,application_containers_started=0,
                  signature_verified=True,support_verified=True,sbom_verified=True,runtime_qualified=False,
                  cold_install_qualified=False,product_build=False,production_authorized=False)
        dims={k:dict(reference=k+"@sha256:"+"a"*64,config_digest="sha256:"+"b"*64) for k in FULL_ENTERPRISE_SERVICES}
        images={k:{**v,"engine_image_id":"sha256:"+"c"*64} for k,v in dims.items()}
        obs=dict(classification=OBS,stage="fresh",http=200,source_sha=p["source_sha"],project="v3-v2-fixture",
                 daemon=cold["receiver_daemon"],gamma_container="d"*64,gamma_image=images["gamma"]["engine_image_id"],
                 snapshot_sha256="e"*64,collected_at="2026-12-11T12:00:00+00:00",
                 production_authorized=False,functional_qualification=False)
        self.args=(p,cold,images,dict(source_sha=p["source_sha"],images=dims),obs,{**obs,"stage":"expired","http":503})

    def test_exact_tuple(self):
        self.assertEqual(bind(*self.args)["result"],"PASS")

    def test_foreign_or_replaced_refused(self):
        for i,k,v in (
            (1,"producer_run",48478999083),(1,"bom_sha256","foreign"),(1,"signature_verified",False),
            (1,"receiver_daemon",self.args[1]["producer_daemon"]),(1,"restored_manifests",23),
            (4,"gamma_image","sha256:"+"f"*64),(5,"snapshot_sha256","0"*64),
            (5,"gamma_container","0"*64),(5,"http",200),(5,"functional_qualification",True),
        ):
            with self.subTest(index=i,key=k):
                args=deepcopy(self.args)
                args[i][k]=v
                with self.assertRaises(ValueError):
                    bind(*args)

    def test_missing_image_refused(self):
        args=deepcopy(self.args)
        del args[2]["gamma"]
        with self.assertRaises(ValueError):
            bind(*args)

if __name__=="__main__":
    unittest.main()
