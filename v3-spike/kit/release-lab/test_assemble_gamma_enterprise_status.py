"""Check both assembled profiles before any image build or launch."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml
import assemble


class EnterpriseStatusProfile(unittest.TestCase):
    def test_only_named_bundle_contains_the_capability_and_hashes_compose(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kit = root / "kit"
            kit.mkdir()
            sql = root / "db" / "migrations"
            sql.mkdir(parents=True)
            for name in ("001_schema.sql","004_operational_model.sql","008_event_idempotency.sql",
                         *assemble.NAMED_SQL):
                (sql / name).write_text("-- synthetic assembly fixture\n")
            for name in ("poc-execution-receipts.sql","poc-seed.sql","poc-seed-expanded.sql",
                         "poc-seed-datacenter.sql","poc-temporal-boundary-smoke.py",
                         "poc-gamma-container-smoke.py","poc-image-bom.py"):
                (kit / name).touch()
            bom = root / "bom.json"
            digest = "sha256:" + "a"*64
            images = {name:{"reference":"127.0.0.1:15080/aiops-v3/"+name+"@"+digest,
                           "manifest_digest":digest,"config_digest":digest,"engine_image_id":digest,
                           "os":"linux","architecture":"amd64"} for name in assemble.SERVICES}
            bom.write_text(json.dumps({"classification":"DISPOSABLE_POC_IMAGE_BOM",
                        "production_authorized":False,"source_sha":"d"*40,"images":images}))
            for enabled in (False,True):
                with self.subTest(named=enabled), patch.object(assemble,"REPO",root), patch.object(assemble,"KIT",kit):
                    target = root / str(enabled)
                    assemble.main(bom,target,validate_v2=True,named_e17_schema=enabled)
                    raw = (target / "compose.yml").read_bytes()
                    gamma = yaml.safe_load(raw)["services"]["gamma"]
                    self.assertEqual(gamma["environment"].get("AIOPS_V3_GAMMA_ENTERPRISE_STATUS"),
                                     "1" if enabled else None)
                    self.assertEqual(gamma["ports"],["127.0.0.1:18080:18080"])
                    self.assertEqual(gamma["volumes"],["gamma-audit:/audit"])
                    self.assertEqual(gamma["image"],images["gamma"]["reference"])
                    receipt = json.loads((target / "manifest.json").read_text())
                    self.assertEqual(receipt["files"]["compose.yml"],hashlib.sha256(raw).hexdigest())
                    self.assertIs(receipt["production_authorized"],False)
