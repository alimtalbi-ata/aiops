"""Unit tests for isolation, credential provisioning and cleanup; no Docker."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import e36_isolated_trial as m


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.trial = m.Trial()
        self.calls = []
        self.network = "a" * 64
        self.llm = "b" * 64
        self.ids = iter(c * 64 for c in "cde")
        self.created = []
        self.active = []
        self.net_present = False
        self.identity = "PASS"
        self.residual = False
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        (root / "db/migrations").mkdir(parents=True)
        for name in ("001_schema.sql", "004_operational_model.sql", "008_event_idempotency.sql"):
            (root / "db/migrations" / name).write_text("SELECT 1;")
        self.addCleanup(patch.stopall)
        patch.object(m, "ROOT", root).start()
        patch.object(m, "docker", side_effect=self.docker).start()
        patch.object(m, "image", side_effect=["sha256:467ab2a2c1c6" + "0"*52,
                     "sha256:" + "1"*64, "sha256:" + "2"*64]).start()
        self.probe = patch.object(m, "probe", side_effect=self.probe_result).start()

    def docker(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if args[0] == "info":
            return json.dumps(["name=rootless"])
        if args[0] == "inspect":
            return json.dumps({m.LLM_NET: {"NetworkID": self.llm},
                               "v3-lab-enterprise_edge": {}})
        if args[:2] == ("network", "create"):
            self.net_present = True
            return self.network
        if args[:2] == ("network", "ls"):
            return self.network if self.net_present else ""
        if args[:2] == ("network", "rm"):
            self.net_present = False
        if args[0] == "create":
            cid = next(self.ids)
            self.created.append(cid)
            self.active.append(cid)
            return cid
        if args[0] == "ps":
            return "\n".join(self.active)
        if args[:2] == ("rm", "-f"):
            if not self.residual:
                self.active.remove(args[-1])
        if args[0] == "exec" and kwargs.get("source", "").startswith("def catalogue_identity"):
            return self.identity
        if args[0] == "exec" and "pg_isready" in args:
            return "accepting connections"
        if args[0] == "exec" and args[-1].find("/health") >= 0:
            return "200"
        if args[0] == "exec" and "getresponse" in args[-1]:
            return "401"
        return ""

    def probe_result(self, cid, extra=False):
        return dict(dns="OK", tcp="OK", relay=200, gamma=200,
                    items=1, relay_items=1, dgx=True, qwen=True, runtime=True)

    def test_models_in_candidate_only(self):
        def simulate(*args, **kwargs):
            if args[-1] in ("--infer", "--route-qwen35", "--simulate-dgx-timeout"):
                self.assertEqual(args[3], self.created[-1])
                self.assertEqual(args[1:3], ("-e", "AIOPS_INTERNAL_TOKEN="))
                self.assertEqual(kwargs["timeout"], 480)
                modes.append(args[-1])
                if args[-1] == "--simulate-dgx-timeout":
                    return "E36_SYNTHETIC_DGX_TIMEOUT_QWEN_PAIR_OK"
                return "E36_DIRECT_MODELS_OK" if args[-1] == "--infer" else "E36_ROUTED_MODELS_OK"
            return self.docker(*args, **kwargs)
        modes = []
        m.docker.side_effect = simulate
        self.assertEqual(m.main(["--models"]), 0)
        self.assertEqual(modes, ["--infer", "--route-qwen35", "--simulate-dgx-timeout"])
        self.assertEqual(sum(k.get("source","").startswith("def catalogue_identity")
                             for _, k in self.calls), 2)
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_failed_route_rolls_back_install(self):
        def simulate(*args, **kwargs):
            if args[-1] == "--infer":
                return "E36_DIRECT_MODELS_OK"
            if args[-1] == "--route-qwen35":
                raise m.TrialError("transport")
            return self.docker(*args, **kwargs)
        m.docker.side_effect = simulate
        with self.assertRaisesRegex(m.TrialError, "E36_MODEL_PROBE_FAILED"):
            self.trial.run(install=True, models=True)
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_missing_model_marker_aborts_before_routing(self):
        with self.assertRaisesRegex(m.TrialError, "E36_MODEL_RESULT_MISSING"):
            self.trial.run(install=True, models=True)
        self.assertFalse(any("--route-qwen35" in a for a, _ in self.calls))
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_install_then_remove(self):
        with patch.object(m, "Trial", return_value=self.trial), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.main(["--install"]), 0)
        self.assertFalse(any("--infer" in a or "--route-qwen35" in a for a, _ in self.calls))
        self.assertIn(self.trial.label, out.getvalue())
        self.assertNotIn(self.trial.token, out.getvalue())
        self.assertNotIn(self.trial.password, out.getvalue())
        self.assertEqual(len(self.active), 3)
        self.assertTrue(self.net_present)
        self.assertEqual(m.main(["--remove", self.trial.label]), 0)
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)
        for args, _ in self.calls:
            if "--filter" in args:
                self.assertEqual(args[-1], "label=aiops.e36.trial=" + self.trial.label)

    def test_remove_rejects_unscoped_label(self):
        with self.assertRaisesRegex(m.TrialError, "INVALID_LABEL"):
            m.remove(m.REFERENCE)
        self.assertFalse(self.calls)

    def test_install_rolls_back_reference_failure(self):
        self.probe.side_effect = [self.probe_result(None), self.probe_result(None), {}]
        with self.assertRaisesRegex(m.TrialError, "UNHEALTHY_AFTER"):
            self.trial.run(install=True)
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_install_gamma_denial_is_terminal(self):
        self.probe.side_effect = [self.probe_result(None), {"gamma": 403}]
        with self.assertRaisesRegex(m.TrialError, "AUTH_DENIED"):
            self.trial.run(install=True)
        self.assertEqual(self.probe.call_count, 2)
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_isolated_success(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.trial.run()
        self.assertIn("E36_ISOLATED_CATALOG_TRIAL_PASS", out.getvalue())
        self.assertIn("enterprise_catalog_integration_qualified=false", out.getvalue())
        creates = [(a, kw) for a, kw in self.calls if a[0] == "create"]
        self.assertEqual(len(creates), 3)
        self.assertEqual(creates[1][1]["env"]["AIOPS_INTERNAL_TOKEN"], self.trial.token)
        self.assertEqual(creates[2][1]["env"]["AIOPS_INTERNAL_TOKEN"], self.trial.token)
        for args, kw in creates:
            self.assertNotIn(self.trial.token, " ".join(args))
            self.assertNotIn(self.trial.password, " ".join(args))
            self.assertNotIn("--publish", args)
            self.assertNotIn("v3-lab-enterprise_edge", args)
            self.assertNotIn("v3-lab-enterprise_backend", args)
            self.assertNotIn("AIOPS_ADMIN_TOKEN", args)
        self.assertEqual([a for a, _ in self.calls if a[:2] == ("network", "connect")],
                         [("network", "connect", self.llm, self.created[-1])])
        self.assertEqual([a[-1] for a, _ in self.calls if a[:2] == ("rm", "-f")],
                         list(reversed(self.created)))
        self.assertNotIn(self.trial.token, out.getvalue())
        commands = [a for a, _ in self.calls]
        self.assertLess(commands.index(("network", "connect", self.llm, self.created[-1])),
                        commands.index(("start", self.created[-1])))
        self.assertFalse(self.active)
        self.assertFalse(self.net_present)

    def test_auth_denial_cleanup(self):
        self.probe.side_effect = lambda cid, extra=False: (
            dict(relay=401) if extra else self.probe_result(cid))
        with self.assertRaisesRegex(m.TrialError, "E36_AUTH_DENIED"):
            self.trial.run()
        self.assertEqual(len([a for a, _ in self.calls if a[:2] == ("rm", "-f")]), 3)
        self.assertEqual(sum(call.args[1:] == (True,) for call in self.probe.call_args_list), 1)

    def test_bad_topology_no_mutation(self):
        m.docker.side_effect = lambda *a, **kw: json.dumps(["name=rootless"] if a[0] == "info" else {})
        with self.assertRaisesRegex(m.TrialError, "E36_LLM_NETWORK_MISSING"):
            self.trial.run()
        self.assertEqual(m.docker.call_count, 2)

    def test_rootful_daemon_no_mutation(self):
        m.docker.side_effect = lambda *a, **kw: json.dumps(["name=seccomp"])
        with self.assertRaisesRegex(m.TrialError, "E36_ROOTLESS_REQUIRED"):
            self.trial.run()
        self.assertEqual(m.docker.call_count, 1)
        self.probe.assert_not_called()

    def test_wrong_catalogue_identity_no_pass(self):
        self.identity = "DENY"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaisesRegex(m.TrialError, "E36_CATALOG_IDENTITY_MISMATCH"):
                self.trial.run()
        self.assertNotIn("E36_ISOLATED_CATALOG_TRIAL_PASS", out.getvalue())
        self.assertFalse(self.active)

    def test_residual_container_no_pass(self):
        self.residual = True
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaisesRegex(m.TrialError, "E36_CLEANUP_FAILED"):
                self.trial.run()
        self.assertNotIn("E36_ISOLATED_CATALOG_TRIAL_PASS", out.getvalue())
        self.assertNotIn("E36_ISOLATED_TRIAL_REMOVED", out.getvalue())


class CatalogueIdentityTests(unittest.TestCase):
    def check(self, gamma=None, relay=None):
        expected = {"items": [{"run_id": "RUN-EEEEEEEEEEEEEEEE",
                               "incident_id": "INC-CI-INGEST-" + "e"*32}],
                    "production_authorized": False, "operational_decision": "DENY"}
        responses = []
        for value in (expected if relay is None else relay, expected if gamma is None else gamma):
            conn = Mock()
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = json.dumps(value).encode()
            responses.append(conn)
        with patch("http.client.HTTPConnection", side_effect=responses), \
                patch.dict("os.environ", {"AIOPS_INTERNAL_TOKEN": "c"*64}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            m.catalogue_identity()
        return out.getvalue().strip()

    def test_exact_identity(self):
        self.assertEqual(self.check(), "PASS")

    def test_same_count_wrong_identity(self):
        self.assertEqual(self.check(gamma={"items": [{"run_id": "RUN-FFFFFFFFFFFFFFFF",
                                                      "incident_id": "INC-CI-INGEST-" + "e"*32}],
                                          "production_authorized": False,
                                          "operational_decision": "DENY"}), "DENY")

    def test_policy_not_denied(self):
        self.assertEqual(self.check(relay={"items": [{"run_id": "RUN-EEEEEEEEEEEEEEEE",
                                                      "incident_id": "INC-CI-INGEST-" + "e"*32}],
                                          "production_authorized": True,
                                          "operational_decision": "ALLOW"}), "DENY")


if __name__ == "__main__":
    unittest.main()
