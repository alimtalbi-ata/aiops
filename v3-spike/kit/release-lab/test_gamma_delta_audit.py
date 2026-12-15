import copy
import json
import unittest
from unittest.mock import patch
import gamma_delta_audit as audit
from oci_transport import digest, FULL_ENTERPRISE_SERVICES, FULL_ENTERPRISE_PROFILE


def image(role, n):
    d = "sha256:" + ("%064x" % n)
    return dict(reference="127.0.0.1:15080/aiops-v3/"+role+"@"+d,
                manifest_digest=d, config_digest=d, engine_image_id=d,
                os="linux", architecture="amd64")


def raw(obj):
    return json.dumps(obj, sort_keys=True).encode()


class Delta(unittest.TestCase):
    def setUp(self):
        self.old = dict(schema_version=1, classification=FULL_ENTERPRISE_PROFILE,
                        source_sha="b35854e1bca2193b76a65e4ad06cbcb92ab09750",
                        production_authorized=False,
                        images={k:image(k,i+1) for i,k in enumerate(sorted(FULL_ENTERPRISE_SERVICES))})
        self.new = copy.deepcopy(self.old)
        self.new["source_sha"]="a"*40
        self.new["images"]["gamma"]=image("gamma",99)

    def check(self, **kw):
        a,b=raw(self.old),raw(self.new)
        params=dict(old_sha=digest(a),new_sha=digest(b),expected_source="a"*40)
        params.update(kw)
        with patch.object(audit,"BASELINE_BOM",digest(a)):
            return audit.audit(a,b,**params)

    def test_exact_delta(self):
        r=self.check()
        self.assertEqual(len(r["unchanged_roles"]),23)
        self.assertEqual(r["changed_roles"],["gamma"])
        self.assertFalse(r["distribution_authorized"])

    def test_second_changed_image(self):
        self.new["images"]["core"]=image("core",100)
        with self.assertRaisesRegex(ValueError,"not GAMMA-only"): self.check()

    def test_no_delta(self):
        self.new["images"]["gamma"]=self.old["images"]["gamma"]
        with self.assertRaisesRegex(ValueError,"not GAMMA-only"): self.check()

    def test_foreign_baseline(self):
        with self.assertRaisesRegex(ValueError,"foreign baseline BOM"):
            self.check(old_sha="sha256:"+"0"*64)

    def test_bad_successor_digest(self):
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            self.check(new_sha="sha256:"+"0"*64)

    def test_foreign_source(self):
        with self.assertRaisesRegex(ValueError,"foreign successor source"):
            self.check(expected_source="b"*40)

    def test_production_denied(self):
        self.new["production_authorized"]=True
        with self.assertRaises(ValueError): self.check()

    def test_missing_role(self):
        del self.new["images"]["core"]
        with self.assertRaises(ValueError): self.check()


if __name__=="__main__":
    unittest.main()
