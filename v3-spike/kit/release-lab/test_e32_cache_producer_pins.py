import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from e32_cache_producer_pins import BRANCH, NAMES, REPOSITORY, REPOSITORY_ID, WORKFLOW, SOURCE, RUN
from e32_cache_producer_pins import read_json, verify

NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)
SHA = SOURCE


def digest(b):
    return "sha256:" + hashlib.sha256(b).hexdigest()


class PinsTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root = Path(self.home.name)
        repo = {"id": REPOSITORY_ID, "full_name": REPOSITORY}
        self.run = dict(id=RUN, head_sha=SHA, head_branch=BRANCH, path=WORKFLOW, event="push",
                        status="completed", conclusion="success", repository=repo,
                        head_repository=dict(repo))
        self.expected = {}
        self.rows = []
        for i, name in enumerate(NAMES):
            raw = b"PK fixture for test: " + name.encode()
            (self.root / (name + ".zip")).write_bytes(raw)
            self.expected[name] = dict(id=i + 1, size_in_bytes=len(raw), digest=digest(raw),
                                       expires_at="2026-12-20T20:18:20Z")
            self.rows.append(dict(self.expected[name], name=name, expired=False,
                                  workflow_run=dict(id=RUN, repository_id=REPOSITORY_ID,
                                                    head_repository_id=REPOSITORY_ID,
                                                    head_branch=BRANCH, head_sha=SHA)))
        self.listing = dict(total_count=2, artifacts=self.rows)
        self.pins = dict(source_sha=SHA, producer_checkout_sha=SHA, producer_run=RUN,
                         public_der_sha256=digest(b"key"), bom_sha256=digest(b"bom"),
                         content_tar_sha256=digest(b"tar"), artifacts=self.expected,
                         producer_daemon_id="12345678-9abc-4def-8abc-123456789abc")

    def verify(self, zip_dir=None):
        return verify(self.pins, self.run, self.listing, zip_dir=zip_dir, now=NOW)

    def test_metadata_and_bytes_are_separate_from_signature(self):
        meta = self.verify()
        checked = self.verify(self.root)
        self.assertEqual(meta["stage"], "METADATA_VERIFIED_ONLY")
        self.assertEqual(checked["stage"], "ZIP_BYTES_VERIFIED")
        self.assertFalse(checked["production_authorized"])
        self.assertFalse(checked["signature_verified"])
        self.assertEqual(checked["cold_receiver_tuple"][-1], RUN)

    def test_historical_branch_and_suffix_rejected(self):
        for branch in ("qa/v3-e32-cache-action-signed-20261207", "qa/v3-e32-cache-signed-20261206", BRANCH + "-extra", ""):
            with self.subTest(branch=branch):
                self.run["head_branch"] = branch
                with self.assertRaisesRegex(ValueError, "producer run"):
                    self.verify()

    def test_self_consistent_foreign_source_or_run_rejected(self):
        for source, run_id in (("1" * 40, RUN), (SOURCE, RUN + 1)):
            with self.subTest(source=source, run_id=run_id):
                self.pins.update(source_sha=source, producer_checkout_sha=source, producer_run=run_id)
                self.run.update(id=run_id, head_sha=source)
                for row in self.rows:
                    row["workflow_run"].update(id=run_id, head_sha=source)
                with self.assertRaisesRegex(ValueError, "checkout or run pin"):
                    self.verify(self.root)

    def test_foreign_checkout_or_fork_rejected(self):
        self.run["head_repository"]["id"] = 777
        with self.assertRaisesRegex(ValueError, "producer repository"):
            self.verify()
        self.run["head_repository"]["id"] = REPOSITORY_ID
        self.pins["producer_checkout_sha"] = "2" * 40
        with self.assertRaisesRegex(ValueError, "checkout"):
            self.verify()

    def test_replaced_artifact_origin_rejected_even_when_metadata_matches(self):
        self.rows[1]["workflow_run"]["id"] = 46
        with self.assertRaisesRegex(ValueError, "artifact origin"):
            self.verify()

    def test_duplicate_artifacts_and_unexpected_extras_rejected(self):
        self.rows[1]["name"] = self.rows[0]["name"]
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            self.verify()
        self.rows[1]["name"] = NAMES[1]
        self.listing["total_count"] = 3
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            self.verify()

    def test_expired_artifact_and_expiry_mismatch_rejected(self):
        self.rows[0]["expires_at"] = "2026-12-20T20:19:20Z"
        with self.assertRaisesRegex(ValueError, "metadata changed"):
            self.verify()
        self.expected[NAMES[0]]["expires_at"] = "2026-12-06T20:18:20Z"
        with self.assertRaisesRegex(ValueError, "expired"):
            self.verify()

    def test_zip_corruption_even_with_same_size_rejected(self):
        p = self.root / (NAMES[1] + ".zip")
        old = p.read_bytes()
        p.write_bytes(b"X" + old[1:])
        self.assertEqual(self.verify()["stage"], "METADATA_VERIFIED_ONLY")
        with self.assertRaisesRegex(ValueError, "ZIP digest"):
            self.verify(self.root)

    def test_zip_symlink_refused(self):
        path = self.root / (NAMES[1] + ".zip")
        moved = path.rename(self.root / "other.zip")
        path.symlink_to(moved)
        with self.assertRaises(OSError):
            self.verify(self.root)

    def test_duplicate_json_keys_and_tar_zip_confusion_rejected(self):
        path = self.root / "bad.json"
        path.write_text('{"producer_run":1,"producer_run":2}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            read_json(path)
        self.pins["content_tar_sha256"] = self.expected[NAMES[1]]["digest"]
        with self.assertRaisesRegex(ValueError, "TAR digest"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
