from unittest import TestCase
from unittest.mock import Mock
import json
from storage_signed_review_models import verify_models,NAMES,PORTS
class Tests(TestCase):
    def test_exact_model_isolation_and_mutations(self):
        pinned=[{"id":str(i)*64,"image_id":"sha256:"+"a"*64} for i in (1,2)]
        def row(i):
            return {"Id":pinned[i]["id"],"Image":pinned[i]["image_id"],"State":{"Running":True},
                "HostConfig":{"Privileged":False,"PortBindings":{"11434/tcp":[{"HostIp":"127.0.0.1","HostPort":str(PORTS[i])}]}},
                "NetworkSettings":{"Networks":{"bridge":{}},"Ports":{"11434/tcp":[{"HostIp":"127.0.0.1","HostPort":str(PORTS[i])}]}}}
        def verify(change=None):
            rows=[row(0),row(1)]
            if change:change(rows[0])
            d=Mock(side_effect=["daemon",json.dumps([rows[0]]),json.dumps([rows[1]])])
            verify_models(d,"product_backend","daemon",pinned)
        verify()
        for change in (lambda r:r["NetworkSettings"]["Networks"].update(product_backend={}),
                       lambda r:r["HostConfig"]["PortBindings"]["11434/tcp"][0].update(HostIp="0.0.0.0"),
                       lambda r:r.update(Image="foreign"),lambda r:r["State"].update(Running=False)):
            with self.assertRaises(ValueError):verify(change)
