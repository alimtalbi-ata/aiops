import unittest
from copy import deepcopy
from dependency_component_archive import archive_rows, read_archive, encode, digest, ROOTS
from lab_service_dependency_fixtures import campaign

STAMP = '2026-12-02T00:00:00Z'

def signals(rows):
    return [{'event_id':r['id'],'source':'event:'+r['source'],'enterprise':r['enterprise']} for r in rows]

class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [campaign(k,restore=r) for k in ROOTS for r in (True,False)]
    def test_roundtrip(self):
        for r in self.cases:
            rows=archive_rows(r,STAMP)
            self.assertEqual(len(rows),3)
            self.assertTrue(all(len(x['enterprise']['message'])<=256 for x in rows))
            self.assertEqual(read_archive(signals(rows[::-1]),ROOTS[r['incident_type']]),(r,STAMP,digest(r)))
    def test_mutated_receipts(self):
        for r in self.cases:
            for k,v in [('verdict','FORGED'),('worker_executions',1),('policy_admissions',1),('production_authorized',True),('vendor_connection',True),('controller_restorations',True)]:
                with self.assertRaises(ValueError): archive_rows(dict(r,**{k:v}),STAMP)
    def test_tampered_readback(self):
        r=self.cases[0]; rows=signals(archive_rows(r,STAMP)); root=ROOTS[r['incident_type']]
        for bad in [rows[:2],rows+[rows[0]],[rows[0],rows[0],rows[2]]]:
            with self.assertRaises(ValueError): read_archive(bad,root)
        for k,v in [('event_id','foreign'),('source','event:foreign')]:
            bad=deepcopy(rows);bad[0][k]=v
            with self.assertRaises(ValueError):read_archive(bad,root)
        for k,v in [('asset_id','foreign'),('occurred_at','2026-12-02T00:00:01Z')]:
            bad=deepcopy(rows);bad[0]['enterprise'][k]=v
            with self.assertRaises(ValueError):read_archive(bad,root)
        import json
        bad=deepcopy(rows); data=json.loads(bad[0]['enterprise']['message']);data['s'][0][1]+=1;bad[0]['enterprise']['message']=encode(data)
        with self.assertRaises(ValueError):read_archive(bad,root)
    def test_mixed_targets(self):
        r,s=self.cases[:2];root=ROOTS[r['incident_type']]
        with self.assertRaises(ValueError):read_archive(signals(archive_rows(r,STAMP)[:2]+archive_rows(s,STAMP)[2:]),root)
        with self.assertRaises(ValueError):read_archive(signals(archive_rows(r,STAMP)),ROOTS[self.cases[2]['incident_type']])

if __name__=='__main__':unittest.main()
