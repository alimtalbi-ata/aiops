"""Independent, synthetic checks of the pinned CENTRAL checkout."""
import json
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from ingestion_demo import ingest

CENTRAL = "138bb53b75fbc7a50d7a7df72713743ea9f41c6f"
SUITES = ["test_ingestion_demo","test_analyst_critic","test_evidence_integrity","test_tenant_convergence","test_vertical_demo","test_enterprise_correlation","test_hitl_demo","test_poc_restore_check","test_e17_temporal_restore"]


class Incident(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id="D"+str(n), kind=kind, source=source,
                          tenant="synthetic-demo", synthetic=True, resource="demo-node",
                          severity="critical") for n, (kind, source) in enumerate(
                          [("metric", "monitor"), ("log", "application"), ("event", "change")])]

    def test_three_signals_and_duplicate(self):
        result = ingest(self.rows + self.rows[:1])
        incident, = result["incidents"]
        self.assertEqual((result["ingestion"]["received"], result["ingestion"]["unique"],
                          incident["alert_count"]), (4, 3, 3))
        self.assertEqual({e["source"] for e in incident["evidence"]},
                         {"metric:monitor", "log:application", "event:change"})
        self.assertEqual(len({e["sha256"] for e in incident["evidence"]}), 3)
        self.assertEqual(incident["rca"]["status"], "UNKNOWN")
        self.assertEqual(incident["policy"], "DENY")
        self.assertIs(incident["production_authorized"], False)
        self.assertEqual(result["incidents"], ingest(self.rows[::-1])["incidents"])
        print(json.dumps({"received":4,"unique":3,"incidents":1,"rca":"UNKNOWN",
                          "product":CENTRAL,"synthetic":True,"production_authorized":False}))

    def test_conflicting_identity(self):
        with self.assertRaises(ValueError):
            ingest(self.rows + [dict(self.rows[0], severity="warning")])

    def test_mixed_tenant_denied(self):
        with self.assertRaises(ValueError):
            ingest(self.rows + [dict(self.rows[0], id="D4", tenant="tenant-b")])

    def test_false_recovery_refused(self):
        self.rows[0]["observation"] = dict(metric="latency_ms", phase="recovery", value=1)
        with self.assertRaises(ValueError):
            ingest(self.rows)


if __name__ == "__main__":
    loader = unittest.TestLoader()
    tests = loader.loadTestsFromNames(SUITES)
    tests.addTests(loader.loadTestsFromTestCase(Incident))
    ids = []
    def collect(suite):
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                collect(test)
            else:
                ids.append(test.id())
    collect(tests)
    start = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    suite = ET.Element("testsuite", name="CENTRAL-"+CENTRAL, tests=str(result.testsRun),
                       errors=str(len(result.errors)), failures=str(len(result.failures)),
                       skipped=str(len(result.skipped)), time=str(time.monotonic()-start))
    cases = {i: ET.SubElement(suite, "testcase", classname=i.rsplit(".",1)[0],
                              name=i.rsplit(".",1)[1]) for i in ids}
    for kind, entries in (("error",result.errors), ("failure",result.failures), ("skipped",result.skipped)):
        for test, detail in entries:
            owner = getattr(test, "test_case", test)
            if owner.id() in cases:
                ET.SubElement(cases[owner.id()], kind).text = detail
    ET.ElementTree(suite).write(sys.argv[1], encoding="utf-8", xml_declaration=True)
    if not result.wasSuccessful() or result.skipped or len(cases) != result.testsRun or result.testsRun != 68:
        raise SystemExit("incomplete or failing pinned suite")
