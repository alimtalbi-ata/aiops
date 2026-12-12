"""Run the receiver on actual timed windows from the synthetic cache fixture."""
from copy import deepcopy
import unittest

from e32_probe_windows import CACHE, ProbeWindowBook
from lab_service_dependency_fixtures import DependencyFixture
from test_e32_probe_windows import PIN, envelope
from e32_receiver_probe_windows import digest, export


class TestReceiverWindows(unittest.TestCase):
    def test_exact_owner_and_join_only(self):
        with DependencyFixture(CACHE) as target:
            book=ProbeWindowBook(target)
            baseline=book.measure()
            target.inject()
            fault=book.measure()
            target.restore(target_id=target.target_id)
            after=book.measure()
            receipt=envelope(target,[baseline,fault,after],"RECOVERED")
            p=book.for_verify(receipt,**PIN)
            source=PIN["source_sha"]
            owner={"classification":"V3_E32_INDEPENDENT_CACHE_OWNER_ONLY","source_sha":source,
                   "production_authorized":False,"owner_verify":{"status":"MEASURED","verification":receipt},
                   "measurement_window_readback":{"result":"PASS","projection":p}}
            joined={"classification":"E32_CACHE_RECIPE_RECEIPTS_JOINED_ONLY",**PIN,
                    "target_id":target.target_id,"verify_record_sha256":receipt["record_sha256"],
                    "component_verdict":"RECOVERED","probe_successes":{"baseline":5,"incident":0,"after":5},
                    "production_authorized":False}
            self.assertEqual(export(owner,joined,source),p)
            for key,replacement in (("run_id","RUN-"+"D"*16),("source_sha","c"*40),
                    ("verify_record_sha256","d"*64),("target_id","e"*32)):
                with self.subTest(key=key),self.assertRaises(ValueError):
                    export(owner,{**joined,key:replacement},source)
            for field,value in (("started_at_utc","2000-01-01T00:00:00.000000000Z"),
                               ("probe_sha256","f"*64),("successes",0)):
                altered=deepcopy(p)
                altered["windows"][2][field]=value
                altered.pop("projection_sha256")
                altered["projection_sha256"]=digest(altered)
                invalid={**owner,"measurement_window_readback":{"result":"PASS","projection":altered}}
                with self.subTest(field=field),self.assertRaises(ValueError):
                    export(invalid,joined,source)
            old=dict(owner)
            del old["measurement_window_readback"]
            self.assertIsNone(export(old,joined,source))
