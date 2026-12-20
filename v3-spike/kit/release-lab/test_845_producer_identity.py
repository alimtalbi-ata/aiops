import copy
import unittest
from pathlib import Path
from full_enterprise_producer_pins import verify_qualified_gamma_oci, read_json, REPOSITORY, REPOSITORY_ID, WORKFLOW


class ProducerIdentity(unittest.TestCase):
    def test_exact_profile_and_changed_metadata(self):
        pin = read_json(Path(__file__).resolve().parents[3] / ".github/lab-pins/full-enterprise-e4e006c.json")
        repo = dict(id=REPOSITORY_ID, full_name=REPOSITORY)
        run = dict(id=50549280079, head_branch="fix/enterprise-consensus-verdict-20261219",
                   head_sha="e4e006cff5cd36828135a31c550b767aaad444d3", path=WORKFLOW, event="push",
                   repository=repo, head_repository=repo, run_attempt=1, status="completed", conclusion="success")
        origin = dict(id=run["id"], repository_id=repo["id"], head_repository_id=repo["id"],
                      head_branch=run["head_branch"], head_sha=run["head_sha"])
        listing = dict(total_count=2, artifacts=[dict(row, name=name, expired=False, workflow_run=origin)
                       for name,row in pin["artifacts"].items()])
        result = verify_qualified_gamma_oci(pin, run, listing)
        self.assertEqual(result["stage"], "METADATA_VERIFIED_ONLY")
        for change in (dict(id=50548557735), dict(head_sha="0"*40), dict(run_attempt=2), dict(conclusion="failure")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_qualified_gamma_oci(pin, dict(run, **change), listing)
        altered = copy.deepcopy(listing)
        altered["artifacts"][0]["digest"] = "sha256:"+"0"*64
        with self.assertRaises(ValueError):
            verify_qualified_gamma_oci(pin, run, altered)
