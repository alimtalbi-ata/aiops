import unittest
from unittest.mock import patch, Mock

from storage_play_publication import publish_bound_model


class PublicationLinkTests(unittest.TestCase):
    def test_explicit_one_attempt_keeps_observed_and_model_evidence_distinct(self):
        binding = {"sim_run_id": "RUN-1234567890ABCDEF",
                   "play_receipt_sha256": "a" * 64}
        publication = {"scenario_id": "storage.block.ontap.path-loss",
                       "classification": "SYNTHETIC_LAB_PUBLICATION",
                       "production_authorized": False,
                       "run_id": "RUN-ABCDEF0123456789",
                       "incident_id": "INC-CI-INGEST-" + "b" * 32,
                       "evidence_count": 4,
                       "core_evidence_readback_reported": True}
        publisher = Mock()
        with patch("storage_play_publication.bind_play_receipt", return_value=binding), \
             patch("storage_ingestion_adapter.publish_lab", return_value=publication) as send:
            result = publish_bound_model({}, "storage.block.ontap.path-loss",
                                         1, 18110, 18112, "x" * 40,
                                         publisher=publisher)
        send.assert_called_once()
        self.assertEqual(result["sim_run_id"], binding["sim_run_id"])
        self.assertNotEqual(result["sim_run_id"], result["core_run_id"])
        self.assertFalse(result["observed_drafts_persisted"])
        self.assertFalse(result["gamma_readback_qualified"])
        self.assertFalse(result["production_authorized"])

    def test_uncertain_publication_failure_is_not_retried(self):
        binding = {"sim_run_id": "RUN-1234567890ABCDEF",
                   "play_receipt_sha256": "a" * 64}
        sender = Mock()
        with patch("storage_play_publication.bind_play_receipt", return_value=binding), \
             patch("storage_ingestion_adapter.publish_lab",
                   side_effect=TimeoutError("ambiguous write")) as send:
            with self.assertRaises(TimeoutError):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=sender)
            send.assert_called_once()

    def test_invalid_play_or_missing_publisher_cannot_publish(self):
        sender = Mock()
        with patch("storage_play_publication.bind_play_receipt", side_effect=ValueError("invalid")), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            with self.assertRaises(ValueError):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=sender)
            send.assert_not_called()
        with patch("storage_play_publication.bind_play_receipt", return_value={"sim_run_id": "RUN-1234567890ABCDEF", "play_receipt_sha256": "a"*64}), \
             patch("storage_ingestion_adapter.publish_lab") as send:
            with self.assertRaisesRegex(ValueError, "trusted publisher"):
                publish_bound_model({}, "storage.block.ontap.path-loss",
                                    1, 18110, 18112, "x" * 40, publisher=None)
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
