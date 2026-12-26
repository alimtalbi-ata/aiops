import unittest
from copy import deepcopy

from oci_build_inputs import fingerprint


class BuildInputTests(unittest.TestCase):

    def setUp(self):
        self.files = {
            "app/core/main.py": {
                "mode": "100644",
                "sha256": "a" * 64,
            },
            "app/core/Dockerfile": {
                "mode": "100644",
                "sha256": "b" * 64,
            },
        }
        self.parent = "sha256:" + "c" * 64

    def fp(self, files=None, parent=None, params=None):
        return fingerprint(
            "core",
            self.files if files is None else files,
            self.parent if parent is None else parent,
            {} if params is None else params,
        )

    def test_deterministic(self):
        self.assertEqual(self.fp(), self.fp())

    def test_file_order_independent(self):
        files = dict(reversed(list(self.files.items())))
        self.assertEqual(self.fp(), self.fp(files))

    def test_content_change(self):
        files = deepcopy(self.files)
        files["app/core/main.py"]["sha256"] = "d" * 64
        self.assertNotEqual(self.fp(), self.fp(files))

    def test_mode_change(self):
        files = deepcopy(self.files)
        files["app/core/main.py"]["mode"] = "100755"
        self.assertNotEqual(self.fp(), self.fp(files))

    def test_file_removal(self):
        files = deepcopy(self.files)
        del files["app/core/main.py"]
        self.assertNotEqual(self.fp(), self.fp(files))

    def test_file_addition(self):
        files = deepcopy(self.files)
        files["app/core/new.py"] = {
            "mode": "100644",
            "sha256": "e" * 64,
        }
        self.assertNotEqual(self.fp(), self.fp(files))

    def test_parent_change(self):
        self.assertNotEqual(
            self.fp(),
            self.fp(parent="sha256:" + "f" * 64),
        )

    def test_build_parameter_change(self):
        self.assertNotEqual(
            self.fp(),
            self.fp(params={"BUILD_MODE": "offline"}),
        )

    def test_unpinned_parent_refused(self):
        with self.assertRaises(ValueError):
            self.fp(parent="python:latest")

    def test_empty_context_refused(self):
        with self.assertRaises(ValueError):
            self.fp(files={})

    def test_unknown_component_refused(self):
        with self.assertRaises(ValueError):
            fingerprint(
                "unknown", self.files, self.parent, {}
            )

    def test_role_isolation(self):
        self.assertNotEqual(
            self.fp(),
            fingerprint(
                "worker", self.files, self.parent, {}
            ),
        )


if __name__ == "__main__":
    unittest.main()
