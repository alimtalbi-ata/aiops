import unittest
import e17_payment_845 as p


class PaymentBinding(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY="alimtalbi-ata/aiops", GITHUB_REF_NAME=p.BRANCH,
                        GITHUB_EVENT_NAME="push", GITHUB_RUN_ATTEMPT="1", E17_SIGNED_COLD="1")
        self.cold = dict(source_sha=p.SOURCE, producer_run=p.RUN, archive_sha256=p.ARCHIVE,
                         bom_sha256=p.BOM, production_authorized=False)
        self.sealed = dict(source_sha=p.SOURCE, bom_sha256=p.BOM, profile_sha256=p.PROFILE,
                           runtime_qualified=False, production_authorized=False)

    def test_exact(self):
        p.bind(self.env, self.cold, self.sealed)

    def test_reject_foreign_or_replayed(self):
        for key, value in (("GITHUB_REF_NAME", "other"), ("GITHUB_RUN_ATTEMPT", "2"),
                           ("E17_SIGNED_CONSOLES", "1"), ("GITHUB_EVENT_NAME", "pull_request")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.bind(dict(self.env, **{key:value}), self.cold, self.sealed)
        for key in ("producer_run", "archive_sha256", "source_sha", "bom_sha256", "production_authorized"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.bind(self.env, dict(self.cold, **{key:"foreign"}), self.sealed)
        for key in ("source_sha", "profile_sha256", "runtime_qualified", "production_authorized"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.bind(self.env, self.cold, dict(self.sealed, **{key:"foreign"}))
