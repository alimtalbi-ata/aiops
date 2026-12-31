import unittest

from gamma_demo_twin_bridge import run_demo_preview
from test_enterprise_context import graph
from enterprise_context import P, ROOT


def record(ident, resource, at, run_id, incident_id):
    return {
        "id": ident,
        "kind": "metric",
        "source": "lab-monitor",
        "resource": resource,
        "tenant": "synthetic-demo",
        "severity": "warning",
        "synthetic": True,
        "run_id": run_id,
        "incident_id": incident_id,
        "enterprise": {
            "asset_id": P + "ASSET-PAR" if resource == ROOT else resource,
            "occurred_at": at,
        },
    }


class GammaDemoTwinBridgeTest(unittest.TestCase):
    def fixture(self):
        core = {
            "production_authorized": False,
            "run": {
                "run_id": "RUN-CI-0000000000000001",
                "incident_id": "INC-CI-00000000000000000000000000000001",
                "mode": "DEMO",
            },
        }
        context = {
            "classification": "SYNTHETIC_LAB_CONTEXT",
            "production_authorized": False,
            "run_id": core["run"]["run_id"],
            "incident_id": core["run"]["incident_id"],
            "root": ROOT,
            "policy": "DENY",
            "affected": [],
            "evidence": [{"evidence_id": "E1", "payload_hash": "a" * 64}],
        }
        rows = [record("m1", ROOT, "2026-01-01T09:00:00Z",
                       core["run"]["run_id"], core["run"]["incident_id"])]
        return core, context, rows

    def test_composes_read_only_twin_and_copilot_previews(self):
        core, context, rows = self.fixture()
        result = run_demo_preview(core, context, rows, graph())
        self.assertEqual(result["run_id"], core["run"]["run_id"])
        self.assertEqual(result["correlation"]["classification"],
                         "SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW")
        self.assertEqual(result["correlation"]["groups"][0]["event_count"], 1)
        self.assertEqual(result["copilot"]["root_cause"], "UNKNOWN")
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertFalse(result["inference_performed"])
        self.assertFalse(result["causality_established"])
        self.assertFalse(result["incident_created"])
        self.assertFalse(result["production_authorized"])

    def test_rejects_cross_run_and_non_demo_context(self):
        core, context, rows = self.fixture()
        with self.assertRaises(ValueError):
            run_demo_preview(core, dict(context, run_id="RUN-CI-0000000000000002"),
                             rows, graph())
        with self.assertRaises(ValueError):
            run_demo_preview(dict(core, production_authorized=True), context,
                             rows, graph())
        with self.assertRaises(ValueError):
            run_demo_preview(dict(core, run=dict(core["run"], mode="LIVE")),
                             context, rows, graph())

    def test_rejects_authority_escalation_in_context(self):
        core, context, rows = self.fixture()
        with self.assertRaises(ValueError):
            run_demo_preview(core, dict(context, production_authorized=True),
                             rows, graph())
        with self.assertRaises(ValueError):
            run_demo_preview(core, dict(context, policy="PASS"), rows, graph())

    def test_rejects_signal_from_another_run_or_incident(self):
        core, context, rows = self.fixture()
        with self.assertRaises(ValueError):
            run_demo_preview(core, context,
                             [dict(rows[0], run_id="RUN-CI-0000000000000002")],
                             graph())
        with self.assertRaises(ValueError):
            run_demo_preview(core, context,
                             [dict(rows[0], incident_id="INC-CI-00000000000000000000000000000002")],
                             graph())
        with self.assertRaises(ValueError):
            run_demo_preview(core, context,
                             [{k: v for k, v in rows[0].items() if k != "run_id"}],
                             graph())

    def test_rejects_mixed_run_batch(self):
        core, context, rows = self.fixture()
        rows.append(record("m2", ROOT, "2026-01-01T09:00:30Z",
                           "RUN-CI-0000000000000002", core["run"]["incident_id"]))
        with self.assertRaises(ValueError):
            run_demo_preview(core, context, rows, graph())

    def test_rejects_missing_null_and_malformed_run_or_incident_ids(self):
        core, context, rows = self.fixture()
        invalid_ids = [None, "", [], "RUN-CI-short", "INC-CI-" + "0" * 31]

        for invalid in invalid_ids:
            bad_core = dict(core, run=dict(core["run"], run_id=invalid))
            with self.subTest(location="core.run_id", value=invalid):
                with self.assertRaises(ValueError):
                    run_demo_preview(bad_core, context, rows, graph())

            bad_context = dict(context, incident_id=invalid)
            with self.subTest(location="context.incident_id", value=invalid):
                with self.assertRaises(ValueError):
                    run_demo_preview(core, bad_context, rows, graph())

            bad_record = dict(rows[0], run_id=invalid)
            with self.subTest(location="record.run_id", value=invalid):
                with self.assertRaises(ValueError):
                    run_demo_preview(core, context, [bad_record], graph())

        bad_core = dict(core, run=dict(core["run"], incident_id=None))
        with self.assertRaises(ValueError):
            run_demo_preview(bad_core, context, rows, graph())

        bad_record = dict(rows[0], incident_id="")
        with self.assertRaises(ValueError):
            run_demo_preview(core, context, [bad_record], graph())


if __name__ == "__main__":
    unittest.main()
