from pathlib import Path
import ast
import sys
import subprocess
import unittest

from e32_temporal_capture_diagnostics import decode_phase, CaptureFailure


class CapturePhaseTest(unittest.TestCase):
    def test_only_exact_marker_is_retained_and_no_text_is_preserved(self):
        self.assertEqual(decode_phase(b"runtime noise\nE32_UI_PHASE=BROWSER_DOM\n"),"BROWSER_DOM")
        for value in (b"",b"E32_UI_PHASE=SECRET\n",b"E32_UI_PHASE=SCREENSHOT extra",
                      b"E32_UI_PHASE=BROWSER_START\nE32_UI_PHASE=SCREENSHOT\n",b"x"*4097,
                      b"E32_UI_PHASE=\xff",None):
            self.assertEqual(decode_phase(value),"PROCESS_FAILED")
        self.assertEqual(str(CaptureFailure("secret detail")),"PROCESS_FAILED")

    def test_browser_payload_emits_safe_import_phase_in_real_child(self):
        source=Path(__file__).with_name("e32_native_receiver_reconcile.py").read_text()
        capture=next(n for n in ast.parse(source).body
                     if isinstance(n,ast.FunctionDef) and n.name=="capture_temporal_ui")
        script=next(n.value.value for n in capture.body
                    if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)
                    and n.targets[0].id=="code")
        command="import sys; sys.modules['playwright.sync_api']=None; "+ "exec("+repr(script)+")"
        child=subprocess.run([sys.executable,"-I","-B","-c",command],input=b"",
                             capture_output=True,timeout=5)
        self.assertNotEqual(child.returncode,0)
        self.assertEqual(child.stdout,b"")
        self.assertEqual(child.stderr,b"E32_UI_PHASE=BROWSER_IMPORT\n")
        self.assertEqual(decode_phase(child.stderr),"BROWSER_IMPORT")
