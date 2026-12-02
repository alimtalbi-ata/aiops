import unittest
from enterprise_partition_capacity import measure
from poc_partition_capacity import partitions,partition_rows
from test_enterprise_datacenter_scenarios import graph

class PartitionTests(unittest.TestCase):
    def test_scoped_counts_and_identical_local_refs(self):
        g=graph();rows=partition_rows(0)
        single=measure([("PART-0000",g,rows)],through_tick=4)
        pair=measure([("PART-0000",g,rows),("PART-0001",g,rows)],through_tick=4)
        self.assertEqual(pair["totals"]["unique"],2*single["totals"]["unique"])
        self.assertEqual(pair["duplicates"],2*single["duplicates"])
        self.assertEqual(pair["partition_summary"][0]["projection_sha256"],pair["partition_summary"][1]["projection_sha256"])
        self.assertNotEqual(pair["scope_sha256"],single["scope_sha256"])
        self.assertFalse(pair["tenant_acl_qualified"])
    def test_order_invariance(self):
        rows=list(partitions(3))
        a=measure(rows,through_tick=4);b=measure(reversed(rows),through_tick=4)
        for k in ("totals","review_counts","partition_summary","scope_sha256"):self.assertEqual(a[k],b[k])
    def test_duplicate_partition_denied(self):
        g=graph();rows=partition_rows(0)
        with self.assertRaises(ValueError):measure([("PART-0000",g,rows)]*2,through_tick=4)
    def test_unknown_partition_denied(self):
        with self.assertRaises(ValueError):measure([("tenant-real",graph(),partition_rows(0))],through_tick=4)
    def test_foreign_resource_denied(self):
        rows=partition_rows(0);rows[0]["resource"]="NODE-CI-ENT-FOREIGN"
        with self.assertRaises(ValueError):measure([("PART-0000",graph(),rows)],through_tick=4)
    def test_empty_denied(self):
        with self.assertRaises(ValueError):measure([],through_tick=4)
if __name__=="__main__":unittest.main()
