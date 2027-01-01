import unittest

from gamma_demo_twin_bridge import run_demo_preview
from test_enterprise_context import graph
from enterprise_context import P, ROOT, digest
from enterprise_catalog_v2 import batch
from ingestion_demo import ingest
from test_enterprise_catalog_v2 import expanded_graph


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


class ModeledWindowTest(unittest.TestCase):
    def setUp(self):
        self.graph = expanded_graph()
        rows = batch("K8S_CAPACITY", 1, "2026-01-01T10:00:00Z")
        inc, = ingest(rows)["incidents"]
        rid, iid = "RUN-ABCDEF0123456789", "INC-CI-INGEST-" + digest(inc)[:32]
        self.run = dict(run_id=rid, incident_id=iid, mode="DEMO")
        self.core = dict(run=self.run, production_authorized=False)
        self.rows = [dict(row, run_id=rid, incident_id=iid) for row in rows]
        root = inc["resource"]
        refs, signals = [], []
        for signal in inc["evidence"]:
            value = digest(dict(run_id=rid, incident_id=iid, signal=signal,
                                correlation_id=inc["id"], resource=root))
            ref = dict(evidence_id="EVD-" + value[:16].upper(), payload_hash=value)
            refs.append(ref)
            signals.append(dict(ref, signal=signal))
        details = dict(root=root, run_id=rid, policy="DENY", production_authorized=False,
                       evidence=refs, verified_signals=signals)
        self.projection = self.graph.project(details, self.run)
        self.context = dict(classification="SYNTHETIC_LAB_CONTEXT", run_id=rid, incident_id=iid,
                            root=root, policy="DENY", rca="UNKNOWN", production_authorized=False,
                            affected=[dict(node_id=root, depth=0)], evidence=refs,
                            projection_sha256=digest(self.projection))

    def test_scoped_replay_preserves_ids_and_projection(self):
        result = run_demo_preview(self.core, self.context, self.rows, self.graph)
        self.assertEqual(result["enterprise_context"], self.projection)
        self.assertEqual(result["copilot"]["sources"], self.context["evidence"])
        self.assertEqual(result["correlation"]["unique"], 4)
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertFalse(result["production_authorized"])
        for key in ("run_id", "incident_id"):
            self.assertEqual(result[key], self.run[key])

    def test_rejects_mixed_profiles_and_relabelled_batch(self):
        for field, value in (("run_id", "RUN-CI-" + "0"*16), ("incident_id", "INC-CI-" + "0"*32),
                             ("run_id", "RUN-" + "0"*16), ("incident_id", "INC-CI-INGEST-" + "0"*32)):
            change = {field: value}
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                run_demo_preview(dict(self.core, run=dict(self.run, **change)),
                                 dict(self.context, **change),
                                 [dict(row, **change) for row in self.rows], self.graph)

    def test_rejects_stale_incomplete_or_foreign_receipts(self):
        refs = self.context["evidence"]
        for changes in (dict(root=ROOT), dict(projection_sha256=None), dict(projection_sha256="0"*64),
                        dict(rca="KNOWN"), dict(evidence=refs[:-1]),
                        dict(evidence=refs[:3] + [refs[0]]),
                        dict(evidence=refs[:3] + [dict(refs[3], payload_hash="a"*64)]),
                        dict(evidence=refs[:3] + [dict(refs[3], evidence_id="EVD-" + "0"*16)])):
            with self.subTest(fields=changes.keys()), self.assertRaises(ValueError):
                run_demo_preview(self.core, dict(self.context, **changes), self.rows, self.graph)
        for records in (self.rows[:-1], self.rows + self.rows[:1], self.rows[:3] + self.rows[:1]):
            with self.assertRaises(ValueError):
                run_demo_preview(self.core, self.context, records, self.graph)


if __name__ == "__main__":
    unittest.main()
