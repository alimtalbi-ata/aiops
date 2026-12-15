"""Test v4 scope using ephemeral LAB keys and synthetic successor content digests."""
import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
import distribution_manifest as v3
import mixed_provenance_manifest as v4


class MixedScope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.key = self.root / "key.pem"
        self.pub = self.root / "public.der"
        self.doc = self.root / "statement.json"
        self.sig = self.root / "statement.sig"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(self.key)],check=True)
        subprocess.run(["openssl","pkey","-in",str(self.key),"-pubout","-outform","DER","-out",str(self.pub)],check=True)
        self.anchor=v3.sha(self.pub.read_bytes())
        self.fields=dict(assembly_source_sha=v4.ASSEMBLY_SOURCE,baseline_source_sha=v4.BASELINE,
                         gamma_build_source_sha=v4.GAMMA,baseline_statement_sha256=v4.BASELINE_STATEMENT,
                         baseline_bom_sha256=v4.BASELINE_BOM,inventory_proposal_sha256=v4.PROPOSAL,
                         provenance_index_sha256=v4.PROVENANCE,gamma_identity_receipt_sha256=v4.IDENTITY,
                         gamma_spdx_artifact_sha256=v4.SPDX,
                         registry_reference=v4.REGISTRY,assembly_run=v4.ASSEMBLY_RUN,
                         assembly_job=v4.ASSEMBLY_JOB,assembly_receipt_sha256=v4.ASSEMBLY_RECEIPT,
                         archive_sha256=v4.ARCHIVE)
        self.fields.update({k:"sha256:"+str(i)*64 for i,k in enumerate(
            ("bom_sha256","support_manifest_sha256","support_verifier_sha256","sbom_index_sha256"),1)})

    def sign(self, raw):
        self.doc.write_bytes(raw)
        subprocess.run(["openssl","pkeyutl","-sign","-inkey",str(self.key),"-rawin",
                        "-in",str(self.doc),"-out",str(self.sig)],check=True)

    def verify(self, fields=None, anchor=None):
        return v4.verify(self.doc,self.sig,self.pub,anchor or self.anchor,fields or self.fields)

    def test_exact_scope_signature(self):
        self.sign(v3.canonical(v4.statement(self.fields)))
        r=self.verify()
        self.assertEqual(r["result"],"SIGNATURE_SCOPE_VERIFIED")
        for k in ("content_verified","provenance_verified","runtime_qualified","distribution_authorized","production_authorized"):
            self.assertIs(r[k],False)

    def test_foreign_provenance(self):
        for k in ("baseline_statement_sha256","inventory_proposal_sha256","provenance_index_sha256","gamma_spdx_artifact_sha256","gamma_identity_receipt_sha256"):
            with self.subTest(k=k):
                fields={**self.fields,k:"sha256:"+"0"*64}
                with self.assertRaisesRegex(ValueError,"foreign provenance"): v4.statement(fields)

    def test_foreign_source(self):
        with self.assertRaisesRegex(ValueError,"foreign provenance"): v4.statement({**self.fields,"gamma_build_source_sha":"0"*40})

    def test_relabel_baseline(self):
        with self.assertRaisesRegex(ValueError,"baseline BOM"): v4.statement({**self.fields,"bom_sha256":v4.BASELINE_BOM})

    def test_missing_and_extra(self):
        fields=copy.copy(self.fields); del fields["provenance_index_sha256"]
        with self.assertRaises(ValueError): v4.statement(fields)
        with self.assertRaises(ValueError): v4.statement({**self.fields,"production_authorized":True})

    def test_signature_tamper(self):
        self.sign(v3.canonical(v4.statement(self.fields)))
        self.doc.write_bytes(self.doc.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"invalid signature"): self.verify()

    def test_independent_expected_digest(self):
        self.sign(v3.canonical(v4.statement(self.fields)))
        with self.assertRaisesRegex(ValueError,"wrong mixed provenance scope"):
            self.verify({**self.fields,"support_manifest_sha256":"sha256:"+"f"*64})

    def test_wrong_trust_anchor(self):
        self.sign(v3.canonical(v4.statement(self.fields)))
        with self.assertRaisesRegex(ValueError,"untrusted public key"): self.verify(anchor="sha256:"+"0"*64)

    def test_v3_cannot_accept_v4(self):
        self.sign(v3.canonical(v4.statement(self.fields)))
        with self.assertRaises(ValueError):
            v3.verify(self.doc,self.sig,self.pub,self.anchor,self.fields["assembly_source_sha"],"c"*64,classification=v3.FULL_ENTERPRISE_CLASSIFICATION)

    def test_offline_execution_pinned(self):
        for k,value in (("assembly_run",1),("assembly_job",1),("assembly_run",True)):
            with self.subTest(k=k,value=value):
                with self.assertRaisesRegex(ValueError,"foreign offline assembly"):
                    v4.statement({**self.fields,k:value})
        for k,value in (("assembly_source_sha","0"*40),("assembly_receipt_sha256","sha256:"+"0"*64),("archive_sha256","sha256:"+"0"*64)):
            with self.subTest(k=k):
                with self.assertRaisesRegex(ValueError,"foreign provenance"):
                    v4.statement({**self.fields,k:value})
        self.assertNotIn("assembly_daemon_id",v4.statement(self.fields))

    def test_signed_noncanonical_rejected(self):
        self.sign(v3.canonical(v4.statement(self.fields))+b" ")
        with self.assertRaisesRegex(ValueError,"noncanonical"): self.verify()


if __name__=="__main__":
    unittest.main()
