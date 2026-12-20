"""Regression for private receiver umask and non-root companion bind roots."""
import os
from pathlib import Path
import stat
import tempfile
import unittest

from named_e17_measured_assets import initialize, atomic_new


class MeasuredAssetPermissions(unittest.TestCase):
    def test_private_umask_does_not_hide_companion_bind_roots(self):
        for mask in (0o077, 0o022):
            with self.subTest(umask=oct(mask)), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                root.chmod(0o700)
                previous=os.umask(mask)
                try:
                    dirs=initialize(root)
                    self.assertEqual(set(dirs),{"discovery","dashboards","exporter"})
                    for path in dirs.values():
                        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o755)
                    self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
                    targets=dirs["discovery"]/"targets.json"
                    self.assertEqual(targets.read_bytes(),b"[]\n")
                    self.assertEqual(stat.S_IMODE(targets.stat().st_mode),0o644)
                    for role,name in (("dashboards","fixture.json"),("exporter","metrics.txt")):
                        path=dirs[role]/name
                        atomic_new(path,b"synthetic fixture\n")
                        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o644)
                    self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
                finally:
                    os.umask(previous)


if __name__ == "__main__":
    unittest.main()
