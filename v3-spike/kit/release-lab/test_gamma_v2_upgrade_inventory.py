import json
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import gamma_v2_upgrade_inventory as inv

class InventoryTests(unittest.TestCase):
    def test_root_rejected(self):
        with patch.object(inv.os, "getuid", return_value=0):
            with self.assertRaises(ValueError):
                inv.inventory("v3-lab-enterprise")

    def test_foreign_project_rejected(self):
        with patch.object(inv.os, "getuid", return_value=1000):
            with self.assertRaises(ValueError):
                inv.inventory("production")

    def test_inventory_redacts_environment(self):
        row = {"Id":"container", "Image":"sha256:image",
               "Config":{"Labels":{"com.docker.compose.project":"v3-lab-enterprise",
                                  "com.docker.compose.service":"core"},
                         "Image":"core@sha256:manifest", "Env":["PASSWORD=private"]},
               "State":{"Running":True,"Health":{"Status":"healthy"}},
               "Mounts":[{"Type":"volume","Name":"data","Destination":"/data","RW":True}]}
        outputs = ['["name=rootless"]', "daemon", "container", json.dumps([row]), "daemon"]
        with patch.object(inv.os,"getuid",return_value=1000), patch.object(inv.Path,"lstat",return_value=SimpleNamespace(st_mode=stat.S_IFSOCK,st_uid=1000)), patch.object(inv.subprocess,"check_output",side_effect=outputs):
            result = inv.inventory("v3-lab-enterprise")
        self.assertEqual(result["volumes"], ["data"])
        self.assertNotIn("private", json.dumps(result))
        self.assertFalse(result["migration_authorized"])

if __name__ == "__main__":
    unittest.main()
