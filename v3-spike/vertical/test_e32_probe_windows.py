"""Actual local socket fixture; no product Worker, Policy or Temporal."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from dependency_component_archive import digest
from e32_probe_windows import (CACHE, PHASES, ProbeWindowBook,
    retained_probe_windows, project_measured_window)
from dependency_preaction import PreactionOwner
from lab_service_dependency_fixtures import DependencyFixture

RUN = "RUN-" + "C" * 16
INC = "INC-CI-INGEST-" + "a" * 32
PIN = {"run_id":RUN, "incident_id":INC, "source_sha":"b" * 40}


def envelope(target, observations, verdict):
    record = {"classification":"SYNTHETIC_E32_LOCAL_VERIFY_RECORD", "production_authorized":False,
              "verification":{"classification":"SYNTHETIC_E32_LOCAL_FIXTURE_VERIFY",
                  "incident_type":CACHE, "run_id":RUN, "incident_id":INC, "target_id":target.target_id,
                  "production_authorized":False, "operational_decision":"DENY",
                  "measurements":dict(zip(PHASES, observations)), "component_verdict":verdict}}
    return {"record":record,"record_sha256":digest(record)}


class TestWindows(unittest.TestCase):
    def test_completed_and_still_failed_have_three_exact_windows(self):
        for recovered in (False, True):
            with self.subTest(recovered=recovered), DependencyFixture(CACHE) as target:
                book = ProbeWindowBook(target)
                baseline = book.measure()
                target.inject()
                fault = book.measure()
                book.measure()  # unrelated re-check must not replace the original
                if recovered:
                    target.restore(target_id=target.target_id)
                after = book.measure()
                p = envelope(target, [baseline,fault,after], "RECOVERED" if recovered else "NOT_RECOVERED")
                proof = book.for_verify(p, **PIN)
                self.assertEqual([x["successes"] for x in proof["windows"]],[5,0,5 if recovered else 0])
                self.assertEqual([x["probe_sha256"] for x in proof["windows"]],list(map(digest,(baseline,fault,after))))
                self.assertFalse(proof["continuous_series"])
                self.assertEqual(proof.pop("projection_sha256"),digest(proof))
                with self.assertRaisesRegex(ValueError,"foreign"):
                    book.for_verify(p, **{**PIN,"run_id":"RUN-"+"D"*16})
                foreign = deepcopy(p)
                foreign["record"]["verification"]["measurements"]["after"]["samples"][0]["elapsed_ns"] += 1
                foreign["record_sha256"] = digest(foreign["record"])
                with self.assertRaisesRegex(ValueError,"missing or ambiguous"):
                    book.for_verify(foreign, **PIN)

    def test_wall_clock_rollback_invalidates_evidence_not_the_probe(self):
        with DependencyFixture(CACHE) as target:
            book = ProbeWindowBook(target)
            with patch("e32_probe_windows.time.time_ns", side_effect=[2_000_000_000,1_000_000_000]):
                self.assertEqual(book.measure()["successes"],5)
            with self.assertRaisesRegex(ValueError,"invalid probe clock"):
                book.for_verify({}, **PIN)

    def test_owner_keeps_its_exact_fixture_type_and_readback_is_optional(self):
        with DependencyFixture(CACHE) as target:
            original = target.probe
            with retained_probe_windows(target) as book:
                owner=PreactionOwner(target)
                target.inject()
                observation=owner.observe()["observation"]
                after=target.probe()
                kept=[observation["baseline"],observation["incident"],after]
                v={"status":"MEASURED","verification":envelope(target,kept,"NOT_RECOVERED")}
                before=digest(v)
                r=project_measured_window(book,v,**PIN)
                self.assertEqual(r["result"],"PASS")
                self.assertEqual([x["successes"] for x in r["projection"]["windows"]],[5,0,0])
                self.assertEqual(project_measured_window(book,v,**{**PIN,"run_id":"RUN-"+"D"*16}),
                                 {"result":"NOT_AVAILABLE","projection":None})
                self.assertEqual(project_measured_window(book,{"status":"NO_COMPLETION_WITNESS"},**PIN),
                                 {"result":"NOT_MEASURED","projection":None})
                self.assertEqual(digest(v),before)
            self.assertEqual(target.probe,original)
