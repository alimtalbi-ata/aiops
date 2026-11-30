import unittest
from lab_capacity_fixtures import storage_campaign, sql_campaign

class CapacityTests(unittest.TestCase):
    def test_storage(self):
        for restore in (True, False):
            with self.subTest(restore=restore):
                r=storage_campaign(restore)
                self.assertEqual(r["baseline"]["free_bytes"],65536)
                self.assertEqual(r["incident"]["free_bytes"],4096)
                self.assertEqual(r["after"]["free_bytes"],65536 if restore else 4096)
                self.assertEqual(r["verdict"],"RECOVERED" if restore else "NOT_RECOVERED")
                self.assertFalse(r["production_authorized"])
                self.assertEqual(r["worker_executions"],0)
    def test_sql(self):
        for restore in (True, False):
            with self.subTest(restore=restore):
                r=sql_campaign(restore)
                self.assertTrue(r["baseline"]["query_ok"])
                self.assertFalse(r["incident"]["query_ok"])
                self.assertEqual(r["incident"]["active_connections"],3)
                self.assertEqual(r["after"]["query_ok"],restore)
                self.assertEqual(r["verdict"],"RECOVERED" if restore else "NOT_RECOVERED")
                self.assertFalse(r["production_authorized"])
                self.assertEqual(r["worker_executions"],0)
if __name__=="__main__": unittest.main()
