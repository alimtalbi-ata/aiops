import unittest

from oci_delta_stage import stage_component


class GammaStageFences(unittest.TestCase):

    def receipt(self):
        return {
            "result": "AUTHENTICATED_DELTA_CONTENT_ONLY",
            "replaced_roles": ["gamma"],
            "signature_verified": True,
            "base_signature_verified": True,
            "content_verified": True,
            "production_authorized": False,
            "activated": False,
        }

    def invoke(self, receipt=None, role="gamma",
               port=15083, partial=None):
        return stage_component(
            port,
            {},
            partial or {"images": {"gamma": {}}},
            {},
            receipt or self.receipt(),
            role=role,
        )

    def test_unknown_role(self):
        with self.assertRaises(ValueError):
            self.invoke(role="worker")

    def test_wrong_registry(self):
        with self.assertRaises(ValueError):
            self.invoke(port=15080)

    def test_unsigned(self):
        r=self.receipt()
        r["signature_verified"]=False
        with self.assertRaises(ValueError):
            self.invoke(receipt=r)

    def test_wrong_scope(self):
        r=self.receipt()
        r["replaced_roles"]=["enterprise-browser"]
        with self.assertRaises(ValueError):
            self.invoke(receipt=r)

    def test_multiple_roles(self):
        r=self.receipt()
        r["replaced_roles"]=["gamma","worker"]
        with self.assertRaises(ValueError):
            self.invoke(receipt=r)

    def test_production_authority(self):
        r=self.receipt()
        r["production_authorized"]=True
        with self.assertRaises(ValueError):
            self.invoke(receipt=r)

    def test_partial_scope_mismatch(self):
        with self.assertRaises(ValueError):
            self.invoke(
                partial={"images":{"gamma":{},"worker":{}}}
            )


if __name__ == "__main__":
    unittest.main()
