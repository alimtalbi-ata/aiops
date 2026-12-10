"""Offline retained E17 tests; no Docker, network or real OCI writes."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import full_enterprise_producer_pins as gate
import full_enterprise_receiver_stage as receiver


class RetainedDelivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.files = home / "archives"
        self.root = home / "root"
        self.files.mkdir(mode=0o700)
        self.root.mkdir(mode=0o700)
        self.expired = datetime(2030, 1, 1, tzinfo=timezone.utc)
        self.pins = {
            "source_sha": gate.NAMED_SOURCE, "producer_checkout_sha": gate.NAMED_SOURCE,
            "public_der_sha256": "sha256:" + "a" * 64,
            "producer_daemon_id": "01800000-0000-0000-0000-000000000001",
            "bom_sha256": "sha256:" + "b" * 64, "content_tar_sha256": "sha256:" + "c" * 64,
            "producer_run": gate.NAMED_RUN, "artifacts": {},
        }
        paths = {
            gate.NAMES[0]: (
                "proof/auth/manifest.json", "proof/auth/manifest.sig", "proof/auth/public.der",
                "proof/receipt.json", "bundle/full-enterprise-bom.json",
                "bundle/enterprise-console-bom.json", "bundle/business-addon-bom.json",
                "bundle/console-distribution-manifest.json"),
            gate.NAMES[1]: ("content.tar",),
        }
        parent = {"id": gate.NAMED_RUN, "repository_id": gate.REPOSITORY_ID,
                  "head_repository_id": gate.REPOSITORY_ID, "head_branch": gate.NAMED_PRODUCER,
                  "head_sha": gate.NAMED_SOURCE}
        self.listing = {"total_count": 2, "artifacts": []}
        for num, name in enumerate(gate.NAMES, 1):
            f = self.files / (name + ".zip")
            with zipfile.ZipFile(f, "w") as archive:
                for entry in paths[name]:
                    archive.writestr(entry, "synthetic fixture")
            b = f.read_bytes()
            row = {"id": num, "size_in_bytes": len(b),
                   "digest": "sha256:" + hashlib.sha256(b).hexdigest(),
                   "expires_at": "2026-01-01T00:00:00Z"}
            self.pins["artifacts"][name] = row
            self.listing["artifacts"].append(dict(row, name=name, expired=False,
                                                   workflow_run=parent))
        repo = {"id": gate.REPOSITORY_ID, "full_name": gate.REPOSITORY}
        self.run = {"id": gate.NAMED_RUN, "head_sha": gate.NAMED_SOURCE,
                    "head_branch": gate.NAMED_PRODUCER, "path": gate.WORKFLOW,
                    "event": "push", "run_attempt": 1, "status": "completed",
                    "conclusion": "success", "repository": repo, "head_repository": repo}
        canonical = json.dumps(self.pins, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        anchor = patch.object(gate, "RETAINED_NAMED_PINS_SHA256",
                              hashlib.sha256(canonical.encode()).hexdigest())
        anchor.start()
        self.addCleanup(anchor.stop)

    def verify(self, **kw):
        opts = dict(zip_dir=self.files, now=self.expired, named_e17=True, retained=True)
        opts.update(kw)
        return gate.verify(self.pins, self.run, self.listing, **opts)

    def test_retained_originals_stage_after_expiry_without_claiming_signature(self):
        with self.assertRaisesRegex(ValueError, "expired"):
            self.verify(retained=False)
        out = self.verify()
        self.assertEqual(out["stage"], "ZIP_BYTES_VERIFIED")
        self.assertIs(out["retained_originals"], True)
        self.assertIs(out["signature_verified"], False)
        self.assertIs(out["production_authorized"], False)
        staged = receiver.stage(self.pins, self.run, self.listing,
                                self.files, self.root, named_e17=True, retained=True)
        self.assertEqual(out, staged)
        self.assertEqual((self.root / "receiver-archive/content.tar").read_text(),
                         "synthetic fixture")
        with self.assertRaisesRegex(ValueError, "already staged"):
            receiver.stage(self.pins, self.run, self.listing,
                           self.files, self.root, named_e17=True, retained=True)

    def test_new_receiver_only_created_after_both_originals_extract(self):
        target = self.root / "new"

        def run():
            return receiver.stage(self.pins, self.run, self.listing, self.files, target,
                                  named_e17=True, retained=True, new_receiver=True)

        oci = self.files / (gate.NAMES[1] + ".zip")
        original = oci.read_bytes()
        oci.unlink()
        with self.assertRaises(FileNotFoundError):
            run()
        self.assertEqual(list(self.root.iterdir()), [])
        oci.write_bytes(original[:-1] + bytes((original[-1] ^ 1,)))
        with self.assertRaises(ValueError):
            run()
        self.assertEqual(list(self.root.iterdir()), [])
        oci.write_bytes(original)
        extract = receiver.extract

        def no_space_after_support(src, dest, *, oci):
            if oci:
                raise OSError(28, "No space left on device")
            extract(src, dest, oci=oci)

        with patch.object(receiver, "extract", side_effect=no_space_after_support):
            with self.assertRaises(OSError):
                run()
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(run()["stage"], "ZIP_BYTES_VERIFIED")
        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        with self.assertRaisesRegex(ValueError, "new receiver path required"):
            run()
        self.assertEqual(set(target.iterdir()), {target / "receiver-inbox", target / "receiver-archive"})

    def test_retained_refuses_metadata_only_and_other_profiles(self):
        for opts in ({"zip_dir": None}, {"named_e17": False}):
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, "requires named E17"):
                self.verify(**opts)

    def test_retained_refuses_changed_pins_and_invalid_acquisition_snapshot(self):
        saved = deepcopy(self.pins)
        self.pins["public_der_sha256"] = "sha256:" + "d" * 64
        with self.assertRaisesRegex(ValueError, "reviewed pins"):
            self.verify()
        self.pins = saved
        self.listing["artifacts"][0]["expired"] = True
        with self.assertRaisesRegex(ValueError, "artifact metadata changed"):
            self.verify()

    def test_retained_refuses_altered_zip_and_leaves_stage_empty(self):
        f = self.files / (gate.NAMES[1] + ".zip")
        data = bytearray(f.read_bytes())
        data[-1] ^= 1
        f.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "ZIP digest"):
            receiver.stage(self.pins, self.run, self.listing,
                           self.files, self.root, named_e17=True, retained=True)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
