"""Verify E32 native submission binding; no Temporal server or network."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from worker import v3_boundary as boundary

RID="RUN-"+"A"*16
PIN="11111111-2222-4444-8888-111111111111"
ARGS=dict(admission_id="LAB-"+"a"*32,admission_sha256="b"*64,
          review_id="PAI-"+"c"*32,plan_sha256="d"*64)


class NativeSubmission(unittest.TestCase):
    def test_pins_native_execution_and_never_resubmits_on_missing_pin(self):
        for pin in (PIN,None,RID):
            with self.subTest(pin=pin), patch.object(boundary,"dependency_enabled",return_value=True), \
                 patch.object(boundary,"dependency_run"), patch.object(boundary,"ready",new_callable=AsyncMock) as ready:
                start=AsyncMock(return_value=SimpleNamespace(id=RID,result_run_id=pin))
                ready.return_value=SimpleNamespace(start_workflow=start)
                args=(RID,ARGS,"Bearer "+boundary.TOKEN)
                if pin==PIN:
                    result=asyncio.run(boundary.dependency_start(*args))
                    self.assertEqual(result["temporal_run_id"],PIN)
                    self.assertEqual(result["workflow_id"],RID)
                    self.assertFalse(result["production_authorized"])
                else:
                    with self.assertRaises(HTTPException) as exc:
                        asyncio.run(boundary.dependency_start(*args))
                    self.assertEqual(exc.exception.status_code,503)
                start.assert_awaited_once()
                self.assertEqual(start.call_args.kwargs["id"],RID)
                self.assertEqual(start.call_args.kwargs["id_reuse_policy"].name,"REJECT_DUPLICATE")
