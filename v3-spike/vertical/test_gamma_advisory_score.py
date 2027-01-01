import unittest
from unittest.mock import patch

from gamma_advisory_score import assess, campaign, report


def agreement(row):
    check, = row["checks"]
    choice = dict(resource=check["resource"], metric=check["metric"],
                  observation_refs=check["signal_refs"])
    return dict(row, advisory=dict(projection_sha256=row["projection_sha256"],
                reason="THRESHOLD_COMPATIBILITY_ONLY",
                analyst=dict(choice, verdict="SELECT_CANDIDATE"),
                critic=dict(choice, verdict="AGREE_CANDIDATE")))


class AdvisoryScoreTests(unittest.TestCase):
    def test_denominators(self):
        rows = list(campaign())
        offline = report(rows)
        self.assertEqual(offline["outcomes"], {"NOT_RUN": 24})
        self.assertIsNone(offline["alignment_among_comparable"])
        targets = [agreement(r) for r in rows if r["expected_checks"]]
        self.assertEqual(report(targets)["outcomes"], {"ALIGNED": 24})
        targets[0]["advisory"]["analyst"]["metric"] = "request_timeout_rate"
        targets[1]["advisory"]["reason"] = "MODEL_ABSTAINED"
        targets[2]["advisory"]["reason"] = "MODEL_CHALLENGE"
        result = report(targets)
        self.assertEqual(result["outcomes"], dict(ALIGNED=21, OTHER_ALERT=1,
                         MODEL_ABSTAINED=1, MODEL_CHALLENGE=1))
        self.assertEqual(result["alignment_among_comparable"], 21/22)

    def test_binding(self):
        for role in ("analyst", "critic"):
            row = agreement(next(campaign()))
            row["advisory"][role]["observation_refs"] = []
            self.assertEqual(assess(row), "REFERENCE_MISMATCH")
            row["advisory"]["projection_sha256"] = "0"*64
            self.assertEqual(assess(row), "PROJECTION_MISMATCH")

    def test_unavailable(self):
        providers = {role: dict(model=role, endpoint=f"http://127.0.0.1:{port}/v1/chat/completions")
                     for role, port in (("analyst", 8101), ("critic", 8102))}
        with patch("dual_model_advisory.build_opener", side_effect=OSError):
            self.assertEqual(assess(next(campaign(providers))), "MODEL_REVIEW_INCOMPLETE")
