"""Pure measured impact projection, never synthetic business outcome claims."""
import json
import sys
import unittest
from pathlib import Path
from decimal import Decimal
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from shared.v3_measured_impact import project


class ImpactTest(unittest.TestCase):
    def row(self,phase,value,i,app="NODE-CI-ENT-APP-PAY"):
        return ("OBS-"+str(i),"NODE-CI-ENT-ASSET-PAR","latency_ms",Decimal(value),"ms",
                datetime(2026,11,28,tzinfo=timezone.utc)+timedelta(seconds=i),"UNKNOWN",
                "EVD-"+str(i),{"run_id":"R","incident_id":"I","resource":"NODE-CI-ROOT",
                "phase":phase,"enterprise":{"application_id":app},"evidence_sha256":"a"*64,
                "production_authorized":False})

    def test_paired_measurement_keeps_business_unknown(self):
        rows=[self.row("incident","120",2),self.row("baseline","10",1)]
        out=project("R","I",rows)
        self.assertEqual(len(out),1)
        self.assertEqual(out[0][1:6],("R","I","NODE-CI-ENT-APP-PAY","UNKNOWN",0))
        reason=json.loads(out[0][6])
        self.assertTrue(reason["latency_regression_observed"])
        self.assertEqual(reason["score_semantics"],"NOT_EVALUATED")
        self.assertFalse(reason["causality_established"])
        self.assertEqual(out[0][7],["EVD-1","EVD-2"])
        self.assertEqual(out,project("R","I",list(reversed(rows))))

    def test_no_pair_no_assessment(self):
        self.assertEqual(project("R","I",[self.row("baseline","10",1)]),[])
        self.assertEqual(project("R","I",[self.row("baseline","10",1),self.row("incident","120",2,"NODE-CI-ENT-APP-HR")]),[])

    def test_ambiguous_or_reversed_or_foreign_refused(self):
        for rows in ([self.row("baseline","10",1),self.row("baseline","11",2)],
                     [self.row("baseline","10",2),self.row("incident","120",1)]):
            with self.assertRaises(ValueError):project("R","I",rows)
        with self.assertRaises(ValueError):project("foreign","I",[self.row("baseline","10",1)])
