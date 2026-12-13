"""Only validate the new BOM profile and service alias mapping, no fake runtime PASS."""
import copy
import unittest
from novashop_oci_candidate import IMAGES,SERVICES,REGISTRY,overlay
class NovaShopOCIContract(unittest.TestCase):
    def fixture(self):
        return {"schema_version":1,"classification":"DISPOSABLE_NOVASHOP_IMAGE_BOM","source_sha":"a"*40,"production_authorized":False,
            "images":{name:{"reference":REGISTRY+"/aiops-v3/"+name+"@sha256:"+"b"*64,"manifest_digest":"sha256:"+"b"*64,
                "config_digest":"sha256:"+"c"*64,"engine_image_id":"sha256:"+"d"*64,"os":"linux","architecture":"amd64"} for name in IMAGES}}
    def test_exact_nine_services_eight_images(self):
        o=overlay(self.fixture(),"a"*40)
        self.assertEqual(set(o["services"]),set(SERVICES))
        self.assertEqual(len(o["services"]),9)
        self.assertEqual(len({x["image"] for x in o["services"].values()}),8)
        self.assertEqual(o["services"]["api"],o["services"]["s3-latency"])
    def test_refuse_mutation(self):
        changes=[lambda b:b.update(production_authorized=True),lambda b:b.update(classification="DISPOSABLE_POC_E17_IMAGE_BOM"),
                 lambda b:b.update(source_sha="f"*40),lambda b:b["images"].pop("nova-s3"),
                 lambda b:b["images"]["nova-s3"].update(reference="seaweedfs:latest"),
                 lambda b:b["images"]["nova-api"].update(architecture="arm64"),
                 lambda b:b["images"]["nova-api"].update(config_digest="sha256:"+"x"*64)]
        for change in changes:
            b=self.fixture();change(b)
            with self.subTest(change=change),self.assertRaises(ValueError):overlay(b,"a"*40)
if __name__=="__main__":unittest.main()
