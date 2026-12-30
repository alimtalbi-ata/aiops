"""E36 standalone qualification: a model alias is not a digest pin."""
import unittest
from unittest.mock import patch
import e36_isolated_models as probe
from e36_backend import DIGEST

TAG_URL = probe.lab_pair("qwen35-9b-shared")[0]["endpoint"].split("/v1/")[0]+"/api/tags"
MODEL = "qwen3.5:9b"

def tagged(digest=DIGEST):
    return {"name": MODEL, "digest": "sha256:"+digest}

class InventoryPin(unittest.TestCase):
    def run_probe(self, inventories, routed):
        calls = iter(inventories)
        def read(url):
            if url == TAG_URL:
                return next(calls)
            if url == probe.DGX_MODELS:
                return {"data":[{"id":probe.DGX_MODEL}]}
            return {}
        with patch.object(probe, "read", side_effect=read), patch.object(probe, "check", return_value=True) as check:
            code = probe.main(not routed, routed)
            return code, [args.args[0] for args in check.call_args_list]

    def test_inventory_only_reports_pin_without_inference(self):
        for models, expected in (([tagged()], 0), ([], 1), ([tagged("0"*64)], 1),
                                 ([tagged(), tagged()], 1)):
            with self.subTest(models=models), patch.object(probe, "check") as check, \
                    patch.object(probe, "read", side_effect=lambda url: {"models": models} if url == TAG_URL else {}):
                self.assertEqual(probe.main(False), expected)
                check.assert_not_called()

    def test_bad_inventory_never_invokes_shared_model(self):
        for inventory in ({"models":[tagged("0"*64)]},
                          {"models":[{"name":MODEL}]},
                          {"models":[tagged(),tagged()]},
                          {"models":[tagged(),{"model":MODEL,"digest":DIGEST}]},
                          {"models":[dict(tagged(),model="qwen2.5:7b-instruct")]},
                          {"models":[{"name":MODEL,"digest":None}]},
                          {"models":None},
                          {}):
            for routed in (False,True):
                with self.subTest(inventory=inventory,routed=routed):
                    code, calls = self.run_probe([inventory], routed)
                    self.assertEqual(code,1)
                    self.assertEqual(calls, [] if routed else [(dict(endpoint=probe.DGX_ENDPOINT,model=probe.DGX_MODEL),)*2])

    def test_same_pin_before_after_is_accepted(self):
        for routed in (False,True):
            with self.subTest(routed=routed):
                code,calls=self.run_probe([{"models":[tagged()]},{"models":[tagged()]}],routed)
                self.assertEqual(code,0)
                self.assertEqual(calls[-1],probe.lab_pair("qwen35-9b-shared"))

    def test_changed_pin_after_pair_cannot_qualify(self):
        for routed in (False,True):
            for after in ({"models":[tagged("0"*64)]}, {}, {"models":[tagged(),tagged()]}):
                with self.subTest(routed=routed,after=after):
                    code,calls=self.run_probe([{"models":[tagged()]},after],routed)
                    self.assertEqual(code,1)
                    self.assertEqual(calls[-1],probe.lab_pair("qwen35-9b-shared"))

if __name__ == "__main__":
    unittest.main()
