"""Synthetic archive fixtures exercise reception only; never install images."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import verify_mixed_content as receiver
from oci_transport import FULL_ENTERPRISE_SERVICES, digest


def raw(d):
    return json.dumps(d,sort_keys=True).encode()


class Receiver(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.archive=self.root/"fixture.tar"
        layer=b"fixture layer"
        cfg=raw(dict(os="linux",architecture="amd64"))
        def desc(data,media):
            return dict(digest=digest(data),size=len(data),mediaType=media)
        manifest=raw(dict(schemaVersion=2,mediaType="application/vnd.oci.image.manifest.v1+json",
                          config=desc(cfg,"application/vnd.oci.image.config.v1+json"),
                          layers=[desc(layer,"application/vnd.oci.image.layer.v1.tar")]))
        self.blobs={"blobs/"+digest(x)[7:]:x for x in (layer,cfg,manifest)}
        self.proposal=raw(dict(classification="UNSIGNED_MIXED_PROVENANCE_LAB_INVENTORY",
                               production_authorized=False,distribution_authorized=False,successor_signed=False,
                               changed_roles=["gamma"],unchanged_roles=sorted(FULL_ENTERPRISE_SERVICES-{"gamma"}),
                               images={s:dict(manifest_digest=digest(manifest),config_digest=digest(cfg))
                                       for s in FULL_ENTERPRISE_SERVICES}))
        self.pin=digest(self.proposal)

    def pack(self, *, blobs=None, proposal=None, extra=(), reverse=False):
        items=sorted((self.blobs if blobs is None else blobs).items(),reverse=reverse)
        with tarfile.open(self.archive,"w",format=tarfile.USTAR_FORMAT) as t:
            for name,data in [("inventory-proposal.json",self.proposal if proposal is None else proposal),*items,*extra]:
                n=tarfile.TarInfo(name); n.size=len(data); n.mode=0o600
                t.addfile(n,io.BytesIO(data))
        return digest(self.archive.read_bytes())

    def check(self, expected):
        with patch.object(receiver,"PROPOSAL",self.pin):
            return receiver.verify(self.archive,expected)

    def test_exact_graph(self):
        r=self.check(self.pack())
        self.assertEqual(r["images"],24)
        self.assertEqual(r["blobs"],3)
        self.assertTrue(r["full_content_verified"])
        self.assertFalse(r["distribution_authorized"])

    def test_wrong_archive_digest(self):
        self.pack()
        with self.assertRaisesRegex(ValueError,"archive digest mismatch"):
            self.check("sha256:"+"0"*64)

    def test_foreign_proposal(self):
        with self.assertRaisesRegex(ValueError,"foreign proposal"):
            self.check(self.pack(proposal=self.proposal+b" "))

    def test_tampered_blob(self):
        blobs=dict(self.blobs); k=next(iter(blobs)); blobs[k]=b"altered"
        with self.assertRaisesRegex(ValueError,"blob digest mismatch"):
            self.check(self.pack(blobs=blobs))

    def test_missing_blob(self):
        blobs=dict(self.blobs); blobs.pop(next(iter(blobs)))
        with self.assertRaisesRegex(ValueError,"missing referenced blob"):
            self.check(self.pack(blobs=blobs))

    def test_extra_blob(self):
        blobs=dict(self.blobs); b=b"unreferenced"; blobs["blobs/"+digest(b)[7:]]=b
        with self.assertRaisesRegex(ValueError,"unreferenced blob"):
            self.check(self.pack(blobs=blobs))

    def test_duplicate_blob(self):
        with self.assertRaisesRegex(ValueError,"unexpected, duplicate or unordered"):
            self.check(self.pack(extra=[next(iter(self.blobs.items()))]))

    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,"unexpected, duplicate or unordered"):
            self.check(self.pack(extra=[("../escape",b"x")]))

    def test_wrong_order(self):
        with self.assertRaisesRegex(ValueError,"unexpected, duplicate or unordered"):
            self.check(self.pack(reverse=True))

    def test_duplicate_proposal(self):
        with self.assertRaisesRegex(ValueError,"unexpected, duplicate or unordered"):
            self.check(self.pack(extra=[("inventory-proposal.json",self.proposal)]))


if __name__=="__main__":
    unittest.main()
