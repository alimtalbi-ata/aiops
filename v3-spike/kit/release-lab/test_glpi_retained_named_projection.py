"""Exact retained-lab ticket projection, without opening GLPI or a database."""
import copy
import importlib
from pathlib import Path
import unittest

m = importlib.import_module("full-enterprise-glpi-intake")
PINS = m.read_json(Path(m.__file__).resolve().parents[3] / ".github/lab-pins/e17-named-ab91c2c9.json")
RUN = "RUN-AAAAAAAAAAAAAAAA"
DAEMON = "12345678-1234-1234-1234-123456789abc"

def intake():
    return dict(
        classification="V3_FULL_ENTERPRISE_INSTALLED_N8N_INTAKE_ONLY",
        result="PASS", source_sha=m.NAMED_SOURCE, receiver_daemon=DAEMON,
        bom_sha256=PINS["bom_sha256"], archive_sha256=PINS["content_tar_sha256"],
        executions=1, execution_receipts=0, action_authorized=False,
        production_authorized=False,
        canonical=dict(run_id=RUN, incident_id=m.INCIDENT, mode="DEMO", status="CREATED",
                       scenario_id="N8N-SYNTHETIC-INTAKE", synthetic=True,
                       tenant="synthetic-demo", execution_receipts=0, nonpending_stages=0, gates=0),
        gateway_receipt=dict(classification="V3_N8N_SYNTHETIC_INTAKE_ONLY",
                             incident_id=m.INCIDENT, run_id=RUN, core_status="CREATED",
                             execution_submitted=False, action_authorized=False,
                             production_authorized=False),
    )

class RetainedProjection(unittest.TestCase):
    def test_builds_existing_synthetic_ticket_shape_without_side_effects(self):
        row = intake()
        before = copy.deepcopy(row)
        ticket = m.project_retained_named(row, DAEMON, RUN)
        self.assertIn(RUN, ticket["name"])
        self.assertIn(m.INCIDENT, ticket["content"])
        self.assertIn("Operational decision: DENY", ticket["content"])
        self.assertEqual(row, before)

    def test_rejects_foreign_installation_and_action_claims(self):
        for key, value in (("source_sha", m.SOURCE), ("receiver_daemon", PINS["producer_daemon_id"]),
                           ("bom_sha256", "sha256:" + "1"*64), ("archive_sha256", "sha256:" + "2"*64),
                           ("production_authorized", True), ("action_authorized", True)):
            with self.subTest(key=key):
                row = intake()
                row[key] = value
                with self.assertRaises(ValueError):
                    m.project_retained_named(row, DAEMON, RUN)
        with self.assertRaises(ValueError):
            m.project_retained_named(intake(), PINS["producer_daemon_id"], RUN)

    def test_rejects_another_run_even_if_its_receipt_is_self_consistent(self):
        foreign = "RUN-BBBBBBBBBBBBBBBB"
        row = intake()
        row["canonical"]["run_id"] = row["gateway_receipt"]["run_id"] = foreign
        with self.assertRaises(ValueError):
            m.project_retained_named(row, DAEMON, RUN)

if __name__ == "__main__":
    unittest.main()
