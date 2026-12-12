"""Only transport and fail-closed boundaries; no extra physical outage."""
import json
import os
import unittest
from unittest.mock import patch,Mock
from novashop_native_owner import NativeOwner,PREFIX

class OwnerTests(unittest.TestCase):
    def test_denials_before_effect(self):
        aid="LAB-"+"1"*32; rid="RUN-"+"A"*16; review="NRI-"+"2"*32
        tokens={"context":"a"*64,"read":"b"*64,"action":"c"*64}
        callbacks={k:Mock() for k in ("load","read_target","read_policy","connect","inspect_service","docker")}
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted"}):
            owner=NativeOwner(tokens=tokens,**callbacks)
        def call(method,path,role,body=b""):
            return owner.dispatch(method,PREFIX+path,"Bearer "+tokens[role],body)[0]
        body=json.dumps({"admission_id":aid,"admission_sha256":"f"*64,"workflow_id":rid,"temporal_run_id":"12345678-1234-1234-1234-123456789abc"}).encode()
        with patch("novashop_native_owner.apply_owner_effect") as effect:
            self.assertEqual(call("POST","restore","read",body),401)
            self.assertEqual(call("POST","restore","action",b'{"admission_id":"x","admission_id":"y"}'),409)
            self.assertEqual(call("GET","target","action"),401)
            self.assertEqual(call("GET","admission-input/"+review,"read"),401)
            self.assertEqual(call("POST","restore","action",body),409)
            effect.assert_not_called()
            callbacks["docker"].assert_not_called()
            callbacks["connect"].assert_not_called()
if __name__=="__main__":unittest.main()
