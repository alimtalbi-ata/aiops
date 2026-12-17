"""Fault injection of the actual E17 restore orchestration, with no Docker daemon."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "e17_temporal_restore", Path(__file__).parent / "release-lab/e17_temporal_restore.py")
restore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore)

PROJECT = "v3-e17-pinned-runtime-ci"
SOURCE, DB, SERVER, READER, READER2 = ("a"*64, "b"*64, "c"*64, "d"*64, "e"*64)
NET = PROJECT + "-history-net"
SHA = "e"*40
RECEIPT = "f"*64
REPORT = json.dumps({"workflow_id": "RUN-0123456789ABCDEF", "action_receipt_sha256": RECEIPT}).encode()
HISTORY = json.dumps({"workflow_id": "RUN-0123456789ABCDEF", "action_receipt_sha256": RECEIPT,
                      "production_authorized": False, "events": [1], "activity_attempt": 1}).encode()
PROBE = b'async def main():\n    client=await asyncio.wait_for(Client.connect("temporal:7233"),timeout=10)\n'


class FakeLab:
    def __init__(self, timeout=False, cleanup_failure=False, retry_success=False, mismatch=False):
        self.timeout, self.cleanup_failure = timeout, cleanup_failure
        self.retry_success, self.mismatch = retry_success, mismatch
        self.starts=0
        self.reader_creates=0
        self.calls, self.restored = [], set()
        self.images = {s: {"reference": "127.0.0.1:15080/aiops-v3/"+s+"@sha256:"+"1"*64,
                           "engine_image_id": "sha256:"+str(i)*64}
                       for i,s in enumerate(("temporal-postgres","temporal","worker"),2)}
        self.bom = {"source_sha": SHA, "production_authorized": False, "images": self.images}

    def compose(self, *args, **kw):
        if args[:2] == ("ps","-q"):
            return SOURCE.encode()
        if args[0] == "stop":
            return b""
        if "pg_dump" in args:
            return b"synthetic-dump"
        if "psql" in args and "-d" in args and args[args.index("-d")+1] == "postgres":
            return b"postgres\ntemporal\ntemporal_visibility\n"
        raise AssertionError(args)

    def docker(self, *args, **kw):
        self.calls.append(args)
        if args[0] == "inspect":
            cid = args[-1]
            state = {"Running": cid == SERVER, "ExitCode": 0}
            if cid == SOURCE:
                return json.dumps([{"State": state}]).encode()
            service = {DB:"temporal-postgres", SERVER:"temporal", READER:"worker", READER2:"worker"}[cid]
            return json.dumps([{"State":state,"Image":self.images[service]["engine_image_id"],
                                "HostConfig":{"PortBindings":None},
                                "NetworkSettings":{"Networks":{NET:{}}}}]).encode()
        if args[1:2] == ("ls",):
            return b""
        if args[:2] == ("network","inspect"):
            return b'[{"Internal":true}]'
        if args[:2] in (("network","create"),("volume","create")):
            return b"created"
        if args[:2] == ("run","-d"):
            return (DB if args[-1] == self.images["temporal-postgres"]["reference"] else SERVER).encode()
        if args[0] == "create":
            self.reader_creates+=1
            return (READER if self.reader_creates==1 else READER2).encode()
        if args[0] == "start":
            if kw["timeout"] <= restore.HISTORY_READY_SECONDS:
                raise AssertionError("outer timeout must exceed readiness")
            self.starts+=1
            if self.timeout and (not self.retry_success or self.starts==1):
                raise subprocess.TimeoutExpired("synthetic reader",kw["timeout"])
            return b"wrong projection" if self.mismatch else HISTORY
        if args[0] == "exec":
            if "pg_isready" in args or "createdb" in args:
                return b""
            db = args[args.index("-d")+1]
            if "pg_restore" in args:
                self.restored.add(db)
                return b""
            if "psql" in args:
                return b"1" if db in self.restored else b"0"
        if args[:2] == ("rm","-f"):
            if self.cleanup_failure and args[-1] == READER:
                raise ValueError("synthetic cleanup failure")
            return b""
        if args[:2] in (("volume","rm"),("network","rm")):
            return b""
        raise AssertionError(args)


class TemporalReaderTest(unittest.TestCase):
    def exercise(self, lab, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/"e17-application-pg-restore.json").write_text(json.dumps(
                {"result":"PASS","writers_stopped":True,"source_stopped":True,"source_sha":SHA}))
            snapshot = {"tables":{"history":{"rows":1,"sha256":"synthetic"}},
                        "schema_sha256":"synthetic","physical_ordinal_sha256":"synthetic"}
            env = {"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
                   "V3_TEMPORAL_RESTORE_CHECK":"1","V3_PG_RESTORE_CHECK":"1"}
            output = io.StringIO()
            with patch.object(restore,"ROOT",root), patch.object(restore.os,"getuid",return_value=1000), \
                 patch.dict(restore.os.environ,env), patch.object(restore,"snapshot",return_value=snapshot), \
                 contextlib.redirect_stdout(output):
                if error:
                    with self.assertRaises(error):
                        restore.prove(lab.docker,lab.compose,root,lab.bom,PROJECT,REPORT,PROBE,HISTORY)
                    self.assertFalse((root/"e17-temporal-restore.json").exists())
                else:
                    restore.prove(lab.docker,lab.compose,root,lab.bom,PROJECT,REPORT,PROBE,HISTORY)
                    proof = json.loads((root/"e17-temporal-restore.json").read_text())
                    self.assertTrue(proof["history_projection_identical"])
                    self.assertFalse(proof["worker_started"])
                    self.assertEqual(proof["history_reader_attempts"],lab.starts)
                    self.assertEqual(proof["history_reader_read_only_retry"],lab.starts==2)
            self.assertFalse((root/"e17-history-pg.env").exists())
            self.assertFalse((root/"e17-history-server.env").exists())
        removals = [a for a in lab.calls if a[:2] in (("rm","-f"),("volume","rm"),("network","rm"))]
        readers=[("rm","-f",READER)]
        if lab.reader_creates==2:readers.append(("rm","-f",READER2))
        elif lab.timeout and lab.cleanup_failure:readers.append(("rm","-f",READER))
        self.assertEqual(removals,readers+[("rm","-f",SERVER),("rm","-f",DB),
                                   ("volume","rm",PROJECT+"-history-data"),("network","rm",NET)])
        return output.getvalue()

    def test_nominal_reader_tracked_and_removed(self):
        lab = FakeLab()
        self.exercise(lab)
        self.assertLess(next(i for i,a in enumerate(lab.calls) if a[0]=="create"),
                        next(i for i,a in enumerate(lab.calls) if a[0]=="start"))

    def test_timeout_removes_reader_before_network(self):
        log = self.exercise(FakeLab(timeout=True),subprocess.TimeoutExpired)
        self.assertIn("V3_E17_TEMPORAL_HISTORY_READER_FAILURE",log)

    def test_cleanup_error_preserves_primary_timeout(self):
        log = self.exercise(FakeLab(timeout=True,cleanup_failure=True),ValueError)
        self.assertIn("V3_E17_TEMPORAL_CLEANUP_FAILURE",log)

    def test_timeout_retry_only_reads_same_restored_server(self):
        lab=FakeLab(timeout=True,retry_success=True)
        self.exercise(lab)
        self.assertEqual(lab.starts,2)
        self.assertEqual(len([a for a in lab.calls if "pg_restore" in a]),2)
        self.assertEqual(len([a for a in lab.calls if a[:2]==("run","-d")]),2)

    def test_semantic_mismatch_never_retries(self):
        lab=FakeLab(mismatch=True)
        self.exercise(lab,ValueError)
        self.assertEqual(lab.starts,1)

    def test_cleanup_error_fails_otherwise_nominal_run(self):
        log = self.exercise(FakeLab(cleanup_failure=True),ValueError)
        self.assertIn("V3_E17_TEMPORAL_CLEANUP_FAILURE",log)
