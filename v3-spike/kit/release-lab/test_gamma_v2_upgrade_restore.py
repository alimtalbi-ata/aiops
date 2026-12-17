import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import gamma_v2_upgrade_restore as restore

class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "db.tar.gz"
        self.info = {"Mounts": [{"Name": "a"*64, "Destination": "/data", "Type": "volume"}],
                     "HostConfig": {"NetworkMode": "none", "PortBindings": {}}}

    def archive(self, *files):
        with tarfile.open(self.path, "w:gz") as tar:
            for name in files:
                item = tarfile.TarInfo(name)
                item.size = 1
                tar.addfile(item, io.BytesIO(b"x"))

    def test_postgres(self):
        self.archive("./PG_VERSION", "./global/pg_control")
        self.assertEqual(restore.archive_for(self.folder, "db", False), self.path)

    def test_glpi(self):
        self.archive("mysql/table", "glpi/table")
        self.assertEqual(restore.archive_for(self.folder, "db", True), self.path)

    def test_traversal(self):
        self.archive("mysql/table", "glpi/table", "../file")
        with self.assertRaises(ValueError):
            restore.archive_for(self.folder, "db", True)

    def test_empty_cluster(self):
        self.archive("PG_VERSION")
        with self.assertRaises(ValueError):
            restore.archive_for(self.folder, "db", False)

    def test_existing_volume(self):
        with self.assertRaises(ValueError):
            restore.check_mount(self.info, "/data", ["a"*64])

    def test_network(self):
        self.info["HostConfig"]["NetworkMode"] = "bridge"
        with self.assertRaises(ValueError):
            restore.check_mount(self.info, "/data", [])

    @patch.object(restore, "docker")
    def test_no_password_in_arguments(self, docker):
        docker.side_effect = ["true", "3"]
        restore.probe("glpi-db", "copy", {"MYSQL_ROOT_PASSWORD": "fake-secret"})
        self.assertNotIn("fake-secret", str(docker.call_args.args))
        self.assertEqual(docker.call_args.kwargs["input"], b"fake-secret\n")

    @patch.object(restore, "probe", side_effect=ValueError("SQL failed"))
    @patch.object(restore, "docker")
    def test_cleanup_on_error(self, docker, probe):
        self.archive("PG_VERSION")
        row = dict(id="original", image_reference="pg", volumes=[dict(destination="/data")])
        live = dict(services={"postgres": row}, volumes=["live"])
        docker.side_effect = ["[]", "b"*64, json.dumps([self.info]), "", "", ""]
        with self.assertRaisesRegex(ValueError, "SQL failed"):
            restore.rehearse("postgres", live, self.path)
        docker.assert_called_with("rm", "-fv", "b"*64)
        self.assertIn("--network=none", docker.call_args_list[1].args)
        self.assertIn("--pull=never", docker.call_args_list[3].args)
        self.assertNotIn("src=live", str(docker.call_args_list))
