import unittest
from datetime import datetime, timezone, timedelta
from incident_adapter_contract import SCHEMA, LAB_CLASSIFICATION, _digest, ContractError
from sre_vmware_observation import validate_lab

class VMwareObservationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        self.scope = dict(tenant_id="synthetic-demo", asset_id="NODE-CI-ENT-ESXI-PAR", run_id="RUN-TEST")
        stamp = "2026-12-25T12:00:00Z"
        self.raw = dict(schema=SCHEMA, classification=LAB_CLASSIFICATION, mode="DEMO",
            **self.scope, incident_id="INC-TEST", incident_type="ESXI_HOST_DOWN",
            window_start=stamp, window_end=stamp, evidence=[dict(ref_id="EV-TEST",
            sha256="a"*64, observed_at=stamp, **self.scope)],
            production_authorized=False, action_authorized=False, operational_decision="DENY")

    def check(self, now=None):
        self.raw["observation_sha256"] = _digest({k:v for k,v in self.raw.items() if k != "observation_sha256"})
        return validate_lab(self.raw, **self.scope, now=now or self.now, expected_incident="ESXI_HOST_DOWN")

    def test_valid_fixture(self):
        self.assertEqual(self.check().incident_type, "ESXI_HOST_DOWN")

    def test_stale(self):
        with self.assertRaises(ContractError):
            self.check(self.now + timedelta(seconds=301))

    def test_missing(self):
        self.raw["evidence"] = []
        with self.assertRaises(ContractError):
            self.check()

    def test_foreign(self):
        self.raw["evidence"][0]["asset_id"] = "FOREIGN"
        with self.assertRaises(ContractError):
            self.check()

    def test_authority(self):
        self.raw["action_authorized"] = True
        with self.assertRaises(ContractError):
            self.check()

    def bind(self, payload_hash="a"*64, root=None, stamp="2026-12-25T12:00:00Z"):
        from sre_vmware_observation import bind_context
        self.check()
        core = {"production_authorized": False, "run": {
            "run_id": self.scope["run_id"], "incident_id": "INC-TEST", "mode": "DEMO"}}
        context = {"classification": "SYNTHETIC_LAB_CONTEXT", "production_authorized": False,
            "policy": "DENY", "run_id": self.scope["run_id"],
            "root": root or self.scope["asset_id"],
            "evidence": [{"evidence_id": "EV-TEST", "payload_hash": payload_hash}]}
        context["verified_signals"] = [{**context["evidence"][0], "signal": {"enterprise": {
            "asset_id": self.scope["asset_id"], "occurred_at": stamp}}}]
        return bind_context(self.raw, lambda _: (core, context), **self.scope,
                            now=self.now, expected_incident="ESXI_HOST_DOWN")

    def test_bound_reference(self):
        self.assertEqual(self.bind().incident_id, "INC-TEST")

    def test_changed_reference(self):
        with self.assertRaises(ContractError):
            self.bind(payload_hash="b"*64)

    def test_foreign_context(self):
        with self.assertRaises(ContractError):
            self.bind(root="FOREIGN")

    def test_independent_timestamp_mismatch(self):
        with self.assertRaises(ContractError):
            self.bind(stamp="2026-12-25T11:59:59Z")
