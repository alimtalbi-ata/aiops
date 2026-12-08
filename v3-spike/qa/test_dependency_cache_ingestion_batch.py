"""Read-only batch cross-check against the same codec used at ingestion."""
from copy import deepcopy
import unittest

from dependency_cache_canonical_readback import verify_ingestion_batch
from dependency_component_archive import digest
from dependency_preaction_evidence import SOURCE as OBSERVATION
from dependency_preaction_review_binding import SOURCE as REVIEW
from ingestion_demo import ingest

ROOT = "NODE-CI-ENT-CACHE-PAY"
STAMP = "2026-12-08T03:00:00Z"


class E32OriginalBatchTests(unittest.TestCase):
    def setUp(self):
        names = ("pre-observation-baseline", "pre-observation-incident", "pre-review-fresh")
        records = [{"id":name,"kind":"event","source":source,"resource":ROOT,
                    "tenant":"synthetic-demo","synthetic":True,"severity":severity,
                    "enterprise":{"asset_id":ROOT,"occurred_at":STAMP,"message":name}}
                   for name,source,severity in zip(names,(OBSERVATION,OBSERVATION,REVIEW),
                                                  ("warning","critical","critical"))]
        incident, = ingest(records)["incidents"]
        self.sha = digest(incident)
        self.inc = "INC-CI-INGEST-" + self.sha[:32]
        by_name = {s["event_id"]:s for s in incident["evidence"]}
        self.refs = {}
        self.items = []
        for i,name in enumerate(names,1):
            eid = "EVD-" + f"{i:016X}"
            self.refs[f"O{i:03}"] = {"evidence_id":eid}
            self.items.append({"evidence_id":eid,"payload":{"signal":by_name[name],
                "resource":ROOT,"correlation_id":incident["id"]}})

    def test_native_codec_reconstructs_full_digest_independent_of_read_order(self):
        self.assertEqual(verify_ingestion_batch(self.items[::-1],self.refs,self.inc,self.sha),
                         self.sha)

    def test_prefix_alone_is_not_the_batch(self):
        other = self.sha[:-1] + ("0" if self.sha[-1] != "0" else "1")
        with self.assertRaisesRegex(ValueError,"batch mismatch"):
            verify_ingestion_batch(self.items,self.refs,self.inc,other)
        with self.assertRaisesRegex(ValueError,"foreign Core"):
            verify_ingestion_batch(self.items,self.refs,"INC-CI-INGEST-"+"0"*32,self.sha)

    def test_other_correlation_and_duplicate_signal_are_refused(self):
        other = deepcopy(self.items)
        other[0]["payload"]["correlation_id"] = "FOREIGN"
        with self.assertRaises(ValueError):
            verify_ingestion_batch(other,self.refs,self.inc,self.sha)
        with self.assertRaises(ValueError):
            verify_ingestion_batch([self.items[0]]*3,self.refs,self.inc,self.sha)

    def test_alias_or_normalized_evidence_drift_is_refused(self):
        refs = {**self.refs,"O001":self.refs["O003"],"O003":self.refs["O001"]}
        with self.assertRaisesRegex(ValueError,"signal role"):
            verify_ingestion_batch(self.items,refs,self.inc,self.sha)
        other = deepcopy(self.items)
        other[1]["payload"]["signal"]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError,"batch mismatch"):
            verify_ingestion_batch(other,self.refs,self.inc,self.sha)
