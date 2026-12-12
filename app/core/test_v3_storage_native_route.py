"""Direct route contract; no real database or write."""
import os
import unittest
from unittest.mock import patch
import json

with patch.dict(os.environ,{"AIOPS_INTERNAL_TOKEN":"x"*32}):
    from core.main import noc_read_storage_selection

RID="RUN-2222222222222222"
TOKEN="Bearer "+"x"*32

class NativeStorageRoute(unittest.TestCase):
    def test_disabled_and_unauthenticated_never_read(self):
        with patch("core.v3_storage_lab_run_source.read_storage_selection") as read:
            with patch.dict(os.environ,{"AIOPS_V3_STORAGE_READBACK":"0","AIOPS_INTERNAL_TOKEN":"x"*32}):
                self.assertEqual(noc_read_storage_selection(RID,TOKEN).status_code,404)
            with patch.dict(os.environ,{"AIOPS_V3_STORAGE_READBACK":"1","AIOPS_INTERNAL_TOKEN":"x"*32}):
                self.assertEqual(noc_read_storage_selection(RID,"Bearer wrong").status_code,401)
                self.assertEqual(noc_read_storage_selection(RID,"Bearer é").status_code,401)
                self.assertEqual(noc_read_storage_selection("foreign",TOKEN).status_code,503)
            read.assert_not_called()

    def test_exact_native_reader_and_no_authorization(self):
        with patch.dict(os.environ,{"AIOPS_V3_STORAGE_READBACK":"1","AIOPS_INTERNAL_TOKEN":"x"*32}), \
             patch("core.v3_storage_lab_run_source.read_storage_selection",return_value={"run_id":RID}) as read:
            result=noc_read_storage_selection(RID,TOKEN)
            self.assertEqual(result.status_code,200)
            body=json.loads(result.body)
            self.assertEqual(body["selection"],{"run_id":RID})
            self.assertFalse(body["action_authorized"])
            self.assertFalse(body["production_authorized"])
            read.assert_called_once_with(RID)
            read.return_value={"run_id":"RUN-1111111111111111"}
            self.assertEqual(noc_read_storage_selection(RID,TOKEN).status_code,503)
