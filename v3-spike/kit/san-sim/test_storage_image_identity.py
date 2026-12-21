import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock

import storage_image_identity as m


class StorageImageIdentityTests(unittest.TestCase):
    def fixture(self, root):
        signed, index, entries = {}, [], {}
        def blob(doc):
            raw = json.dumps(doc, sort_keys=True).encode()
            key = m.digest(raw)
            entries["blobs/" + key.replace(":", "/")] = raw
            return {"digest": key, "size": len(raw)}
        for tag in sorted(m.TAGS):
            layer = m.digest(tag.encode())
            config = blob({"os":"linux","architecture":"amd64","rootfs":{"diff_ids":[layer]}})
            manifest = blob({"mediaType":"application/vnd.oci.image.manifest.v1+json",
                             "config":config,"layers":[{"digest":layer}]})
            manifest["annotations"] = {"io.containerd.image.name":"docker.io/" + tag}
            index.append(manifest)
            signed[tag] = config["digest"]
        entries["index.json"] = json.dumps({"manifests":index}).encode()
        with tarfile.open(root/"images.tar", "w") as archive:
            for name, raw in entries.items():
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
        (root/"image-ids.txt").write_text("".join(f"{d} {t}\n" for t,d in signed.items()))
        return m.read_expected(root/"images.tar", root/"image-ids.txt")

    def engine(self, expected, *, foreign=False, wrong_layers=False, missing=False):
        def run(args, **kwargs):
            if args[2] == "ls":
                return subprocess.CompletedProcess(args, 0, stdout="" if missing else "\n".join(expected))
            tag = args[-1]
            record = expected[tag]
            row = {"Id": next(iter(record["ids"])) if not foreign else "sha256:" + "f"*64,
                   "RepoTags":[tag],"RootFS":{"Layers":record["layers"] if not wrong_layers else []},
                   "Os":record["platform"][0],"Architecture":record["platform"][1]}
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps([row]))
        return Mock(side_effect=run)

    def test_signed_metadata_and_both_engine_identities(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = self.fixture(Path(tmp))
            self.assertEqual(len(expected), 3)
            for identity in expected.values():
                self.assertEqual(len(identity["ids"]), 2)
            for order in (0, 1):
                selected = {t:{**v,"ids":[sorted(v["ids"])[order]]} for t,v in expected.items()}
                m.verify_engine(expected, allow_missing=False, runner=self.engine(selected))

    def test_foreign_id_or_layer_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = self.fixture(Path(tmp))
            for options in ({"foreign":True}, {"wrong_layers":True}):
                with self.subTest(options=options), self.assertRaisesRegex(ValueError,"Conflicting addon image"):
                    m.verify_engine(expected, allow_missing=True, runner=self.engine(expected, **options))

    def test_missing_before_load_allowed_without_inspect(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = self.fixture(Path(tmp))
            runner = self.engine(expected, missing=True)
            m.verify_engine(expected, allow_missing=True, runner=runner)
            runner.assert_called_once()

    def test_foreign_signed_identity_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            lines = (root/"image-ids.txt").read_text().splitlines()
            lines[0] = "sha256:" + "f"*64 + " " + lines[0].split()[1]
            (root/"image-ids.txt").write_text("\n".join(lines)+"\n")
            with self.assertRaisesRegex(ValueError,"signed image identity mismatch"):
                m.read_expected(root/"images.tar", root/"image-ids.txt")


if __name__ == "__main__":
    unittest.main()
