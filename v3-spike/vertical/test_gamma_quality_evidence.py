import json
import unittest
from collections import Counter

from gamma_quality_evidence import build, order_controls

REVISION = "a" * 40


def fixture(kind):
    names = {"extended": "EXTENDED_SYNTHETIC_LAB", "differential": "DIFFERENTIAL_LAB",
             "uncertainty": "ABSTENTION_LAB"}
    if kind == "uncertainty":
        items = [dict(condition=c) for c, n in (("CONTROL", 60), ("MISSING", 30),
                 ("CONFLICT", 30), ("BOTH", 30)) for _ in range(n)]
    elif kind == "differential":
        items = [dict(pair=[f"a{i}", f"b{i}"], active=f"{a}{i}", target=f"doc-{j}")
                 for i in range(15) for a in ("a", "b") for j in range(2)]
    else:
        items = [{} for _ in range(203)]
    return dict(campaign=names[kind], root_cause="UNKNOWN", operational_decision="DENY",
                total=len(items), revision=REVISION, fixtures={str(i): f for i, f in enumerate(items)},
                results={str(i): dict(status="NOT_RUN") for i in range(len(items))})


def score(kind, data):
    data["statuses"] = Counter(r["status"] for r in data["results"].values())
    return build(REVISION, {kind: json.dumps(data).encode()})["campaigns"][kind]["groups"]


def complete(guide=True, chronology=True):
    return dict(status="COMPLETE", ANALYST=dict(guide_match=guide),
                CRITIC=dict(guide_match=True), chronology_match=chronology)


