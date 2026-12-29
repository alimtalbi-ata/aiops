"""Restored journal fixtures for E28; no Worker, Policy or live target invoked."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "vertical"))
from autonomous_dispatch import Dispatch
from autonomous_resolution_memory import _remember_reference
from enterprise_clock import EnterpriseClock
from enterprise_context import digest
from http_demo import server
from rca_preview import measured_recovery_comparison
from test_autonomous_dispatch import fixture, A, B
from check_fixture_set import check_fixture_set

WRAPPER = HERE.parent / "kit" / "check-e28-restored-hd.py"


def episode(root, negative=False):
    root.mkdir()
    clock = EnterpriseClock(root)
    data, target = fixture()
    run, app, comparison = A, B, "RUN-" + "C"*16
    baseline, incident, recovery = 10, 120, 10.25
    if negative:
        run, app, comparison = ("RUN-" + k*16 for k in "DEF")
        data = json.loads(json.dumps(data).replace(A, run).replace(B, app))
        target = json.loads(json.dumps(target).replace(A, run))
        for rid, key in ((run, "c"), (app, "d")):
            data[rid][0]["run"]["incident_id"] = "INC-CI-INGEST-" + key*32
        target["incident_id"] = data[run][0]["run"]["incident_id"]
        baseline, incident, recovery = 11, 130, 131
        for row in data[run][1]["verified_signals"]:
            obs = row["signal"].get("observation")
            if obs:
                value = baseline if obs["phase"] == "baseline" else incident
                obs["value"] = value
                row["signal"]["enterprise"]["measurement"]["samples_ms"] = [value]*5
    dispatch = Dispatch(clock)
    initial = dispatch.claim(data.__getitem__, run, app, target)
    trigger = initial["trigger"]
    plan = {"run_id": run, "incident_id": trigger["incident_id"], "review_id": "AI-"+"a"*32,
            "state": "PROPOSED", "target_context_sha256": trigger["context_sha256"],
            "lab_action": trigger["target"], "observed_evidence": trigger["evidence"]}
    review = {"classification": "SYNTHETIC_LAB_PRE_ACTION_AI_REVIEW", "action_authorized": False,
              "production_authorized": False, "operational_decision": "DENY",
              "review_id": plan["review_id"], "plan": plan, "plan_sha256": digest(plan)}
    dispatch.reviewed(run, review)
    dispatch.submitting(run)
    action = {"classification": "SYNTHETIC_LAB_AUTONOMOUS_ACTION_RECEIPT", "status": "SIMULATED",
              "production_authorized": False, "executed_on_host": False, "receipt_id": "ACT-"+"a"*32,
              "binding": {"run_id": run, "review_id": plan["review_id"], "plan_sha256": digest(plan),
                          "lab_action": trigger["target"], "context_sha256": trigger["context_sha256"]}}
    measure = measured_recovery_comparison(baseline, incident, recovery)
    verdict = "NOT_RECOVERED" if negative else "RECOVERED"
    verify = {"classification": "SYNTHETIC_LAB_VERIFY", "original_run_id": run,
              "comparison_run_id": comparison, "status": verdict, "action_receipt_sha256": digest(action),
              "action_receipt_id": action["receipt_id"], "measurements": measure, "production_authorized": False,
              "causality_established": False, "operational_decision": "DENY"}
    record = dispatch.verified(run, action, verify)
    if not negative:
        _remember_reference(clock, {"classification": "SYNTHETIC_MEASURED_RESOLUTION_REFERENCE",
            "source_run_id": run, "comparison_run_id": comparison, "incident_id": trigger["incident_id"],
            "review_id": record["review_id"], "plan_sha256": record["plan_sha256"],
            "action_receipt_sha256": digest(action), "verification_sha256": digest(verify),
            "outcome": verdict, "action": "RESET_LAB_HTTP_DELAY", "measurements": measure,
            "observed_evidence": False, "action_authorized": False, "production_authorized": False,
            "causality_established": False, "operational_decision": "DENY"})
    return clock, {"verification": verify}


class FixtureSet(unittest.TestCase):
    def test_distinct_triggers_restored_and_refused_at_http_boundary(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            pos, p = episode(root / "source-positive")
            neg, n = episode(root / "source-negative", negative=True)
            before = [c.path.read_bytes() for c in (pos, neg)]
            dest = root / "restored"
            dest.mkdir()
            wrapper = runpy.run_path(WRAPPER)
            clocks = wrapper["fixtures"](pos, neg, p, n, dest)
            originals = [c.path.read_bytes() for c in clocks]
            run = p["verification"]["original_run_id"]
            negative = n["verification"]["original_run_id"]
            check_fixture_set([dest / name for name in ("positive", "pair", "verdict", "measurement")], run)
            for clock, selected, statuses in zip(clocks, (run, negative, negative, run, run, run),
                                                ((200,200), (200,200), (503,200), (503,503), (503,503), (503,503))):
                def core(_port, _token, rid):
                    return {"run": {"run_id": rid, "mode": "DEMO"}, "production_authorized": False}
                with server(core_config=(18110, "a"*64, selected), enterprise_clock=clock) as http, patch("http_demo.read_run", side_effect=core):
                    self.assertNotIn(http.server_port, (7770,7777,7790))
                    thread = Thread(target=http.serve_forever)
                    thread.start()
                    try:
                        for endpoint, status in zip(("autonomous-progress", "resolution-memory"), statuses):
                            try:
                                response = urlopen(f"http://127.0.0.1:{http.server_port}/api/v1/{endpoint}?run_id={selected}", timeout=5)
                            except HTTPError as exc:
                                response = exc
                            with response:
                                data = json.load(response)
                                self.assertEqual(response.status, status)
                            self.assertIs(data["production_authorized"], False)
                            self.assertEqual(data["operational_decision"], "DENY")
                            if endpoint == "resolution-memory" and selected == negative:
                                self.assertEqual(data["cases"], [])
                            if clock is clocks[0] and endpoint == "autonomous-progress":
                                self.assertEqual(data["verification"], p["verification"])
                            if clock is clocks[0] and endpoint == "resolution-memory":
                                self.assertEqual(data["cases"][0]["case"]["comparison_run_id"],
                                                 p["verification"]["comparison_run_id"])
                            if clock is clocks[1] and endpoint == "autonomous-progress":
                                self.assertEqual(data["verification"], n["verification"])
                        if clock is clocks[1]:
                            comparison = n["verification"]["comparison_run_id"]
                            with urlopen(f"http://127.0.0.1:{http.server_port}/api/v1/resolution-memory?run_id={comparison}",
                                         timeout=5) as response:
                                data = json.load(response)
                                self.assertEqual(response.status, 200)
                            self.assertEqual(data["cases"], [])
                            self.assertEqual(data["operational_decision"], "DENY")
                            self.assertIs(data["production_authorized"], False)
                    finally:
                        http.shutdown()
                        thread.join(5)
            self.assertEqual([c.path.read_bytes() for c in clocks], originals)
            self.assertEqual([c.path.read_bytes() for c in (pos, neg)], before)


if __name__ == "__main__":
    unittest.main()
