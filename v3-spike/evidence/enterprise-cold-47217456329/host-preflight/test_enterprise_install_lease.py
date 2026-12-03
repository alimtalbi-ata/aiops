import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from enterprise_install_lease import LOCK, _lease, installation_lease, Refusal


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / 'aiops-v3-enterprise-lab'
        self.root.mkdir(mode=0o700)
        self.uid = os.getuid()

    def test_acquire_release_same_inode(self):
        with _lease(self.root, self.uid) as check:
            check()
            inode = (self.root / LOCK).stat().st_ino
        with _lease(self.root, self.uid):
            self.assertEqual((self.root / LOCK).stat().st_ino, inode)

    def test_real_process_contention(self):
        child = 'from enterprise_install_lease import _lease,Refusal; from pathlib import Path; import os,sys\ntry:\n with _lease(Path(sys.argv[1]),os.getuid()): pass\nexcept Refusal as e:\n print(e);sys.exit(2)'
        with _lease(self.root, self.uid):
            out = subprocess.run([sys.executable,'-B','-c',child,str(self.root)],cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10)
            self.assertEqual(out.returncode,2)
            self.assertEqual(out.stdout.strip(),'INSTALLER_BUSY')
        out = subprocess.run([sys.executable,'-B','-c',child,str(self.root)],cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10)
        self.assertEqual(out.returncode,0)

    def test_symlink_refused(self):
        target=self.root/'target'; target.touch(mode=0o600)
        (self.root/LOCK).symlink_to(target)
        with self.assertRaises(OSError):
            with _lease(self.root,self.uid): pass
        self.assertEqual(target.read_bytes(),b'')

    def test_hardlink_refused(self):
        target=self.root/'target'; target.touch(mode=0o600); os.link(target,self.root/LOCK)
        with self.assertRaisesRegex(Refusal,'UNSAFE_LEASE_FILE'):
            with _lease(self.root,self.uid): pass

    def test_nonempty_refused(self):
        p=self.root/LOCK; p.write_text('foreign'); p.chmod(0o600)
        with self.assertRaisesRegex(Refusal,'UNSAFE_LEASE_FILE'):
            with _lease(self.root,self.uid): pass
        self.assertEqual(p.read_text(),'foreign')

    def test_open_permissions_refused(self):
        p=self.root/LOCK; p.touch(); p.chmod(0o644)
        with self.assertRaisesRegex(Refusal,'UNSAFE_LEASE_FILE'):
            with _lease(self.root,self.uid): pass

    def test_root_permissions_refused(self):
        self.root.chmod(0o755)
        with self.assertRaisesRegex(Refusal,'LEASE_ROOT_NOT_PRIVATE'):
            with _lease(self.root,self.uid): pass

    def test_replacement_refused(self):
        with self.assertRaisesRegex(Refusal,'UNSAFE_LEASE_FILE|LEASE_FILE_REPLACED'):
            with _lease(self.root,self.uid) as check:
                (self.root/LOCK).unlink(); (self.root/LOCK).touch(mode=0o600); check()

    def test_release_on_exception(self):
        with self.assertRaisesRegex(RuntimeError,'test'):
            with _lease(self.root,self.uid): raise RuntimeError('test')
        with _lease(self.root,self.uid): pass

    def test_public_root_refusal_before_mutation(self):
        with patch('enterprise_install_lease.os.getuid',return_value=0):
            with self.assertRaisesRegex(Refusal,'ROOT_USER_REFUSED'):
                with installation_lease(self.root): pass
        self.assertFalse((self.root/LOCK).exists())

if __name__=='__main__': unittest.main(verbosity=2)
