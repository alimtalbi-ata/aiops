import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from copy import deepcopy
import json
from test_storage_p2_twin_context import inputs
from storage_p2_native_loader import storage_loader

BRIDGE=Path(__file__).resolve().parents[1]/"kit/san-sim/storage-p2-native-readback.mjs"

class NativeLoaderTests(unittest.TestCase):
    def test_native_reads_are_bound_before_projection(self):
        r,b,g=inputs()
        response={"classification":"V3_NATIVE_STORAGE_CORE_SELECTION_LAB_ONLY",
            "selection":r["storage_binding"],"production_authorized":False,
            "action_authorized":False,"tenant_acl_qualified":False}
        row={"evidence_id":r["evidence_ref"]["evidence_id"],"payload_hash":r["evidence_ref"]["payload_hash"]}
        with patch("storage_p2_native_loader.get_json",return_value=response) as core, \
             patch("storage_p2_native_loader.get_ingestion_evidence",return_value={"items":[row]}) as evidence, \
             patch("storage_p2_native_loader.get",return_value=g) as twin, \
             patch("storage_p2_native_loader.subprocess.run",return_value=Mock(stdout=json.dumps(r).encode(),stderr=b"")) as node:
            load=storage_loader(18101,"x"*32,18102,18103,b,bridge=BRIDGE)
            self.assertEqual(load(),(r,b,g))
            self.assertEqual(core.call_count,2)
            evidence.assert_called_once_with(18102,r["storage_binding"]["run_id"])
            twin.assert_called_once_with(18103,"/api/twin/graph")
            self.assertEqual(json.loads(node.call_args.kwargs["input"])["before"],r["storage_binding"])
            bad=deepcopy(response)
            bad["selection"]["version"]=2
            core.side_effect=[response,bad]
            node.reset_mock()
            with self.assertRaises(ValueError):load()
            node.assert_not_called()
