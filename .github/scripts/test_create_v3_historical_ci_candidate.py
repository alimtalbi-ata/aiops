import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from create_v3_historical_ci_candidate import CandidateError, create_candidate


class HistoricalCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.original_cwd = Path.cwd()
        self.env = os.environ.copy()
        self.env.update({
            "GIT_AUTHOR_NAME": "CI test",
            "GIT_AUTHOR_EMAIL": "ci@example.invalid",
            "GIT_COMMITTER_NAME": "CI test",
            "GIT_COMMITTER_EMAIL": "ci@example.invalid",
        })
        self.git("init", "-q")
        self.git("config", "user.name", "CI test")
        self.git("config", "user.email", "ci@example.invalid")
        (self.repo / "base.txt").write_text("base\n")
        self.git("add", "base.txt")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "candidate-head")
        (self.repo / "head.txt").write_text("head\n")
        self.git("add", "head.txt")
        self.git("commit", "-qm", "head")
        self.head = self.git("rev-parse", "HEAD")
        os.chdir(self.repo)

    def tearDown(self):
        os.chdir(self.original_cwd)
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def test_candidate_has_exact_ordered_parents_and_no_ref_update(self):
        before = self.git("rev-parse", "HEAD")
        receipt = create_candidate(self.base, self.head)
        self.assertEqual(receipt["parents"], [self.base, self.head])
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(receipt["candidate_sha"], self.git("rev-parse", receipt["candidate_sha"]))

    def test_missing_base_stops_before_candidate(self):
        with self.assertRaisesRegex(CandidateError, "object unavailable"):
            create_candidate("0" * 40, self.head)

    def test_conflict_stops_before_candidate(self):
        self.git("checkout", "-q", self.base)
        (self.repo / "base.txt").write_text("base changed\n")
        self.git("commit", "-qam", "conflicting base")
        conflicting_base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "conflicting-head", self.base)
        (self.repo / "base.txt").write_text("head changed\n")
        self.git("commit", "-qam", "conflicting head")
        conflicting_head = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(CandidateError, "conflicted"):
            create_candidate(conflicting_base, conflicting_head)


if __name__ == "__main__":
    unittest.main()
