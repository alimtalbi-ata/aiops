import copy,json,unittest
from pathlib import Path
import yaml
from verify_product_topology_candidate import validate,read_template
ROOT=Path(__file__).resolve().parents[1]

class ProductTopologyCandidateTests(unittest.TestCase):
    def setUp(self):
        self.contract=json.loads((ROOT/"product/topology-v2.candidate.json").read_text())
        self.raw=(ROOT/"kit/release-lab/compose.template.yml").read_text()
        self.template=read_template(self.raw)
    def test_actual_lab_template(self):
        r=validate(self.contract,self.template)
        self.assertEqual(len(r["services"]),9)
        self.assertEqual(r["hitl_owner"],"gamma")
        self.assertEqual(r["product_bom"],"NOT_QUALIFIED")
        self.assertFalse(r["release_authorized"])
    def test_reject_missing_duplicate_or_unknown_image_markers(self):
        for name in ("@IMAGE_fake@","@IMAGE_gamma@","registry.invalid/core:latest"):
            with self.subTest(name=name),self.assertRaises(ValueError):
                read_template(self.raw.replace("@IMAGE_core@",name))
    def test_authority_and_migration_gates(self):
        for key,value in (("production_authorized",True),("release_authorized",True),
                          ("legacy_contract","REMOVED"),("required_release_evidence",[])):
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate({**self.contract,key:value},self.template)
        c=copy.deepcopy(self.contract);c["bootstrap"]["upgrade_migration_qualified"]=True
        with self.assertRaises(ValueError):validate(c,self.template)
    def test_no_fake_hitl_owner(self):
        c=copy.deepcopy(self.contract);c["capabilities"]["hitl"]["owner"]="hitl"
        with self.assertRaises(ValueError):validate(c,self.template)
        t=copy.deepcopy(self.template);t["services"]["hitl"]=t["services"]["gamma"]
        with self.assertRaises(ValueError):validate(self.contract,t)
    def test_no_host_mount_or_port_or_privilege(self):
        for key,value in (("volumes",["/var/run/docker.sock:/var/run/docker.sock"]),
                          ("ports",["0.0.0.0:18080:18080"]),("privileged",True),("network_mode","host")):
            t=copy.deepcopy(self.template);t["services"]["gamma"][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate(self.contract,t)
    def test_no_state_owner_or_dependency_drift(self):
        t=copy.deepcopy(self.template);t["services"]["postgres"]["volumes"].pop()
        with self.assertRaises(ValueError):validate(self.contract,t)
        t=copy.deepcopy(self.template);t["services"]["worker"]["depends_on"].pop("temporal")
        with self.assertRaises(ValueError):validate(self.contract,t)
if __name__=="__main__":unittest.main()
