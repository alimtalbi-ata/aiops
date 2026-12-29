"""Simulated replies pass through the pinned router, HTTP decoder and E25 validator."""
from pathlib import Path
import io
import json
import os
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gamma_rag_bridge import prepare, report
sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
import rag_model_advisory as rag
from dgx_fallback_router import DGXFallbackRouter, lab_pair, DGX_MODEL


class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(prepare(rag))

    def pair(self, wire):
        candidate, = wire["candidates"]
        reviews = {r["citation_id"]: ("APPLICABLE_CHECK" if r["resource"] == candidate["dependency_resource"]
                                      else "NOT_APPLICABLE") for r in candidate["reference_context"]}
        return {role: dict(candidate_id="C001", evidence_ids=["E001", "E002"],
                           reference_reviews=reviews.copy(), verdict=verdict)
                for role, verdict in [("ANALYST", "SELECT_CANDIDATE"), ("CRITIC", "CHALLENGE_CANDIDATE")]}

    def test_batch(self):
        answers = {k: self.pair(w) for k, w, _ in self.cases}
        self.assertEqual(len(answers), 24)
        scores = report(rag, self.cases, answers)
        self.assertEqual(scores["paired_guide_matches"], 24)
        self.assertEqual(scores["chronology_matches"], 24)
        k, w, target = self.cases[0]
        pair = answers[k]
        pair["CRITIC"]["verdict"] = "AGREE_CANDIDATE"
        pair["ANALYST"]["reference_reviews"][target] = "UNCERTAIN"
        scores = report(rag, self.cases, answers)
        self.assertEqual(scores["paired_guide_matches"], 23)
        self.assertEqual(scores["chronology_matches"], 23)
        pair["CRITIC"]["evidence_ids"] = ["E001"]
        self.assertEqual(report(rag, self.cases, answers)["statuses"]["INVALID_CRITIC"], 1)
        with self.assertRaises(ValueError):
            report(rag, self.cases, {"stale": pair})

    def test_missing_and_abstention(self):
        k, w, _ = self.cases[0]
        answers = {k: {"ANALYST": dict(candidate_id=None, evidence_ids=[], reference_reviews={}, verdict="ABSTAIN")}}
        self.assertEqual(report(rag, self.cases, answers)["statuses"], {"NOT_RUN": 23, "ABSTAIN_ANALYST": 1})
        answers[k] = {"ANALYST": self.pair(w)["ANALYST"]}
        self.assertEqual(report(rag, self.cases, answers)["statuses"]["INCOMPLETE"], 1)

    def test_uncertainty(self):
        from gamma_collect import differential
        def abstain(router, role, payload, candidates, timeout):
            self.assertEqual(role, "ANALYST")
            self.assertNotIn("condition", payload)
            answer = dict(candidate_id=None, evidence_ids=[], reference_reviews={}, verdict="ABSTAIN")
            return rag.validate_wire(answer, candidates, role), {"status":"VALIDATED"}
        with patch.object(rag, "routed_invoke", side_effect=abstain):
            _, scores = differential(rag, object(), uncertain=True)
        counts = scores["analyst_by_condition"]
        self.assertEqual(counts["CONTROL"], {"EXCESS_ABSTENTION":60})
        for name in ("MISSING", "CONFLICT", "BOTH"):
            self.assertEqual(counts[name], {"EXPECTED_ABSTENTION":30})

        def select(router, role, payload, candidates, timeout):
            if role == "CRITIC" or len(payload["observations"]) == 1:
                return None, {"status":"UNAVAILABLE_OR_INVALID"}
            answer = self.pair(payload)[role]
            answer["evidence_ids"] = candidates[0]["evidence_ids"]
            answer["reference_reviews"]["R002"] = "NOT_APPLICABLE"
            return rag.validate_wire(answer, candidates, role), {"status":"VALIDATED"}
        with patch.object(rag, "routed_invoke", side_effect=select):
            _, scores = differential(rag, object(), uncertain=True)
        counts = scores["analyst_by_condition"]
        self.assertEqual(counts["MISSING"], {"NO_VALID_ANALYST":30})
        self.assertEqual(counts["CONFLICT"], {"UNSUPPORTED_SELECTION":30})
        self.assertEqual(counts["BOTH"], {"UNSUPPORTED_SELECTION":30})
        self.assertEqual(counts["CONTROL"], {"CORRECT_SELECTION":30, "WRONG_SELECTION":30})
        self.assertEqual(scores["statuses"], {"INCOMPLETE":150})

    def test_differential_position_bias(self):
        from gamma_collect import differential
        def always_first(router, role, payload, candidates, timeout):
            refs = candidates[0]["reference_context"]
            self.assertEqual(refs[0]["resource"], refs[1]["resource"])
            samples = payload["observations"]
            self.assertEqual(set(samples), set(candidates[0]["evidence_ids"]))
            self.assertEqual(sum(s["value"] != s["baseline"] for s in samples.values()), 1)
            self.assertNotIn("target", payload)
            answer = self.pair(payload)[role]
            answer["reference_reviews"][refs[1]["citation_id"]] = "NOT_APPLICABLE"
            return rag.validate_wire(answer, candidates, role), {"status": "VALIDATED"}
        with patch.object(rag, "routed_invoke", side_effect=always_first):
            answers, scores = differential(rag, object())
        self.assertEqual(scores["complete"], 60)
        self.assertEqual(scores["paired_guide_matches"], 30)
        self.assertEqual(list(scores["pairs"].values()), ["MISMATCH"] * 15)

        from gamma_collect import verify_saved
        with tempfile.TemporaryDirectory() as td, patch.object(rag, "routed_invoke",
                side_effect=AssertionError("unexpected inference")):
            folder = Path(td)
            revision = "a" * 40
            scores["revision"] = revision
            report_path = folder / "differential.json"
            reply_path = folder / "replies.json"
            reply_path.write_text(json.dumps(answers))
            report_path.write_text(json.dumps(scores))
            def replay():
                return verify_saved(rag, differential, folder, report_path.name, revision)
            result = replay()
            self.assertEqual(result["groups"]["differential"]["demonstrated_correct"], 30)
            self.assertEqual(result["groups"]["differential_pairs"]["demonstrated_correct"], 0)
            self.assertEqual(len(result["cases"]), 60)
            key = next(iter(answers))
            row = scores["results"][key]
            row["chronology_match"] = not row["chronology_match"]
            report_path.write_text(json.dumps(scores))
            with self.assertRaisesRegex(ValueError, "differs from replay"):
                replay()
            row["chronology_match"] = not row["chronology_match"]
            row["receipts"]["ANALYST"]["status"] = "REJECTED"
            report_path.write_text(json.dumps(scores))
            with self.assertRaisesRegex(ValueError, "receipt and reply"):
                replay()
            del answers[key]
            reply_path.write_text(json.dumps(answers))
            with self.assertRaisesRegex(ValueError, "scope mismatch"):
                replay()

    def test_extended(self):
        from gamma_collect import extended
        def simulated(router, role, payload, candidates, timeout):
            answer = self.pair(payload)[role]
            if role == "CRITIC" and candidates[0]["temporal_order"] == "DEPENDENCY_OBSERVED_FIRST":
                answer["verdict"] = "AGREE_CANDIDATE"
            return rag.validate_wire(answer, candidates, role), {"status": "VALIDATED"}
        with patch.object(rag, "routed_invoke", side_effect=simulated):
            _, scores = extended(rag, object())
        self.assertEqual(scores["complete"], 203)
        fixtures = list(scores["fixtures"].values())
        self.assertEqual(len({f["guide"] for f in fixtures}), 59)
        for f in fixtures:
            candidate = f["candidate"]
            refs = candidate["reference_context"]
            self.assertEqual(len({r["resource"] for r in refs}), 2)
            target, = [r for r in refs if r["citation_id"] == f["target"]]
            self.assertEqual(target["resource"], candidate["dependency_resource"])
            self.assertFalse(target["observed_evidence"])
            if "/" not in f["label"]:
                self.assertEqual(f["guide"], f["label"])
        self.assertEqual(scores["chronology_matches"], 203)
        self.assertEqual(scores["paired_guide_matches"], 203)
        self.assertEqual(len(scores["no_supported_path"]), 2)

    def test_live_coverage_exit_code(self):
        from gamma_collect import live_exit_code
        abstention = dict(candidate_id=None, evidence_ids=[], reference_reviews={}, verdict="ABSTAIN")
        cases = self.cases[:2]
        k1, w1, _ = cases[0]
        k2, w2, _ = cases[1]
        complete = self.pair(w1)
        for answers, code in (
                ({}, 2),
                ({k1: complete}, 2),
                ({k1: complete, k2: {}}, 2),
                ({k1: {"ANALYST": abstention}, k2: {}}, 2),
                ({k1: complete, k2: {"ANALYST": abstention}}, 0),
                ({k1: {"ANALYST": abstention}, k2: {"ANALYST": self.pair(w2)["ANALYST"],
                                                     "CRITIC": abstention}}, 0)):
            with self.subTest(answers=answers):
                self.assertEqual(live_exit_code(report(rag, cases, answers)), code)
        invalid = report(rag, cases, {k1: complete, k2: {}})
        invalid["statuses"] = {"COMPLETE": 2}
        with self.assertRaises(ValueError):
            live_exit_code(invalid)

    def test_live_cli_preserves_partial_reports_and_marks_incomplete(self):
        from gamma_collect import main
        candidate = Path(rag.__file__).resolve().parent
        env = {
            "AIOPS_V3_GAMMA_CONTAINER_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_FALLBACK_LAB": "1",
            "AIOPS_V3_GAMMA_DGX_LOCAL_PROFILE": "qwen35-9b-shared",
            "GITHUB_SHA": "a" * 40,
        }
        abstention = dict(candidate_id=None, evidence_ids=[], reference_reviews={}, verdict="ABSTAIN")
        for campaign, total in (("extended", 203), ("differential", 60), ("uncertainty", 150)):
            for partial in (True, False):
                with self.subTest(campaign=campaign, partial=partial), tempfile.TemporaryDirectory() as td:
                    calls = []
                    def transport(router, role, payload, candidates, timeout):
                        self.assertEqual(role, "ANALYST")
                        calls.append(role)
                        if partial and len(calls) > 1:
                            return None, {"status": "UNAVAILABLE_OR_INVALID"}
                        return rag.validate_wire(abstention, candidates, role), {"status": "VALIDATED"}
                    out = Path(td) / "report"
                    argv = ["gamma_collect.py", str(candidate), str(out), "--live-lab", "--" + campaign]
                    with patch.dict(os.environ, env), patch.object(sys, "argv", argv), \
                            patch.object(rag, "routed_invoke", side_effect=transport), \
                            patch("builtins.print"):
                        self.assertEqual(main(), 2 if partial else 0)
                    self.assertEqual(len(calls), total)
                    data = json.loads((out / (campaign + ".json")).read_text())
                    self.assertEqual(data["statuses"], ({"ABSTAIN_ANALYST": 1, "INCOMPLETE": total - 1}
                                                       if partial else {"ABSTAIN_ANALYST": total}))
                    self.assertEqual(len(data["results"]), total)
                    self.assertTrue((out / "replies.json").is_file())
                    self.assertEqual(data["operational_decision"], "DENY")
                    self.assertFalse(data["provider_identity_attested"])
                    self.assertEqual(data["complete"], 0)
                    replay = json.loads((out / "replay.json").read_text())
                    self.assertEqual(len(replay["cases"]), total)
                    self.assertFalse(replay["inference_performed"])
                    if campaign == "uncertainty" and not partial:
                        self.assertEqual(replay["groups"]["CONTROL"]["outcomes"], {"EXCESS_ABSTENTION": 60})
                        self.assertEqual(replay["groups"]["MISSING"]["outcomes"], {"EXPECTED_ABSTENTION": 30})
                    if campaign == "extended" and partial:
                        with patch.dict(os.environ, {"GITHUB_SHA": "a"*40}), \
                                patch.object(sys, "argv", ["gamma_collect.py", str(candidate),
                                    str(out.parent / "offline"), "--replay", str(out), "--extended"]), \
                                patch.object(rag, "routed_invoke", side_effect=AssertionError("live call")):
                            self.assertEqual(main(), 0)
                        self.assertEqual(json.loads((out.parent / "offline/replay.json").read_text()), replay)

    def test_collection(self):
        from gamma_collect import collect, enabled
        self.assertFalse(enabled({}))
        k, wire, _ = self.cases[0]
        pair = self.pair(wire)
        def respond(req, timeout):
            body = json.loads(req.data)
            critic = "analyst_selection" in json.loads(body["messages"][1]["content"])
            if critic and body["model"] == DGX_MODEL:
                raise OSError("offline")
            msg = dict(content=json.dumps(pair["CRITIC" if critic else "ANALYST"]))
            return io.BytesIO(json.dumps(dict(model=body["model"], choices=[
                dict(message=msg, finish_reason="stop")])).encode())
        def run():
            router = DGXFallbackRouter(*lab_pair("qwen35-9b-shared"))
            return collect(rag, router, self.cases[:1], {k:"fixture"})
        with patch.object(rag, "build_opener") as opener:
            opener.return_value.open.side_effect = respond
            answers, scores = run()
            self.assertEqual(answers[k], pair)
            self.assertEqual(scores["complete"], 1)
            receipts = scores["results"][k]["receipts"]
            self.assertEqual(receipts["CRITIC"]["model"], "qwen3.5:9b")
            pair["ANALYST"] = dict(candidate_id=None, evidence_ids=[], reference_reviews={}, verdict="ABSTAIN")
            answers, scores = run()
            self.assertNotIn("CRITIC", answers[k])
            self.assertEqual(scores["statuses"], {"ABSTAIN_ANALYST":1})
            opener.return_value.open.side_effect = OSError("offline")
            self.assertEqual(run()[1]["statuses"], {"INCOMPLETE":1})

    def test_primary_and_local(self):
        k, wire, _ = self.cases[0]
        router = DGXFallbackRouter(*lab_pair("qwen35-9b-shared"))
        pair = self.pair(wire)
        payload = wire
        for role, expected in (("ANALYST", DGX_MODEL), ("CRITIC", "qwen3.5:9b")):
            def respond(req, timeout):
                model = json.loads(req.data)["model"]
                if model != expected:
                    raise OSError("simulated outage")
                msg = dict(content=json.dumps(pair[role]))
                return io.BytesIO(json.dumps(dict(model=model, choices=[dict(message=msg, finish_reason="stop")])).encode())
            with patch.object(rag, "build_opener") as opener:
                opener.return_value.open.side_effect = respond
                result, receipt = rag.routed_invoke(router, role, payload, wire["candidates"], 120)
            self.assertEqual((receipt["model"], receipt["status"]), (expected, "VALIDATED"))
            self.assertEqual(result, rag.validate_wire(pair[role], wire["candidates"], role))
            if role == "ANALYST":
                payload = dict(wire, analyst_selection={key: result[0][key] for key in
                               ("candidate_id", "evidence_ids", "reference_ids")}, review_task=rag.critic_task())
            else:
                self.assertEqual(receipt["dgx_attempt"]["status"], "UNAVAILABLE_OR_INVALID")


if __name__ == "__main__":
    unittest.main()
