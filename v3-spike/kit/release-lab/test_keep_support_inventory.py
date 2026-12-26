import hashlib
import tempfile
import unittest
from pathlib import Path
from keep_support_inventory import NAMES, verify_expanded

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bundle=Path(self.tmp.name)
        self.root=self.bundle/"keep-lab"
        self.root.mkdir()
        self.inventory={}
        for name in NAMES:
            data=name.encode()
            (self.root/name).write_bytes(data)
            self.inventory["keep-lab/"+name]=hashlib.sha256(data).hexdigest()

    def test_exact(self):
        self.assertEqual(len(NAMES),28)
        self.assertEqual(verify_expanded(self.bundle,self.inventory),{"files":28,"production_authorized":False})

    def test_missing(self):
        (self.root/"keep_adapter.py").unlink()
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_extra(self):
        (self.root/"extra").write_text("extra")
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_corruption(self):
        (self.root/"keep_adapter.py").write_text("changed")
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_symlink(self):
        p=self.root/"keep_adapter.py"
        p.unlink()
        p.symlink_to(self.root/"keep_replay.py")
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_manifest_missing(self):
        del self.inventory["keep-lab/keep_adapter.py"]
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_manifest_extra(self):
        self.inventory["keep-lab/unexpected"]="0"*64
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_directory_substitution(self):
        p=self.root/"keep_adapter.py"
        p.unlink()
        p.mkdir()
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_root_symlink(self):
        moved=self.bundle/"moved"
        self.root.rename(moved)
        self.root.symlink_to(moved,target_is_directory=True)
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_oversize(self):
        (self.root/"keep_adapter.py").write_bytes(b"x"*(1024**2+1))
        with self.assertRaises(ValueError):
            verify_expanded(self.bundle,self.inventory)

    def test_unreviewed_producer_identity(self):
        from derive_keep_candidate_pins import candidate
        for source,run in [("0"*40,51385399652),("20c2b526ed80b3a1b4c021e9b311b355f913dc30",51362614485),("cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3",51385399652)]:
            with self.subTest(source=source,run=run), self.assertRaises(ValueError):
                candidate(self.bundle/"absent.zip",{},source=source,run=run,branch="lab/keep-gamma-oci-convergence-20261223")

    def test_unreviewed_branch(self):
        from derive_keep_candidate_pins import candidate
        with self.assertRaises(ValueError):
            candidate(self.bundle/"absent.zip",{},source="20c2b526ed80b3a1b4c021e9b311b355f913dc30",run=51385399652,branch="main")

if __name__=="__main__":
    unittest.main()
