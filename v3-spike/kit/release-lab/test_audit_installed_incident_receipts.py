from hashlib import sha256
import io
import json
import unittest
from zipfile import ZipFile

from audit_installed_incident_receipts import audit, TECHNICAL_SOURCE, TECHNICAL_ARCHIVE
from verify_installed_n8n_binding import verify_binding


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.sha="a"*40
        daemon="dc184688-8b62-4291-862e-bc6bcfd972ef"
        common=dict(result="PASS",receiver_sha=self.sha,receiver_daemon=daemon,execution_submitted=False,
                    production_authorized=False,run_id="RUN-"+"A"*16,incident_id="INC-CI-INGEST-"+"c"*32)
        evidence={"EVD-"+"A"*16:"1"*64,"EVD-"+"B"*16:"2"*64}
        gamma=dict(common,classification="V3_INSTALLED_GAMMA_SYNTHETIC_READBACK",postgres_verified=True,evidence=evidence)
        native=dict(common,classification="V3_INSTALLED_N8N_CANONICAL_ADMISSION",native_cli_exit_success=True,
                    replay_denied=True,evidence=[{"evidence_id":k,"payload_hash":v} for k,v in evidence.items()])
        self.contents={
            "receipt.json":dict(classification="V3_TECHNICAL_CONSOLE_COLD_RECEIVER",result="PASS",source_sha=TECHNICAL_SOURCE,
                archive_sha256=TECHNICAL_ARCHIVE,images=13,containers=13,product_build=False,production_authorized=False,receiver_daemon=daemon),
            "business-startup.json":dict(classification="V3_OCI_BUSINESS_STARTUP_ONLY",result="PASS",receiver_daemon=daemon,
                technical_containers=13,addon_containers=7,technical_ids_unchanged=True,execution_submitted=False,production_authorized=False),
            "installed-incident.json":gamma,"installed-n8n.json":native,
            "installed-incident-binding.json":verify_binding(gamma,native,receiver_sha=self.sha,receiver_daemon=daemon),
            "installed-glpi.json":dict(common,classification="V3_INSTALLED_GLPI_SYNTHETIC_PROJECTION",evidence=evidence,
                native_fixture_created=True,rest_readback_unchanged=True,copilot_followup_posted=False,ticket_id=1),
        }

    def zipped(self, changes=None):
        target=io.BytesIO()
        with ZipFile(target,"w") as archive:
            for name,obj in {**self.contents,**(changes or {})}.items():
                if obj is not None:
                    archive.writestr(name,json.dumps(obj))
        return target.getvalue()

    def read(self, data, **kw):
        return audit(data,sha256(data).hexdigest(),self.sha,**kw)

    def test_exact_receipts(self):
        self.assertFalse(self.read(self.zipped())["glpi_verified"])
        self.assertEqual(self.read(self.zipped(),glpi=True)["ticket_id"],1)

    def test_wrong_digest_or_receipts(self):
        with self.assertRaisesRegex(ValueError,"archive identity"):
            audit(self.zipped(),"0"*64,self.sha)
        variants=[
            ({"installed-n8n.json":None}, "missing receipt"),
            ({"../foreign.json":{}}, "archive members"),
            ({"installed-incident-binding.json":{}}, "differs"),
            ({"installed-glpi.json":{}}, "GLPI receipt"),
            ({"cold-startup-failure.json":{}}, "conflicting startup"),
        ]
        for change, message in variants:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError,message):
                    self.read(self.zipped(change),glpi=True)
