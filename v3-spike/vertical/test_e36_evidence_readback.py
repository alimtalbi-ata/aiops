import base64
import hashlib
import importlib.util
import json
import os
import sys
import types
import unittest

from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

RID = "RUN-" + "A" * 16
EID = "EVD-" + "B" * 16
TOKEN = "T" * 48

ROOT = Path(__file__).resolve().parents[2]

class E36ReadbackTests(unittest.TestCase):

    def setUp(self):
        self.payload = {"message": "Evidence GAMMA é" * 5000}
        self.raw = json.dumps(
            self.payload,
            sort_keys=True,
            separators=(",", ":")
        ).encode()

        self.digest = hashlib.sha256(self.raw).hexdigest()

        shared = types.ModuleType("shared")
        db = types.ModuleType("shared.db")
        ids = types.ModuleType("shared.ids")
        db.db = MagicMock()
        ids.new = MagicMock()

        modules = patch.dict(sys.modules, {
            "shared": shared,
            "shared.db": db,
            "shared.ids": ids
        })
        modules.start()
        self.addCleanup(modules.stop)

        env = patch.dict(os.environ, {
            "AIOPS_V3_E36_EVIDENCE_READBACK": "1",
            "AIOPS_INTERNAL_TOKEN": TOKEN
        })
        env.start()
        self.addCleanup(env.stop)

        spec = importlib.util.spec_from_file_location(
            "e36_evidence", ROOT / "app/evidence/main.py"
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

        self.query = MagicMock()
        self.query.fetchone.return_value = (
            {"run_id": RID, "synthetic": True},
            self.digest,
            self.payload
        )

        db.db.return_value.__enter__.return_value.execute.return_value = self.query

        self.client = TestClient(self.module.app)
        self.addCleanup(self.client.close)

        self.path = f"/internal/evidence/e36/{RID}/{EID}"
        self.headers = {"Authorization": "Bearer " + TOKEN}

    def read(self, **params):
        return self.client.get(
            self.path,
            headers=self.headers,
            params=params
        )

    def test_paginated_integrity(self):
        offset = 0
        result = bytearray()

        for _ in range(100):
            response = self.read(offset=offset, limit=16384)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.headers["cache-control"], "no-store"
            )
            self.assertLessEqual(len(response.content), 65536)

            page = response.json()

            self.assertEqual(page["run_id"], RID)
            self.assertEqual(page["evidence_id"], EID)
            self.assertEqual(page["payload_hash"], self.digest)
            self.assertEqual(page["offset"], offset)
            self.assertEqual(page["total_bytes"], len(self.raw))
            self.assertEqual(page["operational_decision"], "DENY")
            self.assertIs(page["production_authorized"], False)

            chunk = base64.b64decode(
                page["chunk_base64"], validate=True
            )
            self.assertLessEqual(len(chunk), 16384)
            result.extend(chunk)

            if page["complete"]:
                self.assertIsNone(page["next_offset"])
                break

            self.assertGreater(page["next_offset"], offset)
            self.assertEqual(
                page["next_offset"], offset + len(chunk)
            )
            offset = page["next_offset"]
        else:
            self.fail("Pagination did not terminate")

        self.assertEqual(bytes(result), self.raw)

    def test_disabled(self):
        os.environ["AIOPS_V3_E36_EVIDENCE_READBACK"] = "0"
        self.assertEqual(self.read().status_code, 404)
        self.module.db.assert_not_called()

    def test_unauthorized(self):
        self.assertEqual(
            self.client.get(self.path).status_code, 401
        )
        self.module.db.assert_not_called()

    def test_invalid_token(self):
        self.headers = {"Authorization": "Bearer invalid"}
        self.assertEqual(self.read().status_code, 401)
        self.module.db.assert_not_called()

    def test_foreign_run(self):
        self.query.fetchone.return_value = (
            {"run_id": "RUN-" + "C"*16, "synthetic": True},
            self.digest, self.payload
        )
        self.assertEqual(self.read().status_code, 409)

    def test_non_synthetic(self):
        self.query.fetchone.return_value = (
            {"run_id": RID, "synthetic": False},
            self.digest, self.payload
        )
        self.assertEqual(self.read().status_code, 409)

    def test_corrupted_payload(self):
        self.query.fetchone.return_value = (
            {"run_id": RID, "synthetic": True},
            self.digest, {"modified": True}
        )
        self.assertEqual(self.read().status_code, 409)

    def test_missing_evidence(self):
        self.query.fetchone.return_value = None
        self.assertEqual(self.read().status_code, 404)

    def test_invalid_bounds(self):
        for params in (
            {"offset": -1},
            {"limit": 0},
            {"limit": 16385},
            {"offset": 10485761}
        ):
            with self.subTest(params=params):
                self.assertEqual(
                    self.read(**params).status_code, 422
                )
        self.module.db.assert_not_called()

    def test_outside_payload(self):
        self.assertEqual(
            self.read(offset=len(self.raw)+1).status_code,
            416
        )

    def test_invalid_identifier(self):
        response = self.client.get(
            "/internal/evidence/e36/INVALID/" + EID,
            headers=self.headers
        )
        self.assertEqual(response.status_code, 422)
        self.module.db.assert_not_called()

    def test_oversized_payload(self):
        payload = {"data": "x" * 10485761}
        self.query.fetchone.return_value = (
            {"run_id": RID, "synthetic": True},
            self.digest, payload
        )
        self.assertEqual(self.read().status_code, 413)

if __name__ == "__main__":
    unittest.main(verbosity=2)
