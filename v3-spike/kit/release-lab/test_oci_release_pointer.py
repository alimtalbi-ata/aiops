import json
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from oci_release_pointer import switch

A, B, C = ('sha256:' + c * 64 for c in 'abc')

class PointerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
    def test_switch_and_rollback(self):
        switch(self.root, None, A)
        switch(self.root, A, B)
        result = switch(self.root, B, A, rollback=True)
        self.assertEqual(result, dict(active=A, previous=B, production_authorized=False))
        self.assertEqual(json.loads((self.root/'release-pointer.json').read_bytes()), result)
    def test_reject_stale_and_foreign_rollback(self):
        switch(self.root, None, A)
        switch(self.root, A, B)
        before = (self.root/'release-pointer.json').read_bytes()
        for expected, target, rollback in [(A,C,False),(B,C,True),(B,B,False)]:
            with self.assertRaises(ValueError):
                switch(self.root, expected, target, rollback=rollback)
        self.assertEqual((self.root/'release-pointer.json').read_bytes(), before)
    def test_concurrent_cas(self):
        switch(self.root, None, A)
        def attempt(target):
            try:
                switch(self.root, A, target)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, [B,C])), [False,True])
    def test_symlink_rejected(self):
        (self.root/'release-pointer.json').symlink_to(self.root/'missing')
        with self.assertRaises(ValueError):
            switch(self.root, None, A)

if __name__ == '__main__':
    unittest.main()
