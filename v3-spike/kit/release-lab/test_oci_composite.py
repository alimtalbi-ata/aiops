import unittest
from copy import deepcopy

from oci_composite import compose
from oci_transport import digest
from test_oci_update_plan import (
    inventory, raw, replace_image,
)


class CompositeTests(unittest.TestCase):

    def setUp(self):
        self.base = inventory()
        self.target = deepcopy(self.base)
        self.target["source_sha"] = "b" * 40

        replace_image(
            self.target, "enterprise-browser", 900
        )

    def build(self, roles=None):
        return compose(
            raw(self.base),
            raw(self.target),
            ["enterprise-browser"]
            if roles is None else roles,
        )

    def test_single_replacement(self):
        r = self.build()
        self.assertEqual(len(r["images"]), 24)
        self.assertEqual(r["reused_count"], 23)
        self.assertEqual(r["replaced_count"], 1)

    def test_unchanged_images_preserved(self):
        r = self.build()

        for role, image in self.base["images"].items():
            if role != "enterprise-browser":
                self.assertEqual(r["images"][role], image)

    def test_replacement_exact(self):
        r = self.build()
        self.assertEqual(
            r["images"]["enterprise-browser"],
            self.target["images"]["enterprise-browser"],
        )

    def test_original_provenance(self):
        r = self.build()
        p = r["provenance"]["core"]

        self.assertEqual(p["source_sha"], "a" * 40)
        self.assertEqual(
            p["origin_bom_sha256"],
            digest(raw(self.base)),
        )

    def test_new_provenance(self):
        r = self.build()
        p = r["provenance"]["enterprise-browser"]

        self.assertEqual(p["source_sha"], "b" * 40)
        self.assertEqual(
            p["origin_bom_sha256"],
            digest(raw(self.target)),
        )

    def test_rollback_reference_preserved(self):
        r = self.build()

        self.assertEqual(
            r["changes"][0]["previous"],
            self.base["images"]["enterprise-browser"][
                "manifest_digest"
            ],
        )

    def test_unselected_candidate_change_ignored(self):
        replace_image(self.target, "gamma", 901)

        r = self.build()

        self.assertEqual(
            r["images"]["gamma"],
            self.base["images"]["gamma"],
        )

    def test_unknown_role_refused(self):
        with self.assertRaises(ValueError):
            self.build(["unknown"])

    def test_duplicate_role_refused(self):
        with self.assertRaises(ValueError):
            self.build([
                "enterprise-browser",
                "enterprise-browser",
            ])

    def test_unchanged_replacement_refused(self):
        with self.assertRaises(ValueError):
            self.build(["core"])

    def test_empty_update_refused(self):
        with self.assertRaises(ValueError):
            self.build([])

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

    def test_deterministic(self):
        self.assertEqual(self.build(), self.build())

    def test_original_inventory_immutable(self):
        before = raw(self.base)
        self.build()
        self.assertEqual(raw(self.base), before)


if __name__ == "__main__":
    unittest.main()
