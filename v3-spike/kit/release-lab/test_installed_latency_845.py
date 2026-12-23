import unittest
from installed_latency_845 import signals, refs


class LatencyContract(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=str(n), kind=kind, source="gamma-demo", resource="NODE-CI-ROOT",
                          synthetic=True, tenant="synthetic-demo",
                          enterprise=dict(application_id="NODE-CI-ENT-APP-PAY",
                                          occurred_at=f"2026-01-01T09:00:{second}Z"))
                     for n,(kind,second) in enumerate(zip(("metric","metric","log","event"),("00","10","11","12")))]
        for row, phase, value in zip(self.rows, ("baseline","incident"), (40,160)):
            row["observation"] = dict(metric="latency_ms", phase=phase, value=value)

    def test_profile(self):
        signals(self.rows)

    def test_foreign(self):
        for changed in (dict(tenant="other"),dict(synthetic=False),dict(kind="event"),dict(id="0")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                signals(self.rows[:2]+[dict(self.rows[2], **changed)]+self.rows[3:])

    def test_measurement(self):
        self.rows[1]["observation"]["value"]=40
        with self.assertRaises(ValueError):
            signals(self.rows)

    def test_evidence(self):
        items = [dict(evidence_id=f"EVD-{i:016X}", payload_hash="a"*64) for i in range(4)]
        self.assertEqual(len(refs(items)),4)
        for group in (items[:-1], items+[items[0]], items[:3]+[items[0]], items[:3]+[dict(items[3],payload_hash="x")]):
            with self.assertRaises(ValueError):
                refs(group)


class ConvergedIdentityContract(unittest.TestCase):
    def test_exact_identity(self):
        from installed_latency_845 import (
            identity_allowed, SOURCE, BRANCH,
            CONVERGED_SOURCE, CONVERGED_RUN, CONVERGED_BRANCH,
        )
        self.assertTrue(identity_allowed(CONVERGED_SOURCE, CONVERGED_RUN, CONVERGED_BRANCH))
        self.assertTrue(identity_allowed(SOURCE, 50549280079, BRANCH))
        for identity in (
            (SOURCE, CONVERGED_RUN, CONVERGED_BRANCH),
            (CONVERGED_SOURCE, 50549280079, CONVERGED_BRANCH),
            (CONVERGED_SOURCE, CONVERGED_RUN, BRANCH),
            (CONVERGED_SOURCE, CONVERGED_RUN, "main"),
            (CONVERGED_SOURCE, CONVERGED_RUN, None),
        ):
            with self.subTest(identity=identity):
                self.assertFalse(identity_allowed(*identity))
