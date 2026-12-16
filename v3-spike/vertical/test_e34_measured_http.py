"""Focused fail-closed tests for the opt-in measured E34 GAMMA route."""
import json
import unittest
from e34_measured_http import dispatch


RUN = "RUN-0123456789ABCDEF"


class Handler:
    def __init__(self, path):
        self.path = path
        self.responses = []

    def reply(self, status, data, mime="application/json"):
        self.responses.append((status, json.loads(data)))


def measured(run=RUN):
    return {"classification": "E34_INDEPENDENT_SAMPLE_LAB", "result": "PASS",
            "operational_decision": "DENY", "production_authorized": False,
            "action_owner": "LAB_TEST_CLEANUP", "source_sha": "a" * 40,
            "snapshot": {"run": {"run_id": run},
                         "evidence": [
                             {"run_id": run, "observation_role": role,
                              "evidence_id": "EVD-" + format(i, "016X")}
                             for i, role in enumerate(("BASELINE", "FAULT", "REFRESH"))]}}


class MeasuredReadbackTests(unittest.TestCase):
    def test_unwired_route_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        dispatch(h, None)
        self.assertEqual(h.responses[0][0], 503)

    def test_exact_live_callback_accepted(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        dispatch(h, lambda rid: measured(rid))
        self.assertEqual(h.responses[0][0], 200)

    def test_cleanup_cannot_attest_worker_execution(self):
        for update in ({"action_owner": None}, {"action_owner": "WORKER"},
                       {"worker_temporal_verified": True}):
            with self.subTest(update=update):
                h = Handler("/api/v1/e34/measured-run/" + RUN)
                dispatch(h, lambda rid: {**measured(rid), **update})
                self.assertEqual(h.responses[0][0], 503)

    def test_foreign_run_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        dispatch(h, lambda rid: measured("RUN-FFFFFFFFFFFFFFFF"))
        self.assertEqual(h.responses[0][0], 503)

    def test_conflicting_root_run_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        payload = measured()
        payload["run_id"] = "RUN-FFFFFFFFFFFFFFFF"
        dispatch(h, lambda rid: payload)
        self.assertEqual(h.responses[0][0], 503)

    def test_conflicting_core_run_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        payload = measured()
        payload["core"] = {"run": {"run_id": "RUN-FFFFFFFFFFFFFFFF"}}
        dispatch(h, lambda rid: payload)
        self.assertEqual(h.responses[0][0], 503)

    def test_unqualified_sample_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        payload = measured()
        payload["result"] = "INCOMPLETE"
        dispatch(h, lambda rid: payload)
        self.assertEqual(h.responses[0][0], 503)

    def test_duplicate_evidence_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN)
        payload = measured()
        payload["snapshot"]["evidence"][1]["evidence_id"] = payload["snapshot"]["evidence"][0]["evidence_id"]
        dispatch(h, lambda rid: payload)
        self.assertEqual(h.responses[0][0], 503)

    def test_query_string_denied(self):
        h = Handler("/api/v1/e34/measured-run/" + RUN + "?fixture=1")
        dispatch(h, lambda rid: measured())
        self.assertEqual(h.responses[0][0], 503)


if __name__ == "__main__":
    unittest.main()
