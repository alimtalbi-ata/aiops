"""Read-only pinned registry preflight; no Docker, image pull, or OCI staging."""
import importlib
import json
from unittest import TestCase
from unittest.mock import patch

m = importlib.import_module("import_prepared_e17")
REF = "docker.io/library/registry@sha256:" + "a" * 64
IMG = "sha256:" + "b" * 64


class RegistryPreflight(TestCase):
    def cases(self, *, reference=None, os="linux", arch="amd64", inventory=IMG, busy=""):
        calls = []
        response = {
            ("container", "ls", "-aq"): busy,
            ("volume", "ls", "-q"): "",
            ("image", "inspect", REF): json.dumps([{
                "Id": IMG, "RepoDigests": [reference or REF], "Os": os, "Architecture": arch
            }]),
            ("image", "ls", "-aq", "--no-trunc"): inventory,
        }
        def read(*args):
            calls.append(args)
            return response[args]
        return calls, read

    def test_exact_official_digest_accepts_native_alias(self):
        calls, read = self.cases(reference=REF.removeprefix("docker.io/library/"))
        m.verify_registry(read, REF)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(c[1] in ("ls", "inspect") for c in calls))

    def test_refuses_substitution_and_nonempty_daemon(self):
        for kwargs in ({"reference": REF.replace("a"*64, "c"*64)}, {"reference": "registry:latest"},
                       {"os": "windows"}, {"arch": "arm64"}, {"inventory": IMG + "\nforeign"},
                       {"busy": "foreign"}):
            with self.subTest(kwargs=kwargs):
                _, read = self.cases(**kwargs)
                with self.assertRaises(ValueError):
                    m.verify_registry(read, REF)

    def test_import_never_starts_when_the_support_check_fails(self):
        with patch("pathlib.Path.is_dir", return_value=True), patch.object(m, "local_docker") as local:
            with patch("check_named_e17_signed_support.check", side_effect=ValueError("not signed")):
                with self.assertRaises(ValueError):
                    m.check_registry_before_staging(m.Path.cwd())
            local.assert_not_called()
