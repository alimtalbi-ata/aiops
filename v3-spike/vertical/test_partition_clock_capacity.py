from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from enterprise_clock import EnterpriseClock
from poc_partition_clock_capacity import prepare,measure_worlds,restore_worlds,stable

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
    def test_missing_world_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            world=Path(root)/"worlds"
            prepare(world,1)
            with self.assertRaises(ValueError):measure_worlds(world,2)
if __name__=="__main__":unittest.main()
