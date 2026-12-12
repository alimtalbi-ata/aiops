from unittest import TestCase
from unittest.mock import patch,MagicMock
from email.message import Message
import json
from storage_signed_internal_context_client import read
RID="RUN-"+"A"*16
TOKEN="a"*64
class Tests(TestCase):
    def fixture(self,doc,status=200):
        c=MagicMock()
        r=c.getresponse.return_value;r.status=status;r.headers=Message()
        raw=json.dumps(doc).encode();r.headers["Content-Length"]=str(len(raw));r.read.return_value=raw
        return c
    def test_exact_routes_and_auth(self):
        for op,host,port,path,doc in (
            ("CORE","core",810,"/api/noc/runs/"+RID+"/storage-selection",{"classification":"V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY","selection":{"run_id":RID},"production_authorized":False,"action_authorized":False,"tenant_acl_qualified":False}),
            ("EVIDENCE","evidence",812,"/api/evidence?run_id="+RID+"&limit=20",{"items":[{}]}),
            ("TWIN","twin",811,"/api/twin/graph",{"nodes":[],"edges":[]})):
            c=self.fixture(doc)
            with patch("storage_signed_internal_context_client.HTTPConnection",return_value=c) as connect:
                self.assertEqual(read({"operation":op,"run_id":RID,"token":TOKEN}),doc)
                connect.assert_called_once_with(host,port,timeout=5)
                method,url=c.request.call_args.args
                self.assertEqual((method,url),("GET",path))
                self.assertEqual(c.request.call_args.kwargs["headers"].get("Authorization"),"Bearer "+TOKEN if op=="CORE" else None)
    def test_refuse_arbitrary_scope(self):
        base={"operation":"CORE","run_id":RID,"token":TOKEN}
        with patch("storage_signed_internal_context_client.HTTPConnection") as c:
            for bad in ({**base,"operation":"POST"},{**base,"run_id":"../health"},{**base,"token":"short"},{**base,"path":"/api/incidents"}):
                with self.assertRaises(ValueError):read(bad)
            c.assert_not_called()
    def test_refuse_bad_response(self):
        for doc,status in (({"items":[]},200),({"items":[{},{}]},200),({"items":[{}]},503)):
            with patch("storage_signed_internal_context_client.HTTPConnection",return_value=self.fixture(doc,status)):
                with self.assertRaises(ValueError):read({"operation":"EVIDENCE","run_id":RID,"token":TOKEN})
