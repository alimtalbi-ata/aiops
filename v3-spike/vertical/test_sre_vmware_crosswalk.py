import unittest
from sre_vmware_crosswalk import crosswalk

class VMwareCrosswalkTests(unittest.TestCase):
    def test_existing_signals(self):
        for incident, metric in (("VCENTER_API_DOWN", "api_health"),
                                 ("ESXI_HOST_DOWN", "host_health"),
                                 ("SAN_MULTIPATH_DEGRADED", "active_paths")):
            row = crosswalk(incident)
            self.assertEqual(row["signal"], metric)
            self.assertEqual(row["operational_decision"], "DENY")
            for key in ("observed_evidence", "action_authorized", "production_authorized"):
                self.assertIs(row[key], False)

    def test_unknown_rejected(self):
        for value in (None, [], "VCENTER_API_DOWN ", "DELETE_VM", "NAS_LATENCY"):
            with self.assertRaises(ValueError):
                crosswalk(value)
