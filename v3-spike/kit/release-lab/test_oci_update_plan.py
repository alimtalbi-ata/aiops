import json
import unittest
from copy import deepcopy

from oci_transport import (
    FULL_ENTERPRISE_SERVICES,
    FULL_ENTERPRISE_PROFILE,
)
from oci_update_plan import plan


def sha(n):
    return "sha256:" + format(n, "064x")


def inventory():
    images = {}

    for i, role in enumerate(
        sorted(FULL_ENTERPRISE_SERVICES), 1
    ):
        images[role] = {
            "manifest_digest": sha(i),
            "config_digest": sha(i + 100),
            "engine_image_id": sha(i + 100),
            "reference": (
                "127.0.0.1:15080/aiops-v3/"
                + role + "@" + sha(i)
            ),
            "os": "linux",
            "architecture": "amd64",
        }

    return {
        "schema_version": 1,
        "classification": FULL_ENTERPRISE_PROFILE,
        "source_sha": "a" * 40,
        "production_authorized": False,
        "images": images,
    }


def raw(value):
    return json.dumps(
        value, sort_keys=True
    ).encode()


def replace_image(bom, role, n):
    row = bom["images"][role]
    row["manifest_digest"] = sha(n)
    row["config_digest"] = sha(n + 100)
    row["engine_image_id"] = sha(n + 100)
    row["reference"] = (
        "127.0.0.1:15080/aiops-v3/"
        + role + "@" + sha(n)
    )


class IncrementalOCIPlanTests(unittest.TestCase):

    def setUp(self):
        self.base = inventory()
        self.target = deepcopy(self.base)
        self.target["source_sha"] = "b" * 40

    def compare(self):
        return plan(raw(self.base), raw(self.target))

    def test_source_change_only(self):
        result = self.compare()
        self.assertEqual(result["changed_count"], 0)
        self.assertEqual(result["unchanged_count"], 24)

    def test_gamma_only(self):
        replace_image(self.target, "gamma", 900)
        result = self.compare()
        self.assertEqual(result["changed_count"], 1)
        self.assertEqual(result["unchanged_count"], 23)
        self.assertEqual(result["changed"][0]["role"], "gamma")

    def test_browser_only(self):
        replace_image(
            self.target, "enterprise-browser", 901
        )
        result = self.compare()
        self.assertEqual(result["changed_count"], 1)
        self.assertEqual(result["unchanged_count"], 23)

    def test_two_components(self):
        replace_image(self.target, "gamma", 900)
        replace_image(self.target, "worker", 901)
        result = self.compare()
        self.assertEqual(result["changed_count"], 2)
        self.assertEqual(result["unchanged_count"], 22)

    def test_missing_component_refused(self):
        del self.target["images"]["policy"]
        with self.assertRaises(ValueError):
            self.compare()

    def test_invalid_digest_refused(self):
        self.target["images"]["gamma"][
            "manifest_digest"
        ] = "invalid"
        with self.assertRaises(ValueError):
            self.compare()

    def test_production_authority_refused(self):
        self.target["production_authorized"] = True
        with self.assertRaises(ValueError):
            self.compare()

    def test_plan_never_activates(self):
        result = self.compare()
        self.assertFalse(result["activated"])
        self.assertFalse(result["signature_verified"])
        self.assertFalse(result["production_authorized"])
        self.assertTrue(result["qualification_required"])

    def test_deterministic_plan(self):
        self.assertEqual(self.compare(), self.compare())

    def test_inputs_preserved(self):
        before = raw(self.target)
        self.compare()
        self.assertEqual(raw(self.target), before)


if __name__ == "__main__":
    unittest.main()
