"""Offline HTTP selection and report binding without any model or OCI subprocess."""
from email.message import Message
import json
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
                host="127.0.0.1:7777", lab="offline", length="0", address="127.0.0.1"):
        headers = Message()
        for key, value in (("Host", host), ("Origin", origin), ("X-Gamma-Lab", lab),
                           ("Content-Length", length)):
            if value is not None:
                headers[key] = value
        for selection in selections:
            headers["X-Gamma-Campaign"] = selection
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


if __name__ == "__main__":
    unittest.main()
