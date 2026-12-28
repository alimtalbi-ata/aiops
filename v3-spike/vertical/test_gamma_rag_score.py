import unittest
from gamma_rag_score import assess, contexts, report, unique


class RagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(contexts())
        cls.ctx = cls.cases[0]
        cls.answer = dict(root_cause="UNKNOWN", signals=cls.ctx["signals"], choice="D",
                          citation={k: cls.ctx["documents"][0][k] for k in ("id", "version", "sha256")})

    def test_batch(self):
        self.assertEqual(len(self.cases), 24)
        self.assertEqual(len({c["metric"] for c in self.cases}), 9)
        self.assertIsNone(report(self.cases, {})["aligned_per_submission"])
        result = report(self.cases, {self.ctx["case"]: self.answer,
                                     self.cases[1]["case"]: {"abstain": True}})
        self.assertEqual(result["outcomes"], dict(ALIGNED=1, ABSTAIN=1, NOT_RUN=22))
        self.assertEqual(result["aligned_per_submission"], .5)
        with self.assertRaises(ValueError):
            report(self.cases, {"foreign": self.answer})
        with self.assertRaises(ValueError):
            unique([("choice", "A"), ("choice", "D")])

    def test_unsupported(self):
        for change, outcome in [
            (dict(root_cause="IDENTITY"), "UNSUPPORTED_CAUSE"),
            (dict(signals=[]), "SIGNAL_MISMATCH"),
            (dict(choice="A"), "WRONG_CHECK"),
            (dict(action="restart"), "INVALID"),
        ]:
            self.assertEqual(assess(self.ctx, dict(self.answer, **change)), outcome)
        for change in (dict(version=True), dict(version=2), dict(sha256="0"*64), dict(id="other")):
            citation = dict(self.answer["citation"], **change)
            self.assertEqual(assess(self.ctx, dict(self.answer, citation=citation)), "CITATION_MISMATCH")

    def test_all_cases_have_one_valid_choice(self):
        for ctx in self.cases:
            citation = {k: ctx["documents"][0][k] for k in ("id", "version", "sha256")}
            scores = [assess(ctx, dict(self.answer, signals=ctx["signals"], citation=citation, choice=i))
                      for i in "ABCDEFGHI"]
            self.assertEqual(scores.count("ALIGNED"), 1)
