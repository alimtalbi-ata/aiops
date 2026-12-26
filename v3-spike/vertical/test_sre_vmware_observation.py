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

    def test_service_reader_wiring(self):
        from unittest.mock import patch
        from sre_vmware_observation import bind_lab_services
        with patch("sre_vmware_observation.bind_context") as bind, patch("lab_context.dynamic_context") as reader:
            bind_lab_services(self.raw, core_port=18001, token="synthetic-test",
                twin_port=18002, evidence_port=18003, asset_id=self.scope["asset_id"],
                run_id=self.scope["run_id"], now=self.now, expected_incident="ESXI_HOST_DOWN")
            bind.call_args.args[1](self.scope["run_id"])
            reader.assert_called_once_with(18001, "synthetic-test", self.scope["run_id"],
                18002, 18003, self.scope["asset_id"], include_signals=True)
            self.assertEqual(bind.call_args.kwargs["tenant_id"], "synthetic-demo")

    def test_three_incident_envelopes(self):
        for incident, asset in (("VCENTER_API_DOWN", "NODE-CI-ENT-VCENTER-PAR"),
                                ("ESXI_HOST_DOWN", "NODE-CI-ENT-ESXI-PAR"),
                                ("SAN_MULTIPATH_DEGRADED", "NODE-CI-ENT-SAN-PAR")):
            with self.subTest(incident=incident):
                self.setUp()
                self.scope["asset_id"] = asset
                self.raw["asset_id"] = asset
                self.raw["evidence"][0]["asset_id"] = asset
                self.raw["incident_type"] = incident
                self.raw["observation_sha256"] = _digest({k:v for k,v in self.raw.items() if k != "observation_sha256"})
                self.assertEqual(validate_lab(self.raw, **self.scope, now=self.now,
                    expected_incident=incident).incident_type, incident)

    def test_cross_incident_replay(self):
        self.check()
        with self.assertRaises(ContractError):
            validate_lab(self.raw, **self.scope, now=self.now, expected_incident="VCENTER_API_DOWN")

    def test_existing_datacenter_models(self):
        from enterprise_datacenter_scenarios import definitions
        from sre_vmware_crosswalk import crosswalk
        rows = {r["scenario_id"]: r for r in definitions()["items"]}
        for incident in ("ESXI_HOST_DOWN", "SAN_MULTIPATH_DEGRADED"):
            with self.subTest(incident=incident):
                row = rows[incident]
                self.assertEqual(row["metric"], crosswalk(incident)["signal"])
                self.assertEqual(row["classification"], "MODEL_GENERATED")
                self.assertIs(row["measurement_performed"], False)
                self.assertIs(row["action_authorized"], False)
                self.assertEqual(row["operational_decision"], "DENY")

    def test_modeled_signal_semantics(self):
        from enterprise_datacenter_scenarios import batch
        from sre_vmware_observation import validate_modeled_signal
        for incident in ("ESXI_HOST_DOWN", "SAN_MULTIPATH_DEGRADED"):
            for signal in batch(incident, 1, "2026-12-25T12:00:00Z"):
                self.assertIs(validate_modeled_signal(signal, incident)["measurement_performed"], False)
                signal["enterprise"]["scenario"]["metric"] = "unrelated_metric"
                with self.assertRaises(ContractError):
                    validate_modeled_signal(signal, incident)

    def test_normalized_modeled_signal(self):
        from enterprise_datacenter_scenarios import batch
        from enterprise_context import normalize
        from sre_vmware_observation import validate_normalized_modeled_signal
        raw = batch("ESXI_HOST_DOWN", 1, "2026-12-25T12:00:00Z")[0]
        signal = {k: raw[k] for k in ("id", "resource", "severity", "tenant")}
        signal["source"] = raw["kind"] + ":" + raw["source"]
        signal["enterprise"] = normalize(raw["enterprise"], raw["kind"])
        self.assertIs(validate_normalized_modeled_signal(signal, "ESXI_HOST_DOWN")["measurement_performed"], False)
        signal["observation"] = {"metric": "latency_ms"}
        with self.assertRaises(ContractError):
            validate_normalized_modeled_signal(signal, "ESXI_HOST_DOWN")
        del signal["observation"]
        signal["source"] = "metric:foreign"
        with self.assertRaises(ContractError):
            validate_normalized_modeled_signal(signal, "ESXI_HOST_DOWN")

    def test_modeled_context_binding(self):
        from enterprise_datacenter_scenarios import batch
        from enterprise_context import normalize
        from sre_vmware_observation import bind_modeled_context
        from unittest.mock import Mock
        raw = batch("ESXI_HOST_DOWN", 1, "2026-12-25T12:00:00Z")[1]
        signal = {k: raw[k] for k in ("id", "resource", "severity", "tenant")}
        signal["source"] = raw["kind"] + ":" + raw["source"]
        signal["enterprise"] = normalize(raw["enterprise"], raw["kind"])
        self.check()
        core = {"production_authorized": False, "run": {
            "run_id": self.scope["run_id"], "incident_id": "INC-TEST", "mode": "DEMO"}}
        ref = {"evidence_id": "EV-TEST", "payload_hash": "a"*64}
        context = {"classification": "SYNTHETIC_LAB_CONTEXT", "production_authorized": False,
            "policy": "DENY", "run_id": self.scope["run_id"], "root": self.scope["asset_id"],
            "evidence": [ref], "verified_signals": [{**ref, "signal": signal}]}
        reader = Mock(return_value=(core, context))
        result = bind_modeled_context(self.raw, reader, **self.scope,
            now=self.now, expected_incident="ESXI_HOST_DOWN")
        reader.assert_called_once_with(self.scope["run_id"])
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIs(result["measurement_performed"], False)
        signal["enterprise"]["scenario"]["metric"] = "unrelated_metric"
        with self.assertRaises(ContractError):
            bind_modeled_context(self.raw, reader, **self.scope,
                now=self.now, expected_incident="ESXI_HOST_DOWN")

    def test_modeled_review_abstains(self):
        from unittest.mock import patch
        from sre_vmware_observation import review_modeled_context
        context = {"classification": "SYNTHETIC_LAB_CONTEXT", "production_authorized": False,
                   "evidence": [{"evidence_id": "EV-TEST", "payload_hash": "a"*64}]}
        modeled = {"classification": "MODEL_GENERATED", "measurement_performed": False,
                   "operational_decision": "DENY", "action_authorized": False,
                   "production_authorized": False}
        with patch("sre_vmware_observation.bind_modeled_context", return_value=modeled):
            result = review_modeled_context(self.raw, lambda _: ({}, context),
                **self.scope, now=self.now, expected_incident="ESXI_HOST_DOWN")
        self.assertTrue(result["critic"]["evidence_supported"])
        self.assertFalse(result["independent_review_performed"])
        self.assertFalse(result["causality_established"])
        self.assertEqual(result["state"], "UNKNOWN")
        self.assertEqual(result["operational_decision"], "DENY")
        self.assertIsNone(result["resolution_candidate"])
        self.assertIsNone(result["worker_submission"])
