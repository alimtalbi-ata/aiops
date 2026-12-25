import unittest
from observed_scope import AdmissionDenied, authorize_observed_scope

RUN = "RUN-1234567890ABCDEF"
PRINCIPAL = {"subject": "operator-1", "tenant_id": "tenant-a", "verified": True}


class ObservedScopeTests(unittest.TestCase):
    def authorize(self, **changes):
        args = {"principal": dict(PRINCIPAL), "tenant_id": "tenant-a",
                "run_id": RUN, "run_owner_lookup": lambda rid: "tenant-a"}
        args.update(changes)
        return authorize_observed_scope(**args)

    def test_authorized_existing_run(self):
        self.assertEqual(self.authorize()["tenant_id"], "tenant-a")

    def test_unverified_foreign_or_unowned_rejected(self):
        cases = [
            {"principal": {**PRINCIPAL, "verified": False}},
            {"principal": {**PRINCIPAL, "tenant_id": "tenant-b"}},
            {"tenant_id": "tenant-b"},
            {"run_owner_lookup": lambda rid: "tenant-b"},
            {"run_owner_lookup": lambda rid: None},
            {"run_owner_lookup": None},
            {"run_id": "RUN-invalid"},
            {"principal": {"subject": "operator-1", "tenant_id": "tenant-a"}},
            {"principal": {**PRINCIPAL, "subject": ""}},
        ]
        for change in cases:
            with self.subTest(change=change):
                with self.assertRaises(AdmissionDenied):
                    self.authorize(**change)

    def test_lookup_exception_fails_closed(self):
        def broken(_):
            raise OSError("db offline")
        with self.assertRaises(AdmissionDenied):
            self.authorize(run_owner_lookup=broken)


if __name__ == "__main__":
    unittest.main()
