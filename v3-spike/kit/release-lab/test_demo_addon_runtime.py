import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import demo_addon as a
import demo_addon_install as i
import demo_addon_runtime as r

D = "sha256:" + "a"*64
E = "sha256:" + "b"*64


class RuntimeTest(unittest.TestCase):
    def test_upstream_digest_alias_and_reject_substitute(self):
        self.assertEqual(r.select_ref("nginx", ["docker.io/library/nginx@" + D]), "nginx@" + D)
        self.assertEqual(r.select_ref("prom/prometheus", ["prom/prometheus@" + E]), "prom/prometheus@" + E)
        for refs in (["evil/nginx@" + D], ["nginx:latest"], ["nginx@" + D, "nginx@" + E]):
            with self.assertRaises(ValueError):
                r.select_ref("nginx", refs)

    def test_pull_exact_digest_and_check_engine_identity(self):
        original = {"Id": D, "RepoDigests": ["nginx@" + E]}
        with patch.object(r, "docker") as cmd, patch.object(r, "inspect", side_effect=[original, {"Id": D}]):
            self.assertEqual(r.resolve("nginx:1.28-alpine")["reference"], "nginx@" + E)
            self.assertEqual(cmd.call_args_list[1].args[-1], "nginx@" + E)
        with patch.object(r, "docker"), patch.object(r, "inspect", side_effect=[original, {"Id": E}]):
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                r.resolve("nginx:1.28-alpine")

    def test_refuse_non_hosted_or_remote_docker_before_calls(self):
        for env in ({}, {"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"self-hosted"},
                    {"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","DOCKER_HOST":"tcp://remote:2375"}):
            with patch.dict(os.environ, env, clear=True), patch.object(r, "docker") as cmd:
                with self.assertRaisesRegex(ValueError, "hosted"):
                    r.guard("a"*40, fresh=True)
                cmd.assert_not_called()

    def test_render_active_using_only_declared_upstream_and_owned_local_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            a.build(out / "layout")
            active = i.install(out / "layout", out / "store", i.NONE, "LAB")["active"]
            refs = {name: tag.rsplit(":",1)[0] + "@" + D for name,tag in a.NOVA_IMAGES.items()}
            refs["api"] = a.NOVA_LAB_API_REPOSITORY + "@" + E
            report = i.render_active(out / "store", refs, out / "config", active)
            receipt = {"source_sha":"a"*40,"active":active,"configuration":report["files"],
                       "images":{name:{"reference":ref,"engine_image_id":D} for name,ref in refs.items()},
                       "production_authorized":False}
            r.check_render(out,"a"*40,receipt)
            self.assertEqual((out / "config/stack.yml").read_text().count(refs["api"]),2)
            bad = dict(refs, nginx="unapproved/nginx@" + D)
            with self.assertRaisesRegex(ValueError,"repository mismatch"):
                i.render_active(out / "store",bad,out / "bad",active)
            (out / "config/nginx/default.conf").write_text("changed")
            with self.assertRaisesRegex(ValueError,"changed"):
                r.check_render(out,"a"*40,receipt)


if __name__ == "__main__":
    unittest.main()
