"""Focused admission-boundary tests for the separate synthetic-intake profile."""
import unittest
from types import SimpleNamespace
from full_enterprise_intake_profile import BRANCH, GLPI_BRANCH, READBACK_BRANCH, receiver_branch

STARTUP = "archive/v3-full-enterprise-novashop-receiver-20261213"
PIN = dict(GITHUB_REPOSITORY="alimtalbi-ata/aiops",GITHUB_REF_NAME=BRANCH,
           GITHUB_RUN_ATTEMPT="1",GITHUB_ACTIONS="true",RUNNER_ENVIRONMENT="github-hosted",
           V3_FULL_INSTALLED_N8N_INTAKE="1")

class IntakeProfile(unittest.TestCase):
    def test_existing_startup_stays_closed_to_intake(self):
        args = SimpleNamespace(converged_enterprise=True)
        self.assertEqual(receiver_branch(args, STARTUP, {}), STARTUP)
        with self.assertRaises(ValueError):
            receiver_branch(args, STARTUP, PIN)

    def test_narrow_scope_is_pinned(self):
        args = SimpleNamespace(converged_enterprise=True, converged_intake_only=True)
        self.assertEqual(receiver_branch(args, STARTUP, PIN), BRANCH)
        for key, value in {
            "GITHUB_REPOSITORY": "fork/aiops", "GITHUB_REF_NAME": STARTUP,
            "GITHUB_RUN_ATTEMPT": "2", "GITHUB_ACTIONS": "false", "RUNNER_ENVIRONMENT": "self-hosted",
            "V3_FULL_INSTALLED_N8N_INTAKE": "0", "V3_FULL_RETAINED_DOSSIER": "1",
            "V3_FULL_INSTALLED_GLPI_TICKET": "1",
        }.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                receiver_branch(args, STARTUP, PIN | {key:value})

    def test_native_scope_requires_separate_branch_and_keeps_legacy_switch_off(self):
        args = SimpleNamespace(converged_enterprise=True, converged_intake_only=True, converged_glpi=True)
        env = PIN | {"GITHUB_REF_NAME":GLPI_BRANCH}
        self.assertEqual(receiver_branch(args, STARTUP, env), GLPI_BRANCH)
        for replacement in ({"GITHUB_REF_NAME":BRANCH}, {"V3_FULL_INSTALLED_GLPI_TICKET":"1"},
                            {"GITHUB_RUN_ATTEMPT":"2"}):
            with self.subTest(replacement=replacement),self.assertRaises(ValueError):
                receiver_branch(args,STARTUP,env | replacement)

    def test_authenticated_core_readback_is_pinned_and_requires_no_glpi(self):
        args = SimpleNamespace(converged_enterprise=True, converged_intake_only=True)
        env = PIN | {"GITHUB_REF_NAME": READBACK_BRANCH, "V3_FULL_INSTALLED_CORE_READBACK": "1"}
        self.assertEqual(receiver_branch(args, STARTUP, env), READBACK_BRANCH)
        for override in ({"GITHUB_REF_NAME": BRANCH}, {"GITHUB_RUN_ATTEMPT": "2"},
                         {"V3_FULL_INSTALLED_GLPI_TICKET": "1"}, {"V3_FULL_RETAINED_DOSSIER": "1"},
                         {"V3_FULL_INSTALLED_CORE_READBACK": "0"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                receiver_branch(args, STARTUP, env | override)
        with self.assertRaises(ValueError):
            receiver_branch(SimpleNamespace(converged_enterprise=True, converged_intake_only=True,
                                            converged_glpi=True), STARTUP, env)
        with self.assertRaises(ValueError):
            receiver_branch(SimpleNamespace(converged_enterprise=True), STARTUP, env)

    def test_explicit_intake_needs_converged_candidate(self):
        with self.assertRaises(ValueError):
            receiver_branch(SimpleNamespace(converged_intake_only=True), STARTUP, PIN)

if __name__ == "__main__":
    unittest.main()
