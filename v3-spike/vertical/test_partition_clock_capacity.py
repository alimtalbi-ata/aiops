from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from enterprise_clock import EnterpriseClock
from poc_partition_clock_capacity import prepare,measure_worlds,restore_worlds,stable,snapshot_worlds

class PartitionClockTests(unittest.TestCase):
    def test_persist_reopen_restore_and_corruption(self):
        with tempfile.TemporaryDirectory() as root:
            world=Path(root)/"worlds";backup=Path(root)/"backup"
            p=prepare(world,2)
            self.assertEqual(p["committed_ticks"],32)
            initial=stable(measure_worlds(world,2))
            self.assertEqual(initial,stable(measure_worlds(world,2)))
            restore_worlds(world,backup,2)
            self.assertEqual(initial,stable(measure_worlds(backup,2)))
            clock=EnterpriseClock(backup/"PART-0001")
            with closing(clock.connect()) as db,db:
                db.execute("UPDATE parametric_ticks SET payload_hash=? WHERE tick=4",("0"*64,))
            with self.assertRaises(ValueError):measure_worlds(backup,2)
            self.assertEqual(initial,stable(measure_worlds(world,2)))
    def test_legacy_unsupported_visible_and_unexpected_rejected(self):
        from enterprise_partition_capacity import measure
        from test_enterprise_datacenter_scenarios import graph
        from enterprise_context import P
        row={"resource":P+"PC-FIN-01","metric":"device_error_count","unit":"count","tick":4,
             "occurred_at":"2026-01-01T09:04:00Z","value":12,
             "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        g=graph()
        with self.assertRaises(ValueError):measure([("PART-0000",g,[row])],through_tick=4)
        result=measure([("PART-0000",g,[row])],through_tick=4,allow_legacy_unsupported=True)
        self.assertEqual(result["unsupported_by_metric"],{"device_error_count":1})
        self.assertEqual(result["totals"]["unique"],0)
        self.assertEqual(result["review_counts"]["UNCORROBORATED_ALERT"],0)
        with self.assertRaises(ValueError):measure([("PART-0000",g,[dict(row,metric="unknown_metric")])],
            through_tick=4,allow_legacy_unsupported=True)
    def test_full_state_snapshot_and_publication_count(self):
        with tempfile.TemporaryDirectory() as root:
            world=Path(root)/"worlds";backup=Path(root)/"backup"
            p=prepare(world,2)
            before=snapshot_worlds(world,2)
            self.assertEqual(before["journal_publications"],p["fixture_publications"])
            self.assertEqual(before["journal_publications"],8)
            measure_worlds(world,2)
            self.assertEqual(before,snapshot_worlds(world,2))
            restore_worlds(world,backup,2)
            self.assertEqual(before,snapshot_worlds(backup,2))
            clock=EnterpriseClock(backup/"PART-0001")
            with closing(clock.connect()) as db,db:
                db.execute("UPDATE activity SET payload_hash=? WHERE tick=4",("0"*64,))
            self.assertNotEqual(before,snapshot_worlds(backup,2))
            self.assertEqual(before,snapshot_worlds(world,2))
            with closing(clock.connect()) as db,db:
                db.execute("UPDATE journal SET receipt=NULL WHERE tick=3")
            with self.assertRaises(ValueError):snapshot_worlds(backup,2)
    def test_missing_world_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            world=Path(root)/"worlds"
            prepare(world,1)
            with self.assertRaises(ValueError):measure_worlds(world,2)
if __name__=="__main__":unittest.main()
