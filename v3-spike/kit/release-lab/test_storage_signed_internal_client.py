from unittest import TestCase
from unittest.mock import patch
import json
from storage_signed_internal_client import probe,get,ROUTE

TOKEN="a"*64
def responses():
    return [(200,{"status":"ok","component":role,"private":"NOT_EXPORTED"}) for role in ("core","evidence","twin")]+[
            (401,{"detail":"invalid_noc_core_token"}),(503,{"detail":"storage_selection_unavailable"})]

class Tests(TestCase):
    def test_exact_five_reads(self):
        with patch("storage_signed_internal_client.get",side_effect=responses()) as request:
            out=probe(TOKEN)
        self.assertEqual(request.call_count,5)
        self.assertEqual([x.args for x in request.call_args_list],[
            ("core",810,"/health"),("evidence",812,"/health"),("twin",811,"/health"),
            ("core",810,ROUTE),("core",810,ROUTE,TOKEN)])
        self.assertEqual(out["health"],{"core":200,"evidence":200,"twin":200})
        self.assertNotIn(TOKEN,json.dumps(out))
        self.assertNotIn("NOT_EXPORTED",json.dumps(out))
    def test_reject_wrong_authority(self):
        for i,bad in enumerate([(200,{"status":"ok","component":"foreign"}),(503,{}),
                    (200,{"status":"ok","component":"foreign"}),(200,{}),(404,{})]):
            rows=responses()
            rows[i]=bad
            with patch("storage_signed_internal_client.get",side_effect=rows):
                with self.assertRaises(ValueError):probe(TOKEN)
    def test_refuse_arbitrary_endpoint(self):
        with patch("storage_signed_internal_client.HTTPConnection") as conn:
            for args in (("example.org",810,"/health"),("core",810,"/api/incidents"),
                         ("twin",811,ROUTE),("evidence",812,"/health",TOKEN)):
                with self.assertRaises(ValueError):get(*args)
            conn.assert_not_called()
        with self.assertRaises(ValueError):probe("short")
