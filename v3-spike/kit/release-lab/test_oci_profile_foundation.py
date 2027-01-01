"""Synthetic profile contract tests; no registry or runtime access."""
import json
import unittest
import oci_transport as transport


class ProfileFoundationTests(unittest.TestCase):
    def fixture(self, profile, roles):
        d = 'sha256:' + 'a' * 64
        return dict(schema_version=1, classification=profile,
                    source_sha='b' * 40, production_authorized=False,
                    images={role: dict(manifest_digest=d, config_digest=d,
                                       engine_image_id=d, os='linux', architecture='amd64',
                                       reference='127.0.0.1:15080/aiops-v3/' + role + '@' + d)
                            for role in roles})

    def test_exact_profiles(self):
        counts = {'DISPOSABLE_POC_E17_IMAGE_BOM': 10,
                  'DISPOSABLE_POC_E17_CAPACITY_IMAGE_BOM': 11,
                  'DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM': 13,
                  'DISPOSABLE_POC_CONSOLE_IMAGE_BOM': 13,
                  'DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM': 17,
                  'DISPOSABLE_POC_BUSINESS_ADDON_IMAGE_BOM': 7,
                  'DISPOSABLE_POC_FULL_ENTERPRISE_IMAGE_BOM': 24}
        for profile, count in counts.items():
            with self.subTest(profile=profile):
                roles = transport.PROFILES[profile]
                self.assertEqual(len(roles), count)
                bom = self.fixture(profile, roles)
                self.assertEqual(transport.read_bom(json.dumps(bom).encode()), bom)
                bom['images'].pop(next(iter(roles)))
                with self.assertRaises(ValueError):
                    transport.read_bom(json.dumps(bom).encode())

    def test_scope_and_authority(self):
        bom = self.fixture(transport.FULL_ENTERPRISE_PROFILE, transport.FULL_ENTERPRISE_SERVICES)
        with self.assertRaises(ValueError):
            transport.read_bom(json.dumps(bom).encode(), novashop=True)
        bom['production_authorized'] = True
        with self.assertRaises(ValueError):
            transport.read_bom(json.dumps(bom).encode())
        nova = self.fixture(transport.NOVASHOP_PROFILE, transport.NOVASHOP_SERVICES)
        self.assertEqual(transport.read_bom(json.dumps(nova).encode(), novashop=True), nova)
        with self.assertRaises(ValueError):
            transport.read_bom(json.dumps(nova).encode())


if __name__ == '__main__':
    unittest.main()
