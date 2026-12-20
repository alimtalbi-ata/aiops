"""A deferred read-only navigation failure must never become a PASS."""
import copy
import unittest
from named_e17_console_capture import deferrable_navigation_failure

IMAGES={"temporal-ui":{"reference":"pinned-ui"},"enterprise-browser":{"reference":"pinned-browser"}}
SOURCE="a"*40
RID="RUN-0123456789ABCDEF"

def fixture():
    return {"classification":"V3_E17_NATIVE_CONSOLE_CAPTURE","result":"FAIL","source_sha":SOURCE,
            "run_id":RID,"signed_console_images":copy.deepcopy(IMAGES),"same_origin_write_attempts":0,
            "production_authorized":False,"named_operator_browser_qualified":False,
            "phase":"GAMMA_VERIFY_SELECTION","console_results":{
                "gamma":{"result":"FAIL","phase":"GAMMA_VERIFY_SELECTION","error_type":"TimeoutError"},
                "temporal":{"result":"PASS","phase":"FINAL_READBACK","error_type":None}}}


class DeferNavigationTests(unittest.TestCase):
    def allowed(self,row,exc=None):
        return deferrable_navigation_failure(row,source=SOURCE,run_id=RID,signed_images=IMAGES,
            failure=exc or ValueError("browser phase failed: "+row.get("phase","")))

    def test_scoped_navigation_failure(self):
        self.assertTrue(self.allowed(fixture()))

    def test_receipt_must_be_failure_with_zero_writes(self):
        for key,value in (("result","PASS"),("same_origin_write_attempts",1),
                          ("same_origin_write_attempts",False),("production_authorized",True),
                          ("source_sha","other"),("run_id","other"),("signed_console_images",{})):
            with self.subTest(key=key):
                row=fixture();row[key]=value
                self.assertFalse(self.allowed(row))

    def test_proof_or_envelope_errors_hard_stop(self):
        for phase in ("GAMMA_VERIFY_READBACK","PROCESS_OR_ENVELOPE","FINAL_READBACK"):
            row=fixture();row["phase"]=phase;row["console_results"]["gamma"]["phase"]=phase
            self.assertFalse(self.allowed(row))
        row=fixture();row["console_results"]["gamma"]["error_type"]="ValueError"
        self.assertFalse(self.allowed(row))

    def test_unrelated_exception_not_deferred(self):
        self.assertFalse(self.allowed(fixture(),ValueError("signed console capture mismatch")))

    def test_missing_or_unexpected_console_outcome(self):
        row=fixture();del row["console_results"]["temporal"]
        self.assertFalse(self.allowed(row))
        row=fixture();row["console_results"]["gamma"]["result"]="PASS"
        self.assertFalse(self.allowed(row))


if __name__=="__main__":
    unittest.main()
