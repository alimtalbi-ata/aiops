from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock,patch
import json
import os
from test_storage_p2_twin_context import inputs,NOW
from storage_p2_twin_context import prepare
from storage_signed_internal_context_loader import private_storage_loader

BRIDGE=Path(os.environ["SIGNED_STORAGE_ROOT"])/"v3-spike/kit/san-sim/storage-p2-native-readback.mjs"

class Tests(TestCase):
    def fixture(self):
        r,b,g=inputs()
        response={"classification":"V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY",
            "selection":deepcopy(r["storage_binding"]),"production_authorized":False,
            "action_authorized":False,"tenant_acl_qualified":False}
        row={"evidence_id":r["evidence_ref"]["evidence_id"],"payload_hash":r["evidence_ref"]["payload_hash"]}
        return r,b,g,response,row
    def test_exact_join_and_real_signed_prepare(self):
        r,b,g,response,row=self.fixture()
        read=Mock(side_effect=[response,{"items":[row]},response,g])
        with patch("storage_signed_internal_context_loader.subprocess.run",return_value=Mock(stdout=json.dumps(r).encode(),stderr=b"")) as node:
            load=private_storage_loader(b,read,bridge=BRIDGE,clock=lambda:NOW)
            actual=load()
        rid=r["storage_binding"]["run_id"]
        self.assertEqual([x.args for x in read.call_args_list],[("CORE",rid),("EVIDENCE",rid),("CORE",rid),("TWIN",rid)])
        self.assertEqual(actual,(r,b,g))
        self.assertEqual(json.loads(node.call_args.kwargs["input"])["before"],r["storage_binding"])
        self.assertEqual(prepare(*actual,NOW)["wire"]["candidates"][0]["sample_values"],[1800])
    def test_changed_core_refused_before_bridge(self):
        r,b,g,response,row=self.fixture()
        other=deepcopy(response);other["selection"]["version"]=2
        read=Mock(side_effect=[response,{"items":[row]},other])
        with patch("storage_signed_internal_context_loader.subprocess.run") as node:
            with self.assertRaises(ValueError):private_storage_loader(b,read,bridge=BRIDGE,clock=lambda:NOW)()
            node.assert_not_called()
    def test_wrong_evidence_refused(self):
        r,b,g,response,row=self.fixture();row["payload_hash"]="f"*64
        read=Mock(side_effect=[response,{"items":[row]}])
        with patch("storage_signed_internal_context_loader.subprocess.run") as node:
            with self.assertRaises(ValueError):private_storage_loader(b,read,bridge=BRIDGE,clock=lambda:NOW)()
            node.assert_not_called()
    def test_foreign_topology_and_expiry_refused(self):
        from datetime import timedelta
        for stale in (False,True):
            r,b,g,response,row=self.fixture()
            if not stale:g["edges"].pop()
            read=Mock(side_effect=[response,{"items":[row]},response,g])
            with patch("storage_signed_internal_context_loader.subprocess.run",return_value=Mock(stdout=json.dumps(r).encode(),stderr=b"")):
                with self.assertRaises(ValueError):
                    private_storage_loader(b,read,bridge=BRIDGE,clock=lambda:NOW+timedelta(seconds=61 if stale else 0))()
