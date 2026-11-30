import unittest
from lab_cpu_fixture import cpu_campaign

class CPUFixtureTests(unittest.TestCase):
    def test_recovery(self):
        for restore in (True, False):
            with self.subTest(restore=restore):
                r=cpu_campaign(restore)
                self.assertFalse(r["baseline"]["load_process_active"])
                self.assertTrue(r["incident"]["load_process_active"])
                self.assertEqual(r["after"]["load_process_active"],not restore)
                self.assertEqual(r["verdict"],"RECOVERED" if restore else "NOT_RECOVERED")
                self.assertFalse(r["cpu_saturation_attested"])
                self.assertFalse(r["production_authorized"])
                self.assertEqual(r["worker_executions"],0)
    def test_invalid_input(self):
        for value in (None,1,"true"):
            with self.assertRaises(ValueError):
                cpu_campaign(value)

if __name__=="__main__":
    unittest.main()
