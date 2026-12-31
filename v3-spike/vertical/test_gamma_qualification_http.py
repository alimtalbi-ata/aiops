"""Offline HTTP selection and report binding without any model or OCI subprocess."""
from email.message import Message
import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gamma_qualification_http as api


SHA = "a" * 40
ACTIVE = "sha256:" + "b" * 64
ENV = {"GAMMA_OCI_STORE": "/lab/store", "GAMMA_OCI_CANDIDATE": "/lab/candidate",
       "GAMMA_OCI_ACTIVE": ACTIVE, "GITHUB_SHA": SHA}


def report_for(names):
    return dict(sha=SHA, addon=dict(active=ACTIVE, revision=SHA, campaigns=list(names),
                                    live_requested=False, incomplete=[]),
                campaigns={group: dict(total=size, idle=size, assessed=0, correct=0,
                                       chronology=0, abstained=0, incomplete=0)
                           for name in names for group, size in api.GROUPS[name].items()})


class QualificationHTTP(unittest.TestCase):
    def setUp(self):
        self.jobs = api.Jobs()
        self.thread = patch.object(api.threading, "Thread").start()
        self.addCleanup(patch.stopall)

    def request(self, method="POST", selections=(), origin="http://127.0.0.1:7777",
                host="127.0.0.1:7777", lab="offline", length="0", address="127.0.0.1", history=()):
        headers = Message()
        for key, value in (("Host", host), ("Origin", origin), ("X-Gamma-Lab", lab),
                           ("Content-Length", length)):
            if value is not None:
                headers[key] = value
        for selection in selections:
            headers["X-Gamma-Campaign"] = selection
        for value in history:
            headers["X-Gamma-History"] = value
        result = []
        handler = SimpleNamespace(command=method, headers=headers,
                                  server=SimpleNamespace(server_port=7777, server_address=(address, 7777),
                                                         qualification_jobs=self.jobs),
                                  reply=lambda code, body: result.append((code, json.loads(body))))
        api.dispatch(handler)
        return result[0]

    def test_default_and_conflict(self):
        code, state = self.request()
        self.assertEqual(code, 202)
        self.assertEqual(state["campaigns"], list(api.NAMES))
        self.assertEqual(state["total"], 3)
        self.assertEqual(self.request(selections=["extended"]), (409, state))
        self.assertEqual(self.request(method="GET"), (200, state))
        self.thread.assert_called_once_with(target=self.jobs.run, args=(api.NAMES,), daemon=True)

    def test_invalid_selection_and_boundary(self):
        for choices in ([""], ["live"], ["extended,differential"], ["--live-lab"],
                        ["extended", "extended"]):
            self.assertEqual(self.request(selections=choices)[0], 400)
        for kwargs in ({"origin": None}, {"origin": "http://other"},
                       {"host": "other"}, {"lab": "live"}, {"length": "1"},
                       {"address": "0.0.0.0"}, {"method": "PUT"}):
            self.assertEqual(self.request(selections=["extended"], **kwargs)[0], 403)
        self.assertEqual(self.jobs.state, {"status": "idle"})
        self.thread.assert_not_called()

    def run_selection(self, names, report, returncode=0):
        with patch.dict(api.os.environ, ENV), patch.object(api.subprocess, "Popen") as popen:
            def runner(args, **kwargs):
                path = Path(args[6])
                path.mkdir()
                (path / "dashboard.json").write_text(json.dumps(report))
                proc = popen.return_value.__enter__.return_value
                proc.poll.return_value = returncode
                proc.returncode = returncode
                return popen.return_value
            popen.side_effect = runner
            self.jobs.run(names)
            popen.assert_called_once()
            args = popen.call_args.args[0]
            self.assertEqual(args[7:9], ["--expected", ACTIVE])
            self.assertEqual(args[9:], ["--only", names[0]] if len(names) == 1 else [])
        return self.jobs.state

    def test_all_selections(self):
        for name in ("all", *api.NAMES):
            with self.subTest(name=name):
                names = api.NAMES if name == "all" else (name,)
                code, state = self.request(selections=[name])
                self.assertEqual(code, 202)
                self.assertEqual(state["campaigns"], list(names))
                state = self.run_selection(names, report_for(names))
                self.assertEqual((state["status"], state["done"]), ("complete", len(names)))
                self.assertEqual(state["report"], report_for(names))

    def test_failed_or_wrong_report_never_published(self):
        for variant in ("scope", "active", "revision", "live", "counts", "exit"):
            with self.subTest(variant=variant):
                names = ("extended",)
                self.assertEqual(self.request(selections=["extended"])[0], 202)
                report = report_for(names)
                if variant == "scope":
                    report = report_for(("differential",))
                elif variant == "active":
                    report["addon"]["active"] = "stale"
                elif variant == "revision":
                    report["addon"]["revision"] = "stale"
                elif variant == "live":
                    report["addon"]["live_requested"] = True
                elif variant == "counts":
                    report["campaigns"]["extended"]["correct"] = 1
                state = self.run_selection(names, report, returncode=int(variant == "exit"))
                self.assertEqual(state["status"], "failed")
                self.assertNotIn("report", state)

    def enable_history(self, temp):
        root = Path(temp) / "history"
        root.mkdir(mode=0o700)
        env = dict(ENV, GAMMA_OCI_HISTORY=str(root))
        with patch.dict(api.os.environ, env):
            self.jobs = api.Jobs()
        return root, env

    def test_diagnostic_series(self):
        def launch(name, rows):
            self.assertEqual(self.request(selections=[name])[0], 202)
            report = dict(report_for((name,)), format="GAMMA-LAB-1", rows=rows)
            return self.run_selection((name,), report)

        row = dict(scenario="S", variant="fault", root_cause="UNKNOWN", input_sha256="1"*64,
                   topology_sha256="2"*64, projection_sha256="3"*64, alerts=[], legacy_alerts=[["a","b"]],
                   expected_alerts=[["a","b"]], expected_checks=None, checks=[], citations=[],
                   detection_match=True, check_match=None, guidance_match=None)
        miss = dict(row, legacy_alerts=[], detection_match=False)
        with tempfile.TemporaryDirectory() as temp:
            self.enable_history(temp)
            first = launch("extended", [row, dict(miss, scenario="B")])
            launch("uncertainty", [miss])
            current = launch("extended", [dict(row, scenario="B"), miss])
            diff = current["comparison"]
            self.assertEqual([r["job"] for r in diff["runs"]], [current["job"], first["job"]])
            fixed, broken = diff["cases"]
            self.assertEqual(fixed["fixes"], ["detection"])
            self.assertEqual(broken["regressions"], ["detection"])
            self.assertIsNone(broken["history"][0]["guidance"])
            self.assertEqual(self.jobs.history_get(first["job"])[1]["comparison"], first["comparison"])
            self.assertEqual(self.jobs.history_get(current["job"])[1]["comparison"], diff)
            self.assertNotIn("comparison", current["report"])
            for edit in (dict(input_sha256="a"*64), dict(topology_sha256="f"*64),
                         dict(expected_checks=[], check_match=True)):
                changed = launch("extended", [dict(row, **edit), dict(row, scenario="C")])
                self.assertEqual([c["status"] for c in changed["comparison"]["cases"]],
                                 ["removed" if "input_sha256" in edit else "historical",
                                  "added" if "input_sha256" in edit else "stable", "incomparable"])
            for rows in ([row, row], [dict(row, detection_match=False)], [dict(row, input_sha256="x")]):
                self.assertEqual(launch("extended", rows)["status"], "failed")
            self.assertEqual(len(self.jobs.history.list()), 6)

    def test_family_history_uses_adjacent_matched_variants(self):
        def row(name, passed=True, **changes):
            item = dict(scenario=name, variant="fault", root_cause="UNKNOWN", input_sha256="1"*64,
                        topology_sha256="2"*64, projection_sha256="3"*64,
                        alerts=[["a","b"]] if passed else [], legacy_alerts=[], expected_alerts=[["a","b"]],
                        expected_checks=[], checks=[], citations=[], detection_match=passed,
                        check_match=True, guidance_match=None)
            return dict(item, **changes)

        def index(rows, **extra):
            mapping = {r["scenario"]: "storage" for r in rows}
            return api.diagnostics(dict(format="GAMMA-LAB-1", rows=rows, scenario_domains=mapping, **extra))

        old = index([row("A"), row("B", False), row("C", False), row("D"), row("G")])
        new = index([row("F", expected_checks=None, check_match=None), row("E", False),
                     row("D", False, topology_sha256="5"*64), row("C"), row("B", False), row("A", False)])
        initial = index([row("E")])
        result = api.compare_series([({}, new), ({}, old), ({}, initial)])["family_history"]
        latest, previous, first = result["families"]["storage"]
        self.assertEqual((latest["total"], latest["evaluated"], latest["correct"]), (6, 5, 1))
        self.assertEqual(latest["coverage"], 5/6)
        self.assertEqual(latest["correctness"], 1/5)
        self.assertEqual((latest["comparable"], latest["regressions"], latest["fixes"]), (3, 1, 1))
        self.assertEqual(latest["delta_pp"], 0)
        self.assertIsNone(previous["delta_pp"])
        self.assertIsNone(first["delta_pp"])
        priorities = result["priorities"]
        self.assertEqual([p["scenario"] for p in priorities], ["A","B","D","E"])
        for p, reason in zip(priorities, ("regressions","persistent","unpaired","unpaired")):
            self.assertEqual(p[reason], ["fault"])
        failed = index([row("A")], sre_evidence={"failed_inputs":["1"*64]})
        clean = index([row("A")], sre_evidence={"failed_inputs":[]})
        diff = api.compare_series([({}, failed), ({}, clean), ({}, old)])
        self.assertEqual(diff["cases"][0]["regressions"], ["sre"])
        points = diff["family_history"]["families"]["storage"]
        self.assertEqual(points[0]["delta_pp"], -100)
        self.assertIsNone(points[1]["delta_pp"])
        moved = index([row("A", False)])
        moved[("A","fault")]["domain"] = "network"
        change = api.compare_series([({}, moved), ({}, old)])["family_history"]
        self.assertIsNone(change["families"]["storage"][0]["coverage"])
        self.assertIsNone(change["families"]["network"][0]["delta_pp"])
        with self.assertRaises(ValueError):
            index([row("A")], sre_evidence={"failed_inputs":["f"*64]})
        with self.assertRaises(ValueError):
            api.diagnostics(dict(format="GAMMA-LAB-1", rows=[row("A")], scenario_domains={}))

    def test_guidance_and_drift(self):
        check = dict(resource="a", metric="b", family="c", next_check="one")
        row = dict(scenario="S", variant="fault", root_cause="UNKNOWN", input_sha256="1"*64,
                   topology_sha256="2"*64, projection_sha256="3"*64, alerts=[], legacy_alerts=[],
                   expected_alerts=[], expected_checks=[["a","b","c"]], checks=[check], citations=[],
                   detection_match=True, check_match=True, guidance_match=True)
        def index(**edits):
            return api.diagnostics(dict(format="GAMMA-LAB-1", rows=[dict(row, **edits)]))
        for match in (True, False):
            new = index(checks=[dict(check, next_check="two")], guidance_match=match)
            case = api.compare_series([({}, new), ({}, index())])["cases"][0]
            self.assertEqual(case["status"], "changed")
            self.assertEqual(case["regressions"], [] if match else ["guidance"])

    def test_history_reopen_after_restart_and_revision_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root, env = self.enable_history(temp)
            self.assertEqual(self.request(method="GET", history=["list"]), (200, {"history": []}))
            for name in ("extended", "uncertainty"):
                self.assertEqual(self.request(selections=[name])[0], 202)
                self.assertEqual(self.run_selection((name,), report_for((name,)))["status"], "complete")
            self.assertEqual(self.request(selections=["differential"])[0], 202)
            self.assertEqual(self.run_selection(("differential",), report_for(("differential",)), 1)["status"], "failed")
            with patch.dict(api.os.environ, dict(env, GITHUB_SHA="c"*40,
                                                GAMMA_OCI_ACTIVE="sha256:"+"d"*64)):
                self.jobs = api.Jobs()
                code, payload = self.request(method="GET", history=["list"])
                self.assertEqual(code, 200)
                rows = payload["history"]
                self.assertEqual([r["campaigns"] for r in rows], [["uncertainty"], ["extended"]])
                for row in rows:
                    self.assertEqual(row["revision"], SHA)
                    self.assertEqual(row["active"], ACTIVE)
                    self.assertEqual(self.request(method="GET", history=[row["job"]]),
                                     (200, {"metadata": row, "report": report_for(row["campaigns"])}))
                self.assertEqual(self.request(method="GET"), (200, {"status": "idle"}))
                self.assertEqual(self.request(method="GET", history=["0"*24])[0], 404)
                self.assertEqual(self.request(method="GET", history=["../history"])[0], 400)
                self.assertEqual(self.request(method="GET", history=["list", "list"])[0], 400)
                self.assertEqual(self.request(method="GET", history=["list"], origin="http://foreign")[0], 403)
                self.assertEqual(self.request(method="GET", history=["list"], address="0.0.0.0")[0], 403)
                self.assertEqual(self.request(history=["list"])[0], 403)
            self.assertEqual((root / "qualification.sqlite3").stat().st_mode & 0o777, 0o600)

    def test_history_retention_and_integrity(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _ = self.enable_history(temp)
            for i in range(22):
                meta = dict(job=f"{i:024x}", campaigns=["extended"], revision=SHA, active=ACTIVE,
                            completed_at="2026-01-01T00:00:00Z")
                self.jobs.history.save(meta, report_for(["extended"]))
            code, payload = self.request(method="GET", history=["list"])
            self.assertEqual(code, 200)
            rows = payload["history"]
            self.assertEqual(len(rows), 20)
            self.assertEqual(rows[0]["job"], f"{21:024x}")
            self.assertEqual(self.request(method="GET", history=[f"{0:024x}"])[0], 404)
            job = rows[0]["job"]
            forged = report_for(["extended"])
            forged["addon"]["live_requested"] = True
            with sqlite3.connect(root / "qualification.sqlite3") as db:
                db.execute("UPDATE qualification SET report=? WHERE job=?", (json.dumps(forged), job))
            self.assertEqual(self.request(method="GET", history=[job])[0], 503)
            self.assertEqual(self.request(method="GET", history=["list"])[0], 503)

    def test_history_metadata_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _ = self.enable_history(temp)
            job = "e"*24
            meta = dict(job=job, campaigns=["extended"], revision=SHA, active=ACTIVE,
                        completed_at="2026-01-01T00:00:00Z")
            self.jobs.history.save(meta, report_for(["extended"]))
            meta["revision"] = "f"*40
            with sqlite3.connect(root / "qualification.sqlite3") as db:
                db.execute("UPDATE qualification SET metadata=? WHERE job=?", (json.dumps(meta), job))
            self.assertEqual(self.request(method="GET", history=["list"])[0], 503)
            self.assertEqual(self.request(method="GET", history=[job])[0], 503)

    def test_private_history_and_failed_write(self):
        self.assertEqual(self.request(method="GET", history=["list"])[0], 403)
        with tempfile.TemporaryDirectory() as temp:
            root, env = self.enable_history(temp)
            root.chmod(0o755)
            with patch.dict(api.os.environ, env), self.assertRaises(ValueError):
                api.Jobs()
            root.chmod(0o700)
            with patch.dict(api.os.environ, dict(env, GAMMA_OCI_STORE=str(root))), self.assertRaises(ValueError):
                api.Jobs()
            link = Path(temp) / "link"
            link.symlink_to(root, target_is_directory=True)
            with patch.dict(api.os.environ, dict(env, GAMMA_OCI_HISTORY=str(link))), self.assertRaises(ValueError):
                api.Jobs()
            self.assertEqual(self.request(selections=["extended"])[0], 202)
            with patch.object(self.jobs.history, "save", side_effect=OSError("test failure")):
                state = self.run_selection(("extended",), report_for(("extended",)))
            self.assertEqual(state["status"], "failed")
            self.assertNotIn("report", state)
            self.assertEqual(self.request(method="GET", history=["list"]), (200, {"history": []}))


if __name__ == "__main__":
    unittest.main()
