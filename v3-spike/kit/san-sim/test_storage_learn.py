import base64
import hashlib
import json
import shutil
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from storage_play import play, COMPOSE, PlayInterrupted
from storage_learn import learn_from_play, read_learn, LEARN_DIR

RUN = "RUN-1234567890ABCDEF"
INSTANCE = "11111111-2222-3333-4444-555555555555"


def response(row, phase, rev):
    profile, scenario = row
    return {"run_id": RUN, "profile": profile, "scenario": scenario,
            "phase": phase, "revision": rev, "simulator_instance": INSTANCE,
            "simulated": True, "physical_io_verified": False, "production_authorized": False}


def draft(row, rev, phase="BASELINE"):
    packet = response(row, "unused", rev)
    packet.update(api_version="aiops-storage-mock/v1", resource="bundle", vendor_api_compatible=False)
    raw = json.dumps(packet).encode()
    digest = hashlib.sha256(raw).hexdigest()
    identity = {"sim_run_id": RUN, "simulator_instance": INSTANCE, "revision": rev, "profile": row[0]}
    healthy = phase in ("BASELINE", "RESTORED")
    signals = {"active_paths": 2 if healthy else 1, "quota_free_bytes": 100 if healthy else 0,
               "target_within_rpo": healthy, "replication_link_up": phase != "DEGRADED"}
    return {"result": "STORAGE_EVIDENCE_DRAFT_ONLY",
            **{k: False for k in ("submitted", "core_written", "evidence_written",
                                   "action_authorized", "physical_io_verified", "production_authorized")},
            "evidence_request": {"source": "aiops-storage-sim-lab/v1",
                                 "external_id": f"{RUN}:{INSTANCE}:{rev}",
                                 "payload": {**identity, "schema": "aiops-storage-evidence-draft/v1",
                                             "signals": signals, "scenario": row[1],
                                             "input_sha256": digest,
                                             "source_packet_base64": base64.b64encode(raw).decode()},
                                 "provenance": {**identity, "source_contract": "aiops-storage-mock/v1",
                                                "synthetic": True, "scope": "LAB", "input_sha256": digest}}}


def mock_runner(row, phases):
    items = []
    for rev, phase in enumerate(phases, 1):
        for doc in (response(row, phase, rev), draft(row, rev, phase)):
            items.append(SimpleNamespace(stdout=json.dumps(doc)))
    return Mock(side_effect=items)


class StorageLearnTests(unittest.TestCase):
    def setUp(self):
        self.tmp = LEARN_DIR / "tests"
        self.tmp.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if self.tmp.exists():
            shutil.rmtree(self.tmp)

    def test_learn_persists_after_successful_play(self):
        """Test positif: play complete -> learn record with complete=true, no cause."""
        row = ("ontap", "path-loss")
        runner = mock_runner(row, ["BASELINE", "DEGRADED", "RESTORED"])
        receipt = play("storage.block.ontap.path-loss", runner=runner, run_id=RUN)
        self.assertTrue(receipt["complete"])
        record = learn_from_play(receipt, "storage.block.ontap.path-loss", store_dir=self.tmp, run_id=RUN)
        self.assertEqual(record["scenario_id"], "storage.block.ontap.path-loss")
        self.assertEqual(record["family"], "block")
        self.assertEqual(record["profile"], "ontap")
        self.assertEqual(record["simulator_scenario"], "path-loss")
        self.assertTrue(record["complete"])
        self.assertEqual(record["final_phase"], "RESTORED")
        self.assertIsNone(record["cause"])
        self.assertFalse(record["production_authorized"])
        self.assertFalse(record["enterprise_ingested"])
        self.assertFalse(record["canonical_incident_admitted"])
        read_back = read_learn(RUN, store_dir=self.tmp)
        self.assertEqual(read_back["sim_run_id"], RUN)
        self.assertTrue(read_back["complete"])

    def test_learn_records_interrupted_play_without_retry(self):
        """Test de refus: play interrompu (CalledProcessError) -> learn avec complete=false et cause,
        pas de production_authorized, pas de retry."""
        failure = subprocess.CalledProcessError(1, ["docker", "exec"], stderr="controller rejected operation status=500")
        runner = Mock(side_effect=failure)
        try:
            play("storage.block.ontap.path-loss", runner=runner, run_id=RUN)
        except PlayInterrupted as error:
            receipt = error.receipt
        self.assertFalse(receipt["complete"])
        self.assertEqual(receipt["last_observed_phase"], None)
        self.assertEqual(receipt["final_phase"], None)
        record = learn_from_play(receipt, "storage.block.ontap.path-loss", store_dir=self.tmp, run_id=RUN)
        self.assertFalse(record["complete"])
        self.assertIsNotNone(record["cause"])
        self.assertFalse(record["production_authorized"])
        self.assertFalse(record["enterprise_ingested"])
        self.assertFalse(record["canonical_incident_admitted"])
        read_back = read_learn(RUN, store_dir=self.tmp)
        self.assertFalse(read_back["complete"])
        self.assertIsNotNone(read_back["cause"])

    def test_unknown_scenario_refused_before_learn(self):
        runner = Mock()
        with self.assertRaises(ValueError):
            learn_from_play({"complete": True, "phases": [], "sim_run_id": RUN},
                            "storage.block.ontap.missing", store_dir=self.tmp, run_id=RUN)
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
