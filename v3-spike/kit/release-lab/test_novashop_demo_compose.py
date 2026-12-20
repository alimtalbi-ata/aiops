import json
from pathlib import Path
import tempfile
import unittest

from novashop_demo_compose import PROJECT, render
from test_novashop_demo_layout import fixture, SOURCE, PRODUCER


class ComposeTest(unittest.TestCase):
    def test_isolated_model_and_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle, key, images = fixture(root)
            a, b = root / "a", root / "b"
            receipt = render(bundle, a, SOURCE, PRODUCER, key)
            render(bundle, b, SOURCE, PRODUCER, key, loopback=True)
            self.assertFalse(receipt["runtime_qualified"])
            m = json.loads((a / "compose.json").read_bytes())
            self.assertEqual(m["name"], PROJECT)
            self.assertEqual(len(m["services"]), 9)
            services = m["services"]
            self.assertEqual(services["nginx"]["depends_on"],
                             {"api": {"condition": "service_healthy"}})
            self.assertEqual(services["api"]["deploy"]["replicas"], 2)
            proxy = services["s3-latency"]["healthcheck"]
            self.assertFalse(proxy.get("disable", False))
            self.assertEqual(proxy["test"][:3], ["CMD", "python", "-c"])
            self.assertIn("127.0.0.1", proxy["test"][3])
            self.assertIn("8333", proxy["test"][3])
            self.assertIn("getresponse()", proxy["test"][3])
            self.assertEqual(len({s["image"] for s in m["services"].values()}), 8)
            self.assertTrue(m["networks"]["shop"]["internal"])
            self.assertEqual(set(m["volumes"]), {"pgdata", "s3data"})
            for s in m["services"].values():
                self.assertEqual(s["networks"], ["shop"])
                self.assertEqual(s["pull_policy"], "never")
                self.assertTrue(s["image"].startswith("aiops-demo-lab/nova-"))
                for prohibited in ("ports", "privileged", "container_name", "network_mode", "build"):
                    self.assertNotIn(prohibited, s)
            m2 = json.loads((b / "compose.json").read_bytes())
            self.assertEqual(m2["services"]["nginx"]["ports"], ["127.0.0.1:18082:8080"])
            self.assertEqual((a / ".env").stat().st_mode & 0o777, 0o600)
            self.assertNotEqual((a / ".env").read_bytes(), (b / ".env").read_bytes())
            self.assertEqual((a / "config/prometheus.yml").read_bytes(), b"api api\n")
            with self.assertRaises(FileExistsError):
                render(bundle, a, SOURCE, PRODUCER, key)


if __name__ == "__main__":
    unittest.main()