class Evidence(unittest.TestCase):
    def order_data(self):
        from gamma_differential import uncertainty
        data = fixture("uncertainty")
        data["fixtures"] = {str(i): item for i, item in enumerate(uncertainty())}
        data["input_by_context"] = {k: item["candidate"]["candidate_id"] for k,item in data["fixtures"].items()}
        for key, item in data["fixtures"].items():
            condition = item["condition"]
            if condition == "CONTROL":
                target = {"doc-0":"R001", "doc-1":"R002"}[item["target"]]
                reviews = {k:"APPLICABLE_CHECK" if k == target else "NOT_APPLICABLE" for k in ("R001","R002")}
                row = dict(status="INCOMPLETE", ANALYST=dict(guide_match=True, reviews=reviews),
                           analyst_outcome="CORRECT_SELECTION")
            else:
                row = dict(status="ABSTAIN_ANALYST", analyst_outcome="EXPECTED_ABSTENTION")
            data["results"][key] = dict(row, condition=condition)
        return data

    def orders(self, data):
        data["statuses"] = Counter(r["status"] for r in data["results"].values())
        return order_controls(data, REVISION)

    def test_equal_observations_across_guide_orders(self):
        data = self.order_data()
        self.assertEqual(self.orders(data)["both_correct"], 75)
        rows = data["results"]
        rows["0"] = dict(condition="CONTROL", status="ABSTAIN_ANALYST", analyst_outcome="EXCESS_ABSTENTION")
        rows["1"] = dict(status="NOT_RUN")
        rows["2"] = dict(status="INCOMPLETE", condition="CONFLICT", analyst_outcome="NO_VALID_ANALYST")
        for key in ("3","7"):
            rows[key] = dict(status="INCOMPLETE", condition="BOTH", ANALYST={}, analyst_outcome="UNSUPPORTED_SELECTION")
        score = self.orders(data)
        self.assertEqual([score[k] for k in ("both_correct","both_incorrect","split","unpaired","unassessed")],
                         [71,1,1,2,0])
        self.assertEqual(set(score["differences"][0]["contexts"]), {"0","4"})
        data["results"] = dict(reversed(list(rows.items())))
        self.assertEqual(self.orders(data), score)

    def test_guide_reversal_rejects_mismatched_inputs_and_claims(self):
        for change in (lambda d:d["fixtures"].update({"4":d["fixtures"]["0"]}),
                       lambda d:d["input_by_context"].update({"0":d["input_by_context"]["4"]}),
                       lambda d:d["results"]["0"]["ANALYST"].update(reviews={"R001":"UNCERTAIN","R002":"UNCERTAIN"}),
                       lambda d:d.pop("input_by_context")):
            data = self.order_data()
            change(data)
            with self.assertRaises(ValueError):
                self.orders(data)

    def test_contradictory_abstentions_cannot_score(self):
        for status, role in (("ABSTAIN_ANALYST", "CRITIC"), ("ABSTAIN_CRITIC", "CRITIC"),
                             ("INCOMPLETE", "CRITIC"), ("COMPLETE", "ANALYST")):
            data = fixture("uncertainty")
            data["results"]["60"] = {"status": status, role: {}, "condition": "MISSING",
                                     "analyst_outcome": "EXPECTED_ABSTENTION"}
            with self.subTest(status=status), self.assertRaises(ValueError):
                score("uncertainty", data)

    def test_all_offline_null_not_perfect(self):
        for kind in ("extended", "differential", "uncertainty"):
            for result in score(kind, fixture(kind)).values():
                self.assertIsNone(result["conditional_correctness"]["ratio"])
                self.assertEqual(result["demonstrated_fraction"]["ratio"], 0)
                self.assertEqual(result["evaluation_coverage"]["ratio"], 0)

    def test_one_success_never_means_campaign_complete(self):
        data = fixture("extended")
        data["results"]["0"] = complete()
        result = score("extended", data)["extended"]
        self.assertEqual(result["conditional_correctness"]["ratio"], 1)
        self.assertEqual(result["demonstrated_fraction"]["ratio"], 1/203)
        data["results"]["1"] = complete(chronology=False)
        data["results"]["2"] = dict(status="ABSTAIN_CRITIC")
        result = score("extended", data)["extended"]
        self.assertEqual(result["outcomes"]["CHRONOLOGY_MISMATCH"], 1)
        self.assertEqual(result["conditional_correctness"]["ratio"], 1/3)

    def test_differential_requires_four_joint_matches(self):
        data = fixture("differential")
        for i in range(4):
            data["results"][str(i)] = complete()
        self.assertEqual(score("differential", data)["differential_pairs"]["demonstrated_correct"], 1)
        data["results"]["3"] = complete(False)
        result = score("differential", data)["differential_pairs"]
        self.assertEqual(result["demonstrated_correct"], 0)
        self.assertEqual(result["outcomes"]["OBSERVED_NONMATCH"], 1)

    def test_ambiguity_selection_distinct_from_valid_abstention(self):
        data = fixture("uncertainty")
        data["results"]["0"] = dict(status="ABSTAIN_ANALYST", condition="CONTROL", analyst_outcome="EXCESS_ABSTENTION")
        data["results"]["60"] = dict(status="ABSTAIN_ANALYST", condition="MISSING", analyst_outcome="EXPECTED_ABSTENTION")
        data["results"]["61"] = dict(status="INCOMPLETE", condition="MISSING", analyst_outcome="UNSUPPORTED_SELECTION", ANALYST={})
        data["results"]["62"] = dict(status="INCOMPLETE", condition="MISSING", analyst_outcome="NO_VALID_ANALYST")
        result = score("uncertainty", data)
        self.assertEqual(result["CONTROL"]["demonstrated_correct"], 0)
        self.assertEqual(result["MISSING"]["conditional_correctness"]["ratio"], .5)
        self.assertEqual(result["MISSING"]["outcomes"]["UNSUPPORTED_SELECTION"], 1)
        self.assertEqual(result["MISSING"]["evaluation_coverage"]["ratio"], 2/30)

    def test_reject_wrong_revision_and_forged_outcome(self):
        data = fixture("extended")
        data["results"]["0"] = complete()
        del data["revision"]
        with self.assertRaises(ValueError):
            score("extended", data)
        data["revision"] = REVISION
        data["results"]["0"] = complete(guide=1)
        with self.assertRaises(ValueError):
            score("extended", data)
        data = fixture("uncertainty")
        data["results"]["60"] = dict(status="ABSTAIN_ANALYST", condition="MISSING", analyst_outcome="CORRECT_SELECTION")
        with self.assertRaises(ValueError):
            score("uncertainty", data)

    def test_reject_duplicate_document_order(self):
        data = fixture("differential")
        data["fixtures"]["1"]["target"] = data["fixtures"]["0"]["target"]
        with self.assertRaises(ValueError):
            score("differential", data)

    def test_missing_campaign_is_not_failure(self):
        data = fixture("extended")
        data["statuses"] = Counter(r["status"] for r in data["results"].values())
        report = build(REVISION, {"extended": json.dumps(data).encode()})
        self.assertEqual(report["missing_campaigns"], ["differential", "uncertainty"])
        self.assertEqual(set(report["campaigns"]), {"extended"})
