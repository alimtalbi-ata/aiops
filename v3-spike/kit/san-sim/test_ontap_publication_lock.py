"""Regression tests for the ONTAP publication lock."""
import multiprocessing
import os
import tempfile
import unittest
from ontap_core_publications import _publication_lock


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
