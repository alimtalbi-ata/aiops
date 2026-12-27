import unittest
from copy import deepcopy

from oci_partial import compose_partial, PARTIAL_PROFILE
from oci_transport import digest
from test_oci_update_plan import (
    inventory, raw, replace_image,
)


class PartialInventoryTests(unittest.TestCase):

    def setUp(self):
        self.base = inventory()
        target = deepcopy(self.base)

        replace_image(target, "enterprise-browser", 900)

        self.partial = {
            "schema_version": 1,
            "classification": PARTIAL_PROFILE,
            "base_bom_sha256": digest(raw(self.base)),
            "source_sha": "b" * 40,
            "images": {
                "enterprise-browser":
                    target["images"]["enterprise-browser"]
            },
            "production_authorized": False,
        }

    def build(self):
        return compose_partial(
            raw(self.base), raw(self.partial)
        )

    def test_one_image_delivery(self):
        r = self.build()
        self.assertEqual(len(self.partial["images"]), 1)
        self.assertEqual(len(r["images"]), 24)
        self.assertEqual(r["reused_count"], 23)
        self.assertEqual(r["replaced_count"], 1)

    def test_original_images_preserved(self):
        r = self.build()
        for role, row in self.base["images"].items():
            if role != "enterprise-browser":
                self.assertEqual(r["images"][role], row)

    def test_partial_provenance(self):
        r = self.build()
        self.assertEqual(
            r["provenance"]["enterprise-browser"][
                "origin_bom_sha256"
            ],
            digest(raw(self.partial)),
        )

    def test_wrong_base_refused(self):
        self.partial["base_bom_sha256"] = (
            "sha256:" + "0" * 64
        )
        with self.assertRaises(ValueError):
            self.build()

    def test_empty_update_refused(self):
        self.partial["images"] = {}
        with self.assertRaises(ValueError):
            self.build()

    def test_unknown_role_refused(self):
        self.partial["images"]["foreign"] = {}
        with self.assertRaises(ValueError):
            self.build()

    def test_invalid_image_refused(self):
        self.partial["images"]["enterprise-browser"][
            "manifest_digest"
        ] = "invalid"
        with self.assertRaises(ValueError):
            self.build()

    def test_unknown_field_refused(self):
        self.partial["signature_verified"] = True
        with self.assertRaises(ValueError):
            self.build()

    def test_production_authority_refused(self):
        self.partial["production_authorized"] = True
        with self.assertRaises(ValueError):
            self.build()

    def test_invalid_source_refused(self):
        self.partial["source_sha"] = "invalid"
        with self.assertRaises(ValueError):
            self.build()

    def test_deterministic(self):
        self.assertEqual(self.build(), self.build())

    def test_no_automatic_authority(self):
        r = self.build()
        for field in (
            "signature_verified",
            "qualification_verified",
            "installation_authorized",
            "activated",
            "production_authorized",
        ):
            self.assertFalse(r[field])


if __name__ == "__main__":
    unittest.main()
