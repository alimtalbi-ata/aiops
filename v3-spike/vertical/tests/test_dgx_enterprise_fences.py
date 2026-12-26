import unittest

from ai_runtime import provider_pair
from dgx_fallback_router import lab_pair
from dual_model_advisory import DGX_ENDPOINT, DGX_MODEL


class EnterpriseFences(unittest.TestCase):

    def test_exact_lab_pair(self):
        a, c = lab_pair()
        self.assertEqual(
            provider_pair({"analyst": a, "critic": c}),
            (a, c),
        )

    def test_shared_dgx_is_not_independent(self):
        p = {
            "endpoint": DGX_ENDPOINT,
            "model": DGX_MODEL,
        }
        with self.assertRaises(ValueError):
            provider_pair({"analyst": p, "critic": p})

    def test_unknown_container_rejected(self):
        a, c = lab_pair()
        a = dict(a, endpoint=(
            "http://unknown:11434/v1/chat/completions"
        ))
        with self.assertRaises(ValueError):
            provider_pair({"analyst": a, "critic": c})

    def test_reversed_roles_rejected(self):
        a, c = lab_pair()
        with self.assertRaises(ValueError):
            provider_pair({"analyst": c, "critic": a})

    def test_forbidden_port_rejected(self):
        a, c = lab_pair()
        with self.assertRaises(ValueError):
            provider_pair(
                {"analyst": a, "critic": c},
                (11434,),
            )

    def test_unexpected_model_rejected(self):
        a, c = lab_pair()
        a = dict(a, model="unapproved-model")
        with self.assertRaises(ValueError):
            provider_pair({"analyst": a, "critic": c})


if __name__ == "__main__":
    unittest.main()
