"""Pure projection checks; database/runtime qualification is separate."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from shared.v3_measured_observations import canonical, project


class MeasuredObservationTest(unittest.TestCase):
    def fixture(self):
        rid,iid="RUN-0123456789ABCDEF","INC-CI-INGEST-"+"a"*32
        doc={"run_id":rid,"incident_id":iid,"resource":"NODE-CI-ROOT","signal":{
             "event_id":"m1","source":"metric:lab",
             "observation":{"metric":"latency_ms","phase":"incident","value":121.0},
             "enterprise":{"asset_id":"NODE-CI-ENT-ASSET-PAR","occurred_at":"2026-11-28T17:00:00Z",
                           "measurement":{"classification":"MEASURED_SYNTHETIC_LAB","method":"HTTP_MONOTONIC_MEDIAN_5","samples_ms":[119,120,121,122,123]}}}}
        return rid,iid,doc

    def evidence(self,rid,doc):
        return ("EVD-0123456789ABCDEF","v3-synthetic-ingestion",{"synthetic":True,"run_id":rid},doc,
                hashlib.sha256(canonical(doc).encode()).hexdigest())

    def test_exact_value_time_evidence_and_no_inferred_status(self):
        rid,iid,doc=self.fixture()
        row=project(rid,iid,[self.evidence(rid,doc)])[0]
        self.assertEqual(row[1:5],("NODE-CI-ENT-ASSET-PAR","latency_ms",121,"ms"))
        self.assertEqual(row[5].isoformat(),"2026-11-28T17:00:00+00:00")
        self.assertEqual(row[6],"UNKNOWN")
        self.assertEqual(row[7],"EVD-0123456789ABCDEF")
        self.assertIs(row[8]["production_authorized"],False)
        self.assertEqual(project(rid,iid,[self.evidence(rid,doc)]),[row])

    def test_unmeasured_fixture_not_promoted(self):
        rid,iid,doc=self.fixture()
        del doc["signal"]["enterprise"]
        self.assertEqual(project(rid,iid,[self.evidence(rid,doc)]),[])

    def test_mutations_fail_closed(self):
        rid,iid,doc=self.fixture()
        for field,value in (("occurred_at","not-a-date"),("asset_id","foreign")):
            changed=copy.deepcopy(doc)
            changed["signal"]["enterprise"][field]=value
            with self.assertRaises(ValueError):project(rid,iid,[self.evidence(rid,changed)])
        changed=copy.deepcopy(doc)
        changed["signal"]["observation"]["value"]=122
        with self.assertRaises(ValueError):project(rid,iid,[self.evidence(rid,changed)])
        row=self.evidence(rid,doc)
        with self.assertRaises(ValueError):project(rid,iid,[row,row])
        with self.assertRaises(ValueError):project(rid,iid,[(*row[:4],"0"*64)])
