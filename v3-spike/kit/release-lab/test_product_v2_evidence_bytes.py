"""Only the new byte binding is exercised; V2 structural tests are unchanged."""
import hashlib
from io import BytesIO
from types import SimpleNamespace
import unittest
from warnings import catch_warnings, simplefilter
from zipfile import ZipFile, ZipInfo

import product_v2_evidence_bytes as binding
import test_product_preflight_v2_draft as fixture_contract

raw = fixture_contract.raw


class EvidenceBytes(unittest.TestCase):
    def setUp(self):
        fixture = SimpleNamespace()
        fixture_contract.Contract.setUp(fixture)
        self.fx = fixture
        self.bom = raw(fixture.bom)
        self.fx.prov["bom_sha256"] = "sha256:" + hashlib.sha256(self.bom).hexdigest()
        self.rows = {}
        for role, record in fixture.prov["records"].items():
            for field, template in binding.FIELDS.items():
                name = template.format(role=role)
                data = raw({"synthetic": name})
                self.rows[name] = data
                record[field] = "sha256:" + hashlib.sha256(data).hexdigest()

    def check(self, rows, extra=None):
        data = BytesIO()
        with catch_warnings():
            simplefilter("ignore", UserWarning)
            with ZipFile(data, "w") as archive:
                for name, value in rows:
                    archive.writestr(name, value)
                if extra:
                    archive.writestr(*extra)
        with ZipFile(data) as archive:
            f = self.fx
            return binding.bind(self.bom, raw(f.prov), f.compose, f.source, f.pin, f.namespace, archive)

    def test_exact_bytes_are_not_registry_or_product_approval(self):
        report = self.check(self.rows.items())
        self.assertEqual(report["evidence_file_count"], 22)
        self.assertTrue(report["evidence_bytes_verified"])
        self.assertFalse(report["registry_verified"])
        self.assertFalse(report["production_authorized"])
        self.assertEqual(report["product_bom"], "NOT_QUALIFIED")

    def test_changed_receipt_and_exchanged_spdx_are_rejected(self):
        for name,value in (("registry/gamma.json", b"changed receipt"),
                           ("spdx/gamma.spdx.json", self.rows["spdx/core.spdx.json"])):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "digest mismatch"):
                self.check((self.rows | {name: value}).items())

    def test_missing_extra_and_duplicate_members_are_rejected(self):
        rows = list(self.rows.items())
        for entries,extra in ((rows[:-1],None), (rows,("../file", b"foreign")), (rows,rows[0])):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "evidence member"):
                self.check(entries, extra)

    def test_zip_symlink_is_rejected_even_when_bytes_match(self):
        name,value = next(iter(self.rows.items()))
        link = ZipInfo(name)
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        with self.assertRaisesRegex(ValueError, "unsafe"):
            self.check([(k,v) for k,v in self.rows.items() if k != name], (link,value))


if __name__ == "__main__":
    unittest.main()
