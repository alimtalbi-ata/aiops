"""Offline contract of the installed callback's one-shot admission."""
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest

from installed_n8n_socket import _one_shot


class OneShotTest(unittest.TestCase):
    def test_denies_second_write_even_if_first_is_unverified(self):
        for result in ({"production_authorized":False,"execution_submitted":False},
                       {"production_authorized":False,"execution_submitted":True},
                       None):
            with self.subTest(result=result), TemporaryDirectory() as loc:
                root = Path(loc)
                invoked = []
                def admit():
                    self.assertTrue((root/"attempt").is_file())
                    invoked.append(None)
                    if result is None:
                        raise RuntimeError("forced fixture error")
                    return result

                call = _one_shot(root, admit)
                if result and result["execution_submitted"] is False:
                    self.assertEqual(call(b"",""), (200, result))
                else:
                    with self.assertRaises((ValueError,RuntimeError)):
                        call(b"","")
                self.assertEqual(call(b"",""),(409,{"state":"ALREADY_ATTEMPTED","production_authorized":False}))
                self.assertEqual(len(invoked),1)
                self.assertEqual(stat.S_IMODE((root/"attempt").stat().st_mode),0o600)
