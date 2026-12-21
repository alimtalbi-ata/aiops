"""Execute the real importer with a disposable layout and command stubs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("novashop_demo_import.sh").resolve()
ROLES = "nova-api nova-blackbox nova-grafana nova-nginx nova-postgres nova-prometheus nova-redis nova-s3".split()


class NovaShopImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.layout = self.root / "layout"
        self.layout.mkdir()
        (self.layout / "original-manifests").mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.trace = self.root / "trace"
        manifest = {"mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "config": {"digest": "sha256:" + "1"*64, "size": 1}, "layers": []}
        raw = json.dumps(manifest).encode()
        digest = hashlib.sha256(raw).hexdigest()
        self.images = []
        for role in ROLES:
            (self.layout / "original-manifests" / (role+".json")).write_bytes(raw)
            self.images.append({"role": role, "manifest_digest": "sha256:"+digest,
                                "native_manifest_digest": "sha256:"+digest,
                                "candidate_local_tag": "aiops-demo-lab/"+role+":"+digest})
        (self.root / "manifest").write_bytes(raw)
        (self.root / "config").write_text(json.dumps({"rootfs": {"diff_ids": []}, "config": {}}))
        (self.root / "engine").write_text(json.dumps([{"RootFS": {"Layers": []},
                    "Os": "linux", "Architecture": "amd64", "Config": {}}]))
        # Multiple roles deliberately share a manifest digest. Key stub loads
        # by complete tag, just as Docker tags are independent.
        self.stub("docker", '''#!/bin/bash
printf 'docker\\n' >> "$TRACE"
tag="${3##*/}"
[[ -f "$STUB_ROOT/loaded-$tag" ]] || exit 1
cat "$STUB_ROOT/engine"
''')
        self.stub("skopeo", '''#!/bin/bash
printf '%s\\n' "$*" >> "$TRACE"
case "$1 $2" in
  'inspect --raw') cat "$STUB_ROOT/manifest";;
  'inspect --config') cat "$STUB_ROOT/config";;
  *) tag="${!#}"; touch "$STUB_ROOT/loaded-${tag##*/}";;
esac
''')

    def stub(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o700)

    def invoke(self, images, host=None):
        (self.layout / "receipt.json").write_text(json.dumps({"images": images}))
        env = dict(os.environ, PATH=str(self.bin)+":"+os.environ["PATH"],
                   TRACE=str(self.trace), STUB_ROOT=str(self.root))
        env.pop("DOCKER_HOST", None)
        if host is not None:
            env["DOCKER_HOST"] = host
        return subprocess.run(["bash", str(SCRIPT), str(self.layout), str(self.root/"proof")],
                              env=env, capture_output=True, text=True)

    def reject(self, images):
        result = self.invoke(images)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.trace.exists())
        self.assertFalse((self.root/"proof/result.txt").exists())

    def test_empty(self):
        self.reject([])

    def test_incomplete(self):
        self.reject(self.images[:-1])

    def test_duplicate(self):
        self.reject(self.images[:-1]+[self.images[0]])

    def test_unbound_tag(self):
        self.images[-1]["candidate_local_tag"] = "aiops-demo-lab/"+ROLES[-1]+":"+"0"*64
        self.reject(self.images)

    def test_invalid_digest(self):
        self.images[-1]["native_manifest_digest"] = "sha256:wrong"
        self.reject(self.images)

    def test_complete_inventory_explicit_socket(self):
        host = "unix:///run/user/1001/docker.sock"
        result = self.invoke(self.images, host)
        self.assertEqual(result.returncode, 0, result.stderr)
        copies = [line for line in self.trace.read_text().splitlines() if line.startswith("copy ")]
        self.assertEqual(len(copies), 8)
        self.assertTrue(all(line.startswith("copy --dest-daemon-host "+host+" ") for line in copies))
        self.assertTrue((self.root/"proof/result.txt").exists())

    def test_complete_inventory_default_socket(self):
        result = self.invoke(self.images)
        self.assertEqual(result.returncode, 0, result.stderr)
        copies = [line for line in self.trace.read_text().splitlines() if line.startswith("copy ")]
        self.assertEqual(len(copies), 8)
        self.assertTrue(all(line.startswith("copy oci:") for line in copies))


if __name__ == "__main__":
    unittest.main()
