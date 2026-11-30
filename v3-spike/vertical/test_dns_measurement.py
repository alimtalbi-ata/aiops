import unittest
from copy import deepcopy
from lab_dns_fixture import campaign
from dns_measurement import record,assess
from ingestion_demo import ingest
class DNSMeasurementTest(unittest.TestCase):
    def setUp(self):
        self.report=campaign()
        self.rows=[record(self.report["target_id"],phase,self.report[key],"2026-01-01T10:00:0%dZ"%n)
          for n,(phase,key) in enumerate((("baseline","baseline"),("incident","incident"),("recovery","after")))]
    def test_ingest_and_verify(self):
        evidence=ingest(self.rows)["incidents"][0]["evidence"]
        rows=[{"signal":e,"evidence_id":"EVD-"+str(n)} for n,e in enumerate(evidence)]
        self.assertEqual(assess(rows)["state"],"RECOVERED")
        self.assertTrue(all("observation" not in e for e in evidence))
    def test_forged_summary(self):
        self.rows[1]["enterprise"]["dns_measurement"]["window"]["failures"]=0
        with self.assertRaises(ValueError):ingest(self.rows)
    def test_foreign_resource(self):
        self.rows[0]["resource"]="NODE-CI-ROOT"
        with self.assertRaises(ValueError):ingest(self.rows)
    def test_no_http_alias(self):
        self.rows[0]["observation"]={"metric":"latency_ms","phase":"baseline","value":12}
        with self.assertRaises(ValueError):ingest(self.rows)
    def test_no_false_success(self):
        d=campaign(restore=False)
        self.rows[2]=record(self.report["target_id"],"recovery",d["after"],"2026-01-01T10:00:02Z")
        e=ingest(self.rows)["incidents"][0]["evidence"]
        self.assertEqual(assess([{"signal":x,"evidence_id":"EVD-"+str(n)} for n,x in enumerate(e)])["state"],"NOT_RECOVERED")
if __name__=="__main__":unittest.main()
