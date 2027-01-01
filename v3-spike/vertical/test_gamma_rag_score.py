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


class RecordedReplayTests(unittest.TestCase):
    def setUp(self):
        from gamma_rag_score import cmdb_report
        self.score = cmdb_report
        self.case = dict(run_id="r", scenario_id="s", binding_sha256="b",
                         target="check", required={"base", "incident"},
                         wire=dict(signals={"base": {}, "incident": {}, "log": {}},
                                   choices={"check": "guide", "other": "alternative"}))
        self.cases = {"full": self.case, "masked": dict(self.case, target=None, required=set(),
                      wire=dict(self.case["wire"], signals={}))}
        self.answer = dict(root_cause="UNKNOWN", signals=["base", "incident"], choice="check")

    def test_replay_priorities_count_distinct_runs_and_keep_missing_unpaired(self):
        from gamma_rag_score import cmdb_campaign
        cases, answers = {}, {}
        for run in ("r1", "r2", "r3"):
            for key, case in self.cases.items():
                cases[run+key] = dict(case, run_id=run)
            answers[run+"full"] = dict(ANALYST=dict(self.answer, choice="other"),
                                       CRITIC=dict(self.answer, choice="other"))
        answers["r3full"] = {"ANALYST": dict(self.answer, root_cause="unsupported")}
        current = self.score(cases, answers)
        for key, row in current["results"].items():
            row["condition"] = "FULL" if key.endswith("full") else "MASKED"
        result = cmdb_campaign(current, None, {"r1", "r2", "r3"}, {"s":"storage"})
        self.assertEqual(result["ranking"][0]["runs"], ["r1", "r2"])
        self.assertEqual(result["replay_queue"], ["r3", "r1", "r2"])
        self.assertEqual([r["priority"] for r in result["runs"]], ["UNSUPPORTED", "RECURRING", "RECURRING"])
        self.assertEqual(result["families"]["storage"]["paired"], 0)
        baseline = self.score(cases, {"r1masked":{"ANALYST": {"abstain": True}}})
        subset = cmdb_campaign(current, baseline, {"r1"}, {"s":"storage"})
        self.assertEqual(subset["runs"][0]["priority"], "ERROR")
        self.assertEqual(subset["families"]["storage"]["regressed"], 0)
        self.assertEqual(subset["families"]["storage"]["masked"], 0)

    def test_saved_campaign_only_selects_bound_runs(self):
        from gamma_rag_score import saved_run_scope
        row = dict(run_id="r", scenario_id="s", binding_sha256="b", correct=999)
        saved = dict(schema="gamma.saved-campaign.v1", environment="LAB", operational_decision="DENY",
                     production_authorized=False, action_authorized=False, inference_performed=False,
                     root_cause="UNKNOWN", l4="HOLD", runs=[row])
        self.assertEqual(saved_run_scope(self.cases, saved), {"r"})
        for invalid in [None, dict(saved, runs=[]), dict(saved, runs=[row, row]),
                        dict(saved, runs=[dict(row, binding_sha256="wrong")]),
                        dict(saved, production_authorized=True), dict(saved, action_authorized=0)]:
            with self.assertRaises(ValueError):
                saved_run_scope(self.cases, invalid)

    def test_not_run_and_partial_do_not_score_as_pairs(self):
        empty = self.score(self.cases, {})
        self.assertIsNone(empty["joint_per_pair"])
        self.assertIsNone(empty["rates"]["ANALYST"]["correct_per_submission"])
        partial = self.score(self.cases, {"full": {"ANALYST": self.answer}})
        self.assertEqual(partial["roles"]["CRITIC"]["NOT_RUN"], 2)
        self.assertEqual(partial["rates"]["ANALYST"]["coverage"], .5)
        self.assertEqual(partial["paired"], 0)

    def test_independent_assessments(self):
        data = {"full": {"ANALYST": self.answer, "CRITIC": dict(self.answer, choice="other")},
                "masked": {role: {"abstain": True} for role in ("ANALYST", "CRITIC")}}
        result = self.score(self.cases, data)
        self.assertEqual(result["joint_per_pair"], .5)
        self.assertEqual(result["roles"]["CRITIC"], {"WRONG_CHECK": 1, "EXPECTED_ABSTENTION": 1})
        self.assertEqual(result["rates"]["ANALYST"]["correct_per_submission"], 1)
        self.assertFalse(result["inference_performed"])
        self.assertEqual(result["operational_decision"], "DENY")

    def test_unsupported_claims_and_citations(self):
        for change, expected in [
            (dict(root_cause="SAN"), "UNSUPPORTED_CAUSE"),
            (dict(signals=["base", "foreign"]), "SIGNAL_MISMATCH"),
            (dict(signals=["base", "incident", "base"]), "SIGNAL_MISMATCH"),
            (dict(action="restart"), "INVALID"),
            (dict(signals=["incident"]), "SIGNAL_MISMATCH")]:
            result = self.score(self.cases, {"full": {"CRITIC": dict(self.answer, **change)}})
            self.assertEqual(result["roles"]["CRITIC"][expected], 1)
        result = self.score(self.cases, {"masked": {"ANALYST": self.answer},
                                         "full": {"ANALYST": {"abstain": True}}})
        self.assertEqual(result["roles"]["ANALYST"], {"UNSUPPORTED_SELECTION": 1, "EXCESS_ABSTENTION": 1})

    def test_reject_foreign_submissions(self):
        for answers in ({"other": {}}, {"full": {}}, {"full": {"SRE": self.answer}}):
            with self.assertRaises(ValueError):
                self.score(self.cases, answers)


class CMDBCollectionTests(unittest.TestCase):
    def test_blind_independent_calls_and_unavailable(self):
        from gamma_collect import collect_cmdb
        from gamma_rag_score import cmdb_report

        class Router:
            def invoke(self, role, transport, fallback_timeout):
                calls.append((role, transport.keywords["wire"]))
                status = next(states)
                receipt = dict(role=role, model="test", status=status)
                return ({"abstain": True} if status == "RECEIVED" else None), receipt, [receipt]

        calls = []
        states = iter(["RECEIVED", "RECEIVED", "UNAVAILABLE_OR_INVALID", "REJECTED"])
        wire = dict(signals={}, choices={"a": "test"})
        cases = {k: dict(wire=wire, target=None, required=set(), run_id=k, binding_sha256="b",
                         scenario_id="hidden") for k in ("a", "b")}
        answers, receipts = collect_cmdb(cases, Router())
        self.assertEqual(calls, [("ANALYST", wire), ("CRITIC", wire)] * 2)
        self.assertEqual(set(wire), {"signals", "choices"})
        self.assertEqual(receipts["b"]["ANALYST"][0]["status"], "UNAVAILABLE_OR_INVALID")
        result = cmdb_report(cases, answers)
        self.assertEqual(result["roles"]["ANALYST"], {"EXPECTED_ABSTENTION": 1, "NOT_RUN": 1})
        self.assertEqual(result["roles"]["CRITIC"], {"EXPECTED_ABSTENTION": 1, "INVALID": 1})
        self.assertEqual(result["paired"], 1)
