"""Only the newly combined E32/Novashop transport profile boundary."""
import json
import unittest
import oci_transport as transport
import oci_envelope as envelope

E = "DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM"
C = "DISPOSABLE_POC_CONSOLE_IMAGE_BOM"
E_C = "DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM"

def record(roles, classification, source="a"*40):
    ident="sha256:"+"1"*64
    return dict(schema_version=1, classification=classification, source_sha=source,
                production_authorized=False,
                images={role:dict(manifest_digest=ident, config_digest=ident, engine_image_id=ident,
                        reference="127.0.0.1:15080/aiops-v3/"+role+"@"+ident,
                        os="linux",architecture="amd64") for role in sorted(roles)})

def raw(obj):
    return json.dumps(obj,sort_keys=True).encode()

class CompositeScopeTests(unittest.TestCase):
    def setUp(self):
        self.enterprise = record(transport.ENTERPRISE_SERVICES,E)
        self.console = record(transport.CONSOLE_SERVICES,C)
        self.nova = record(transport.NOVASHOP_SERVICES,transport.NOVASHOP_PROFILE)

    def test_enterprise_union_loads_but_remains_lab(self):
        merged=transport.merge_enterprise_console(raw(self.enterprise),raw(self.console))
        self.assertEqual(transport.read_bom(raw(merged))["classification"],E_C)
        self.assertEqual(set(merged["images"]),transport.ENTERPRISE_CONSOLE_SERVICES)
        self.assertGreaterEqual(envelope.MAX_MEMBERS,len(merged["images"])*(256+2)+1)
        self.assertFalse(merged["production_authorized"])

    def test_novashop_stays_explicit_and_never_uses_enterprise_profile(self):
        self.assertEqual(transport.read_bom(raw(self.nova),novashop=True),self.nova)
        for doc,scope in ((self.nova,False),(self.enterprise,True),(self.nova,1)):
            with self.subTest(scope=scope),self.assertRaises(ValueError):
                transport.read_bom(raw(doc),novashop=scope)
        with self.assertRaises(ValueError):
            transport.merge_enterprise_console(raw(self.nova),raw(self.console))

    def test_no_silent_merge_of_shared_image_or_candidate(self):
        altered=self.console["images"]["core"]
        altered["config_digest"]="sha256:"+"2"*64
        with self.assertRaisesRegex(ValueError,"shared image identity mismatch"):
            transport.merge_enterprise_console(raw(self.enterprise),raw(self.console))
        self.console["source_sha"]="b"*40
        with self.assertRaisesRegex(ValueError,"different candidate sources"):
            transport.merge_enterprise_console(raw(self.enterprise),raw(self.console))
