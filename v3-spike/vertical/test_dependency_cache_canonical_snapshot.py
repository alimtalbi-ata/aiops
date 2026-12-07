"""Private on-disk context, with the owner startup wired before the socket."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dependency_cache_owner_bootstrap as boot
from dependency_cache_canonical_snapshot import FILENAME, open_for_join, seal
from dependency_component_archive import digest
from policy.test_e32_cache_admission import fixture
import test_dependency_cache_owner_bootstrap as owner_fixture

SHA = "a" * 40


class CanonicalSnapshotTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/FILENAME
        packet,_,_=fixture()
        self.prepared=packet["prepared"]
        self.review=packet["snapshot"]["record"]
        self.joined=dict(source_sha=SHA,plan_sha256=digest(self.prepared),
                         **{k:self.prepared[k] for k in ("run_id","incident_id","review_id","target_id")})

    def test_exact_snapshot_reopened_without_renewal_or_overwrite(self):
        seal(self.path,self.prepared,self.review,SHA)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        stamp=self.path.stat().st_mtime_ns
        self.assertEqual(open_for_join(self.path,self.joined,SHA),(self.prepared,self.review))
        self.assertEqual(self.path.stat().st_mtime_ns,stamp)
        with self.assertRaises(FileExistsError):
            seal(self.path,self.prepared,self.review,SHA)

    def test_wrong_join_identity_or_digest_rejected(self):
        seal(self.path,self.prepared,self.review,SHA)
        with self.assertRaisesRegex(ValueError,"match joined"):
            open_for_join(self.path,dict(self.joined,plan_sha256="b"*64),SHA)
        with self.assertRaisesRegex(ValueError,"foreign Run"):
            open_for_join(self.path,dict(self.joined,run_id="RUN-"+"B"*16),SHA)

    def test_tampering_and_wide_permissions_rejected(self):
        seal(self.path,self.prepared,self.review,SHA)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,"snapshot file"):
            open_for_join(self.path,self.joined,SHA)
        self.path.chmod(0o600)
        doc=json.loads(self.path.read_bytes())
        doc["review"]["binding"]["root_cause"]="tampered"
        self.path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError,"match joined"):
            open_for_join(self.path,self.joined,SHA)

    def test_symlink_and_non_private_directory_refused(self):
        other=self.path.with_name("other")
        other.write_text("unchanged")
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            open_for_join(self.path,self.joined,SHA)
        with self.assertRaises(OSError):
            seal(self.path,self.prepared,self.review,SHA)
        self.assertEqual(other.read_text(),"unchanged")
        self.path.unlink()
        self.path.parent.chmod(0o755)
        with self.assertRaisesRegex(ValueError,"snapshot directory"):
            seal(self.path,self.prepared,self.review,SHA)


class CanonicalStartupTest(unittest.TestCase):
    setUp=owner_fixture.CacheOwnerBootstrapTest.setUp

    def start(self):
        return boot.cache_policy_owner_window(owner=self.owner,ledger=None,receipt=self.owner._receipt,
            review_id=self.request["review_id"],run_id=self.run["run_id"],read_context=self.adapter._context,
            publication_guard=None,db_path=self.db,source_sha=SHA,capture_canonical=True)

    def test_snapshot_uses_only_existing_packet_and_precedes_endpoint(self):
        phase=[]
        @contextmanager
        def server(*_args,**_kwargs):
            self.assertEqual(phase,["seal"])
            phase.append("open")
            yield
        def capture(path,prepared,review,sha):
            self.assertEqual(path,self.db.with_name(FILENAME))
            self.assertEqual((prepared,review,sha),(self.prepared,{"review_id":self.request["review_id"]},SHA))
            phase.append("seal")
        with patch.dict(os.environ,owner_fixture.CONFIG,clear=True), \
             patch.object(boot,"dependency_owner_server",server),patch.object(boot,"seal",capture):
            with self.start() as handoff:
                self.assertEqual(handoff["plan_sha256"],self.request["plan_sha256"])
                self.assertNotIn(FILENAME,repr(handoff))
        self.assertEqual(phase,["seal","open"])
        self.assertEqual(self.read_count,1)
        self.assertEqual(self.target.attempts,0)

    def test_failed_snapshot_never_opens_owner_endpoint(self):
        with patch.dict(os.environ,owner_fixture.CONFIG,clear=True), \
             patch.object(boot,"dependency_owner_server") as server, \
             patch.object(boot,"seal",side_effect=FileExistsError):
            with self.assertRaises(FileExistsError):
                with self.start():
                    self.fail("handoff returned")
            server.assert_not_called()
        self.assertEqual(self.target.attempts,0)
