"""Offline regression for #845. Actual dashboards, simulated range responses."""
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

KIT = Path(__file__).resolve().parents[1] / "kit"
sys.path.insert(0, str(KIT / "release-lab"))
probe = import_module("full-enterprise-retained-observability")


class History(unittest.TestCase):
    def setUp(self):
        self.live = deepcopy(CANDIDATE)
        self.plan = probe.history_plan(CANDIDATE)
        self.req = Mock()
        self.req.get.return_value.ok = True
        self.rows = [{"values": [[10, "1"], [20, "0"]]}]
        self.req.get.return_value.json.return_value = {
            "status": "success", "data": {"resultType": "matrix", "result": self.rows}}
        self.phases = []

    def read(self):
        return probe.read_history({"dashboard": self.live}, self.plan, self.req,
                                  "http://grafana", 10, 20, self.phases.append)

    def test_signed_dashboard(self):
        self.assertEqual(set(self.read()), set("7 8 9 10 13 14 15 16".split()))
        self.assertEqual(self.req.get.call_count, 14)

    def test_original_dashboard(self):
        self.live = json.loads((KIT / "observability/grafana-dashboard.json").read_bytes())
        self.plan = probe.history_plan(self.live)
        self.assertEqual(set(self.read()), set("7 8 9 10".split()))
        self.assertEqual(set(self.plan), set(probe.history_plan(None)))
        self.assertEqual(self.req.get.call_count, 10)

    def test_missing_panel(self):
        self.live["panels"].pop()
        with self.assertRaisesRegex(AssertionError, "panel count"):
            self.read()

    def test_duplicated_panel(self):
        self.live["panels"][-1]["id"] = 7
        with self.assertRaisesRegex(AssertionError, "panel identity"):
            self.read()

    def test_replaced_query(self):
        self.live["panels"][-1]["targets"][0]["expr"] = "vector(0)"
        with self.assertRaisesRegex(AssertionError, "foreign historical targets"):
            self.read()

    def test_duplicate_target(self):
        targets = self.live["panels"][-1]["targets"]
        targets.append(targets[0])
        with self.assertRaisesRegex(AssertionError, "duplicate"):
            self.read()

    def test_bad_sealed_inventory(self):
        self.live["panels"][-1]["type"] = "stat"
        with self.assertRaisesRegex(ValueError, "sealed panel inventory"):
            probe.history_plan(self.live)

    def test_no_data(self):
        self.rows.clear()
        with self.assertRaisesRegex(AssertionError, "empty native history"):
            self.read()
        self.assertEqual(self.phases[-1], "HISTORY_POINTS")

    def test_partial_series(self):
        self.rows.append({"values": [[10, "1"]]})
        with self.assertRaisesRegex(AssertionError, "empty native history"):
            self.read()

    def test_proxy_failure(self):
        self.req.get.return_value.ok = False
        with self.assertRaisesRegex(AssertionError, "native range query"):
            self.read()
        self.assertEqual(self.phases[-1], "HISTORY_QUERY")

    def test_browser_payload(self):
        # Exercise the actual Docker argument builder without a Docker daemon.
        image = "sha256:" + "a" * 64
        images = {"enterprise-browser": {"reference": image, "engine_image_id": image},
                  "grafana": {"engine_image_id": image}}
        counts = dict(aiops_runs_total=2, aiops_twin_nodes=2, aiops_evidence_total=4)
        container = {"State": {"Running": True}, "Image": image}
        with patch.object(probe.retained, "inspect", return_value=container), \
             patch.object(probe.retained, "cmd", side_effect=RuntimeError("captured")) as cmd:
            with self.assertRaisesRegex(RuntimeError, "captured"):
                probe.capture("a"*12, images, {}, None, "RUN-"+"A"*16, counts,
                              history_start=10, dashboard=CANDIDATE)
        args = cmd.call_args.args
        payload = args[args.index("-c") + 1]
        compile(payload, "browser", "exec")
        self.assertIn("def read_history(", payload)
        self.assertEqual(json.loads(args[-1]), self.plan)


if __name__ == "__main__":
    raw = Path(sys.argv.pop(1)).read_bytes()
    if sha256(raw).hexdigest() != "2f2ce9c0846e9869b7382342b94468504e735a1390293a06fab0b8f758312c84":
        raise SystemExit("Unexpected #1140 dashboard")
    CANDIDATE = json.loads(raw)
    unittest.main(verbosity=2)
