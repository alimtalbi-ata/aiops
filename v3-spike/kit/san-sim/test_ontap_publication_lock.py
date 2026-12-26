"""Regression tests for the ONTAP publication lock."""
import multiprocessing
import os
import json
import sqlite3
from types import SimpleNamespace
import tempfile
import unittest
from ontap_core_publications import _publication_lock, OntapCorePublications


def holder(path, ready, release):
    with _publication_lock(path):
        ready.set()
        release.wait(5)


def waiter(path, entered):
    with _publication_lock(path):
        entered.set()


class PublicationLockTests(unittest.TestCase):
    def test_cross_process_serialization(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "publication.sqlite")
            ctx = multiprocessing.get_context("spawn")
            ready, release, entered = ctx.Event(), ctx.Event(), ctx.Event()
            first = ctx.Process(target=holder, args=(path, ready, release))
            second = ctx.Process(target=waiter, args=(path, entered))
            first.start()
            try:
                self.assertTrue(ready.wait(3))
                second.start()
                self.assertFalse(entered.wait(0.2))
                release.set()
                self.assertTrue(entered.wait(3))
            finally:
                release.set()
                first.join(4)
                if second.pid is not None:
                    second.join(4)
                for process in (first, second):
                    if process.pid is not None and process.is_alive():
                        process.terminate()
                        process.join()
            self.assertEqual(first.exitcode, 0)
            self.assertEqual(second.exitcode, 0)

    def test_read_only_status_tracks_core_then_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "publication.sqlite")
            store = OntapCorePublications(path)
            scope = SimpleNamespace(tenant="synthetic-demo", run_id="RUN-AAAAAAAAAAAAAAAA")
            self.assertFalse(store.publication_status(scope)["core_published"])
            receipt = {"production_authorized": False, "source_tenant": "synthetic-demo", "source_fingerprint": "fingerprint",
                       "core": {"production_authorized": False,
                                "run": {"run_id": "RUN-CORE-1", "incident_id": "INC-CORE-1",
                                        "mode": "DEMO"}}}
            with sqlite3.connect(path) as db:
                db.execute("INSERT INTO ontap_core_publications VALUES (?,?,?,?)",
                           (scope.run_id, "fingerprint", "RUN-CORE-1", json.dumps(receipt)))
            status = store.publication_status(scope)
            self.assertTrue(status["core_published"])
            self.assertFalse(status["evidence_copied"])
            self.assertFalse(status["core_readback_verified"])
            self.assertFalse(status["evidence_readback_verified"])
            self.assertFalse(status["source_to_core_provenance_verified"])
            receipt["published_evidence_ids"] = ["EVD-COPY-1", "EVD-COPY-2"]
            with sqlite3.connect(path) as db:
                db.execute("UPDATE ontap_core_publications SET receipt=? WHERE source_run=?",
                           (json.dumps(receipt), scope.run_id))
            status = store.publication_status(scope)
            self.assertTrue(status["evidence_copied"])
            self.assertFalse(status["evidence_readback_verified"])
            self.assertEqual(status["published_evidence_ids"], ["EVD-COPY-1", "EVD-COPY-2"])
            with self.assertRaises(ValueError):
                store.publication_status(SimpleNamespace(tenant="other", run_id=scope.run_id))
            receipt["production_authorized"] = True
            with sqlite3.connect(path) as db:
                db.execute("UPDATE ontap_core_publications SET receipt=? WHERE source_run=?",
                           (json.dumps(receipt), scope.run_id))
            with self.assertRaises(ValueError):
                store.publication_status(scope)

    def test_exception_releases_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "publication.sqlite")
            with self.assertRaises(RuntimeError):
                with _publication_lock(path):
                    raise RuntimeError("interrupted")
            with _publication_lock(path):
                self.assertTrue(os.path.isfile(path + ".publish.lock"))


if __name__ == "__main__":
    unittest.main()
