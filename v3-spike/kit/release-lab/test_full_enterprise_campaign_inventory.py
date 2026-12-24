import copy
import unittest
from full_enterprise_campaign_inventory import campaign_inventory, APPLIANCES, TECHNICAL
from oci_transport import BUSINESS_SERVICES

class CampaignInventoryTests(unittest.TestCase):
    def setUp(self):
        self.images = {k: {"reference": k, "config_digest": "config-"+k,
                           "engine_image_id": "engine-"+k}
                       for k in TECHNICAL | APPLIANCES | BUSINESS_SERVICES}
        self.bom = {"source_sha": "source", "production_authorized": False,
                    "images": copy.deepcopy(self.images)}
        identity = dict(source_sha="source", producer_run=123, receiver_daemon="receiver",
                        bom_sha256="bom", result="PASS", production_authorized=False)
        self.receipt = dict(identity, classification="V3_FULL_ENTERPRISE_COLD_OCI_READBACK_ONLY",
                            images=24, application_containers_started=0, signature_verified=True,
                            support_verified=True, sbom_verified=True, producer_daemon="producer")
        self.admission = dict(identity, classification="FULL_ENTERPRISE_APPLIANCE_ADMISSION_ONLY",
                              appliance_campaign_executed=False,
                              appliances={k: copy.deepcopy(self.images[k]) for k in APPLIANCES})
    def build(self):
        return campaign_inventory(self.bom, self.images, self.receipt, self.admission,
                                  "source", 123, "receiver", "bom")
    def test_exact_inventory(self):
        result = self.build()
        self.assertEqual(len(result["images"]), 13)
        self.assertEqual(set(result["appliances"]), APPLIANCES)
        self.assertFalse(result["campaign_executed"])
        self.assertFalse(result["production_authorized"])
    def test_reject_foreign_daemon(self):
        self.admission["receiver_daemon"] = "foreign"
        with self.assertRaises(ValueError):
            self.build()
    def test_reject_missing_image(self):
        self.images.pop("enterprise-owner")
        with self.assertRaises(ValueError):
            self.build()
    def test_reject_changed_appliance(self):
        self.images["enterprise-owner"]["engine_image_id"] = "foreign"
        with self.assertRaises(ValueError):
            self.build()
    def test_reject_started_receiver(self):
        self.receipt["application_containers_started"] = 1
        with self.assertRaises(ValueError):
            self.build()

if __name__ == "__main__":
    unittest.main()
