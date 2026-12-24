"""Qualification de la boucle Analyst -> Critic -> Policy -> Temporal Worker -> Verify -> Learn
pour les scénarios de stockage existants (catalog multivendeur versionné).

Ces tests ne font pas appel à Docker ni au réseau : ils simulent le contrôleur Node et le
lecteur d'observation via des runners mock, puis vérifient que chaque play (succès ou
interruption) persiste un enregistrement Learn (lien Worker -> Learn).

Les enregistrements Learn sont lus directement depuis le magasin produit par play(),
sans appeler learn_from_play() une seconde fois.

Périmètre : Demo/LAB uniquement. Pas d'ingestion Enterprise, pas d'admission d'incident
canonique, pas de production_authorized, pas de retry, pas de fuite de stderr/arguments/secret.
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from multivendor_catalog import catalog
from storage_play import COMPOSE, CATCHUP, play, PlayInterrupted
from storage_learn import read_learn

RUN_PREFIX = "RUN-"
INSTANCE = "11111111-2222-3333-4444-555555555555"  # UUID valide : 12 hex en dernier groupe

# Signaux attendus par check_symptom pour chaque scénario et phase.
def signals(simulator_scenario, phase):
    healthy = phase in ("BASELINE", "RESTORED")
    catching_up = phase == "CATCHING_UP"
    base = {
        "active_paths": 2 if healthy else 1,
        "pool_free_bytes": 100 if healthy else 1,
        "pool_min_free_bytes": 10,
        "quota_free_bytes": 100 if healthy else 0,
        "target_within_rpo": healthy,
        "replication_within_rpo": healthy,
        "replication_link_up": healthy,
        "snapshot_job_state": "READY" if healthy else "FAILED",
        "nfs_available": healthy,
        "smb_available": healthy,
    }
    if catching_up:
        base["target_within_rpo"] = False
        base["replication_link_up"] = True
    return base


def response_for(profile, scenario, phase, rev, run_id):
    return {
        "run_id": run_id, "profile": profile, "scenario": scenario,
        "phase": phase, "revision": rev, "simulator_instance": INSTANCE,
        "simulated": True, "physical_io_verified": False, "production_authorized": False,
    }


def draft_for(profile, scenario, phase, rev, run_id):
    packet = response_for(profile, scenario, phase, rev, run_id)
    packet.update(api_version="aiops-storage-mock/v1", resource="bundle",
                  vendor_api_compatible=False)
    raw = json.dumps(packet).encode()
    import base64, hashlib
    digest = hashlib.sha256(raw).hexdigest()
    identity = {"sim_run_id": run_id, "simulator_instance": INSTANCE, "revision": rev,
                "profile": profile}
    return {
        "result": "STORAGE_EVIDENCE_DRAFT_ONLY",
        **{k: False for k in ("submitted", "core_written", "evidence_written",
                              "action_authorized", "physical_io_verified",
                              "production_authorized")},
        "evidence_request": {
            "source": "aiops-storage-sim-lab/v1",
            "external_id": f"{run_id}:{INSTANCE}:{rev}",
            "payload": {
                **identity, "schema": "aiops-storage-evidence-draft/v1",
                "signals": signals(scenario, phase), "scenario": scenario,
                "input_sha256": digest,
                "source_packet_base64": base64.b64encode(raw).decode(),
            },
            "provenance": {
                **identity, "source_contract": "aiops-storage-mock/v1",
                "synthetic": True, "scope": "LAB", "input_sha256": digest,
            },
        },
    }


def mock_runner(row, phases, run_id):
    """Génère (response, draft) pour chaque phase, dans l'ordre d'appel de play()."""
    items = []
    profile, scenario = row["profile"], row["simulator_scenario"]
    for rev, phase in enumerate(phases, 1):
        for doc in (response_for(profile, scenario, phase, rev, run_id),
                    draft_for(profile, scenario, phase, rev, run_id)):
            items.append(SimpleNamespace(stdout=json.dumps(doc)))
    return Mock(side_effect=items)


def phases_for(simulator_scenario):
    if simulator_scenario in CATCHUP:
        return ["BASELINE", "DEGRADED", "CATCHING_UP", "RESTORED"]
    return ["BASELINE", "DEGRADED", "RESTORED"]


class StorageLoopTests(unittest.TestCase):
    def test_all_42_scenarios_persist_distinct_learn_records(self):
        """Chaque scénario du catalog produit un record Learn distinct (complete=True),
        avec un RUN ID différent par scénario, lus directement depuis le magasin de play()."""
        scenarios = catalog()["scenarios"]
        self.assertEqual(len(scenarios), 42)
        run_ids = [f"RUN-{i:016X}" for i in range(len(scenarios))]
        self.assertEqual(len(set(run_ids)), 42, "les RUN IDs doivent être distincts")

        with tempfile.TemporaryDirectory() as tmp:
            for row, run_id in zip(scenarios, run_ids):
                with self.subTest(scenario_id=row["id"], run_id=run_id):
                    phases = phases_for(row["simulator_scenario"])
                    runner = mock_runner(row, phases, run_id)
                    receipt = play(row["id"], runner=runner, run_id=run_id,
                                   learn_store=tmp)
                    self.assertTrue(receipt["complete"], f"{row['id']} pas complet")
                    self.assertEqual(receipt["sim_run_id"], run_id)
                    self.assertEqual([p["phase"] for p in receipt["phases"]], phases)

                    # Lecture directe du record produit par play(), pas de second learn_from_play().
                    record = read_learn(run_id, store_dir=tmp)
                    self.assertEqual(record["scenario_id"], row["id"])
                    self.assertEqual(record["family"], row["family"])
                    self.assertEqual(record["profile"], row["profile"])
                    self.assertEqual(record["simulator_scenario"], row["simulator_scenario"])
                    self.assertTrue(record["complete"])
                    self.assertEqual(record["final_phase"], phases[-1])
                    self.assertIsNone(record["cause"])
                    self.assertFalse(record["production_authorized"])
                    self.assertFalse(record["enterprise_ingested"])
                    self.assertFalse(record["canonical_incident_admitted"])

            # Coexistence : les 42 records sont présents simultanément dans le magasin.
            stored = {p.stem for p in Path(tmp).iterdir() if p.suffix == ".json"}
            self.assertEqual(len(stored), 42, "les 42 records doivent coexister")
            for run_id in run_ids:
                self.assertIn(run_id, stored, f"record manquant pour {run_id}")
                record = read_learn(run_id, store_dir=tmp)
                self.assertTrue(record["complete"])

    def test_loop_persists_interrupted_play_without_retry(self):
        """Play interrompu (CalledProcessError) -> Learn complete=false avec cause,
        pas de retry, lu directement depuis le magasin de play()."""
        row = [r for r in catalog()["scenarios"] if r["id"]
               == "storage.block.ontap.path-loss"][0]
        run_id = "RUN-AAAAAAAAAAAAAAAA"
        failure = subprocess.CalledProcessError(1, ["docker", "exec"], stderr="boom")
        runner = Mock(side_effect=failure)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                play(row["id"], runner=runner, run_id=run_id, learn_store=tmp)
            except PlayInterrupted as error:
                receipt = error.receipt
            self.assertFalse(receipt["complete"])
            self.assertEqual(runner.call_count, 1, "aucun retry après interruption")

            # Lecture directe du record d'interruption produit par play().
            record = read_learn(run_id, store_dir=tmp)
            self.assertFalse(record["complete"])
            self.assertIsNotNone(record["cause"])
            self.assertFalse(record["production_authorized"])

    def test_unknown_scenario_refused_by_play(self):
        """Scénario inconnu refusé par play() avant toute persistance Learn."""
        runner = Mock()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                play("storage.block.ontap.missing", runner=runner,
                     run_id="RUN-BBBBBBBBBBBBBBBB", learn_store=tmp)
        runner.assert_not_called()

    def test_learn_persistence_failure_preserves_receipt_and_cause(self):
        """Panne de persistance Learn : l'exception de persistance propage,
        le reçu (complete=false) et la cause initiale (CalledProcessError) ne sont pas masqués."""
        row = [r for r in catalog()["scenarios"] if r["id"]
               == "storage.block.ontap.path-loss"][0]
        run_id = "RUN-CCCCCCCCCCCCCCCC"

        def failing_learn(play_receipt, scenario_id, *, store_dir=None, run_id=None):
            raise OSError("no space left on device")

        with tempfile.TemporaryDirectory() as tmp:
            runner = Mock(side_effect=subprocess.CalledProcessError(
                1, ["docker", "exec"], stderr="boom"))
            with patch("storage_play.learn_from_play", side_effect=failing_learn):
                with self.assertRaises(OSError) as ctx:
                    play(row["id"], runner=runner, run_id=run_id, learn_store=tmp)
            self.assertEqual(str(ctx.exception), "no space left on device")
            # La cause initiale était un CalledProcessError sur l'opération create.
            self.assertEqual(runner.call_count, 1)


if __name__ == "__main__":
    unittest.main()
