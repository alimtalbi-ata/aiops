import unittest
from vcenter_critic_lab import inputs, check_claim, AdvisoryRejection


class Claim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.failed, cls.restored = [row[2] for row in inputs()]

    def test_refuse_false_agreement_and_wrong_citation(self):
        agree = dict(O001="HEALTHY", O002="UNAVAILABLE", O003="UNAVAILABLE", verdict="AGREE_CANDIDATE")
        self.assertEqual(check_claim(agree, self.failed), ("AGREE_CANDIDATE", []))
        with self.assertRaisesRegex(AdvisoryRejection, "CITATION_SET_MISMATCH"):
            check_claim(agree, self.restored)
        with self.assertRaisesRegex(AdvisoryRejection, "CRITIC_SELECTION"):
            check_claim(dict(agree, O003="HEALTHY"), self.restored)
        challenge = dict(agree, O003="HEALTHY", verdict="CHALLENGE_CANDIDATE")
        self.assertEqual(check_claim(challenge, self.restored), ("CHALLENGE_CANDIDATE", ["O003"]))
        with self.assertRaises(AdvisoryRejection):
            check_claim(dict(challenge, O002="HEALTHY", O003="UNAVAILABLE"), self.restored)

    def test_unknown_and_foreign(self):
        answer = dict(O001="HEALTHY", O002="UNAVAILABLE", O003="UNKNOWN", verdict="ABSTAIN")
        self.assertEqual(check_claim(answer, self.restored), ("ABSTAIN", []))
        with self.assertRaises(AdvisoryRejection):
            check_claim(dict(answer, O004="MATCH"), self.restored)
        with self.assertRaises(AdvisoryRejection):
            check_claim(dict(answer, verdict="AGREE_CANDIDATE"), self.failed)
