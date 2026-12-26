"""Offline fixture for the signed 24-role support gate."""
import json
from importlib import import_module
from pathlib import Path
import subprocess
import tempfile
import unittest

import distribution_manifest as signing
import oci_transport as transport

gate = import_module("verify-full-enterprise-support")
SOURCE = "a" * 40
DAEMON = "d" * 64
REGISTRY = "docker.io/library/registry@sha256:" + "f" * 64


def put(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True) + "\n")


def bom(classification, roles):
    rows = {}
    for role in roles:
        digest = transport.digest(role.encode())
        rows[role] = dict(reference="127.0.0.1:15080/aiops-v3/" + role + "@" + digest,
                          manifest_digest=digest, config_digest=digest, engine_image_id=digest,
                          os="linux", architecture="amd64")
    return dict(schema_version=1, classification=classification, source_sha=SOURCE,
                production_authorized=False, images=rows)


class SignedSupportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.verifier = self.root / "assembler.py"
        self.verifier.write_text("# synthetic fixture\n")
        self.statement = self.root / "manifest.json"
        self.signature = self.root / "manifest.sig"
        self.public = self.root / "public.der"
        self.private = self.root / "private.pem"
        self.openssl("genpkey", "-algorithm", "ED25519", "-out", self.private)
        self.openssl("pkey", "-in", self.private, "-pubout", "-outform", "DER", "-out", self.public)
        self.keysha = transport.digest(self.public.read_bytes())
        technical, business = self.bundle / "enterprise-console-bom.json", self.bundle / "business-addon-bom.json"
        put(technical, bom("DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM", transport.ENTERPRISE_CONSOLE_SERVICES))
        put(business, bom(transport.BUSINESS_PROFILE, transport.BUSINESS_SERVICES))
        self.full = transport.merge_full_enterprise(technical.read_bytes(), business.read_bytes())
        put(self.bundle / gate.BOM, self.full)
        put(self.bundle / "n8n-incident-to-run.json", {"nodes": []})
        for name, binding in gate.PROFILES.items():
            put(self.bundle / name, {"services": {s: dict(image=self.full["images"][r]["reference"],
                                                          platform="linux/amd64", pull_policy="never")
                                                   for s, r in binding.items()}})
        self.seal()

    def openssl(self, *args):
        subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True, timeout=15)

    def seal(self, classification=signing.FULL_ENTERPRISE_CLASSIFICATION):
        manifest = self.bundle / gate.SUPPORT
        put(manifest, dict(classification="V3_FULL_ENTERPRISE_BUNDLE_CONTENT", source_sha=SOURCE,
                           production_authorized=False,
                           files={k:v for k,v in gate.files(self.bundle).items() if k != gate.SUPPORT}))
        self.statement.unlink(missing_ok=True)
        self.signature.unlink(missing_ok=True)
        digest = lambda p: transport.digest(p.read_bytes())
        opaque = transport.digest(b"not exported")
        signing.create(self.statement, SOURCE, digest(self.bundle / gate.BOM), opaque, digest(manifest),
                       digest(self.verifier), opaque, REGISTRY, DAEMON, classification=classification)
        self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.private,
                     "-in", self.statement, "-out", self.signature)

    def check(self, keysha=None):
        return gate.validate(self.bundle, self.verifier, self.statement, self.signature, self.public,
                             keysha or self.keysha, SOURCE, DAEMON)

    def test_delta_signature_scope(self):
        import oci_delta_signature as delta
        pins = [SOURCE, DAEMON] + [transport.digest(bytes([i])) for i in range(5)]
        statement = self.root / "delta.json"
        signature = self.root / "delta.sig"
        delta.create(statement, *pins)
        self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", self.private,
                     "-in", statement, "-out", signature)
        result = delta.verify(statement, signature, self.public, self.keysha, *pins)
        self.assertEqual(result["result"], "PASS")
        self.assertFalse(result["production_authorized"])
        with self.assertRaises(ValueError):
            delta.verify(statement, signature, self.public, "sha256:" + "0"*64, *pins)
        for i in range(2, 7):
            changed = pins.copy()
            changed[i] = transport.digest(b"substitution")
            with self.assertRaises(ValueError):
                delta.verify(statement, signature, self.public, self.keysha, *changed)
        statement.write_bytes(statement.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            delta.verify(statement, signature, self.public, self.keysha, *pins)

    def test_exact_signed_support_only(self):
        result = self.check()
        self.assertEqual((result["images"], result["business_profiles"]), (24, 3))
        for flag in ("archive_verified", "sbom_verified", "cold_install_qualified", "production_authorized"):
            self.assertIs(result[flag], False)

    def test_wrong_trust_key(self):
        with self.assertRaisesRegex(ValueError, "untrusted public key"):
            self.check("sha256:" + "1" * 64)

    def test_old_signature_scope_rejected(self):
        self.seal(signing.ENTERPRISE_CONSOLE_CLASSIFICATION)
        with self.assertRaisesRegex(ValueError, "wrong source/scope"):
            self.check()

    def test_modified_support_file_rejected(self):
        (self.bundle / "n8n-incident-to-run.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "full support closure"):
            self.check()

    def test_wrong_role_rejected_even_with_valid_signature(self):
        path = self.bundle / "compose.glpi.yml"
        obj = json.loads(path.read_bytes())
        obj["services"]["db"]["image"] = self.full["images"]["glpi"]["reference"]
        put(path, obj)
        self.seal()
        with self.assertRaisesRegex(ValueError, "wrong service binding: glpi-db"):
            self.check()

    def test_wrong_full_inventory_rejected_even_with_valid_signature(self):
        self.full["images"]["n8n"]["engine_image_id"] = "sha256:" + "1" * 64
        put(self.bundle / gate.BOM, self.full)
        self.seal()
        with self.assertRaisesRegex(ValueError, "full BOM does not match components"):
            self.check()


class IncrementalAdmissionTest(unittest.TestCase):
    def test_admission_failure_prevents_restore(self):
        from unittest.mock import patch
        receiver = import_module("full-enterprise-cold-oci")
        with patch.object(receiver, "admit", side_effect=ValueError("untrusted")), \
             patch.object(receiver, "restore") as restore:
            with self.assertRaisesRegex(ValueError, "untrusted"):
                receiver.stage_admitted_incremental(None, None, None, source=SOURCE)
            restore.assert_not_called()

    def test_delta_admission_precedes_reconstruction(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import oci_delta_unpack
        receiver = import_module("full-enterprise-cold-oci")
        root = Path("/synthetic")
        args = SimpleNamespace(bom_sha=transport.digest(b"bom"),
                               key_sha=transport.digest(b"key"), producer_daemon=DAEMON)
        invoke = lambda: receiver.reconstruct_admitted_delta(
            root, args, root, args, root/"delta.tar", root/"out",
            root/"delta.json", root/"delta.sig", baseline_source=SOURCE,
            source=SOURCE, delta_archive_sha=transport.digest(b"archive"),
            delta_sha=transport.digest(b"delta"))
        with patch.object(receiver, "admit", side_effect=[({}, {}, {}, {}), ValueError("target untrusted")]), \
             patch.object(oci_delta_unpack, "reconstruct_signed") as reconstruct:
            with self.assertRaisesRegex(ValueError, "target untrusted"):
                invoke()
            reconstruct.assert_not_called()
        with patch.object(receiver, "admit", return_value=({"statement_sha256": transport.digest(b"statement")}, {}, {}, {})), \
             patch.object(transport, "verify"), \
             patch.object(oci_delta_unpack, "reconstruct_signed", return_value=dict(source_sha=SOURCE, images=24, activated=False)) as reconstruct:
            result = invoke()
            reconstruct.assert_called_once()
            self.assertTrue(result["baseline_admitted"])
            self.assertTrue(result["target_support_admitted"])
            self.assertTrue(result["sbom_verified"])
            self.assertFalse(result["production_authorized"])
            self.assertFalse(result["runtime_qualified"])

    def test_exact_manifest_closure(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        receiver = import_module("full-enterprise-cold-oci")
        full = bom(transport.FULL_ENTERPRISE_PROFILE, transport.FULL_ENTERPRISE_SERVICES)
        args = SimpleNamespace(bom_sha="sha256:" + "a"*64)
        receipt = dict(manifests={k:v["manifest_digest"] for k,v in full["images"].items()},
                       source_sha=SOURCE, activated=False)
        with patch.object(receiver, "admit", return_value=({}, {}, full, {})), \
             patch.object(receiver, "restore", return_value=receipt) as restore:
            result = receiver.stage_admitted_incremental(None, args, None, source=SOURCE)
            restore.assert_called_once_with(None, args.bom_sha, port=15080, incremental=True)
            self.assertTrue(result["signature_verified"])
            self.assertFalse(result["production_authorized"])
            self.assertFalse(result["runtime_qualified"])
            receipt["manifests"] = {}
            with self.assertRaisesRegex(ValueError, "manifest closure"):
                receiver.stage_admitted_incremental(None, args, None, source=SOURCE)


if __name__ == "__main__":
    unittest.main()
