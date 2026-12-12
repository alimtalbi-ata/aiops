"""Fast exact-profile and non-remediation contracts for the common receiver."""
import copy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from common_oci_cold_receiver import BUSINESS_BRANCH, IDENTITY, base_identity
from test_v2_n8n_glpi_business import DAEMON, RUN, fixture, g, n

ROOT=Path(__file__).resolve().parents[3]
PIN=ROOT/".github/lab-pins/common-oci-5fcc6c3e.json"
DIGEST="57a67c09eb4d51007fb2a9119328428d5e6ecd7bc0331decff62d855afbf1766"

class CommonContract(TestCase):
    def test_isolated_branch_and_pins(self):
        with patch("common_oci_cold_receiver.require_disposable") as gate:
            source,expected=base_identity(PIN,DIGEST,business=True)
            gate.assert_called_once_with(BUSINESS_BRANCH)
            self.assertEqual(source,IDENTITY[0])
            self.assertNotEqual(DAEMON,expected.producer_daemon)
            with self.assertRaises(ValueError):
                base_identity(PIN,"0"*64,business=True)

    def test_native_ticket_projection_refuses_old_or_mutated_intake(self):
        with patch("common_oci_cold_receiver.require_disposable"):
            source,p=base_identity(PIN,DIGEST,business=True)
            row=fixture()
            row.update(source_sha=source,bom_sha256=p.bom_sha,archive_sha256=p.archive_sha)
            def project(value,daemon=DAEMON,run=RUN):
                return g.project_common(value,daemon,run,(PIN,DIGEST),source,p.bom_sha,p.archive_sha)
            with self.assertRaises(ValueError):
                project(row) # old V2 scenario ID
            for key in ("canonical","gateway_receipt"):
                row[key]["incident_id"]=n.event_incident(n.COMMON_EVENT)
            fields=project(row)
            self.assertIn("Operational decision: DENY",fields["content"])
            self.assertIn(RUN,fields["content"])
            self.assertEqual(n.validate_result(dict(matches=[],runs_total=0,incidents_total=0),
                 dict(matches=[row["canonical"]],runs_total=1,incidents_total=1),
                 row["gateway_receipt"],event=n.COMMON_EVENT),row["canonical"])
            for key,value in (("execution_receipts",1),("action_authorized",True),("source_sha","0"*40)):
                bad=copy.deepcopy(row);bad[key]=value
                with self.assertRaises(ValueError): project(bad)
            with self.assertRaises(ValueError): project(row,p.producer_daemon)
            with self.assertRaises(ValueError): project(row,run="RUN-FFFFFFFFFFFFFFFF")
