"""Synthetic pre-action binding and rejection tests."""
import copy
import unittest
from novashop_s3_preaction import prepare,scale_only_transition,identity
from novashop_lab import collect
class PreactionTests(unittest.TestCase):
    def fixture(self):
        a={"service_id":"a"*25,"service_version":1,"replicas":1,"image":"chrislusf/seaweedfs:4.54","volume":"novashop_s3data","spec_sha256":"a"*64}
        b=dict(a,replicas=0,service_version=2,spec_sha256="b"*64)
        sample=lambda name,value:collect(name,reader=lambda p,q,t:995 if q.startswith("min(timestamp(") else value,clock=lambda:1000)
        media=[{"key":"products/1/"+x,"status":503} for x in ("image.png","description.txt","demo.mp4")]
        return [a,b,sample("NOVASHOP_S3_DOWN",0),sample("NOVASHOP_POSTGRES_DOWN",1),media,dict(b)]
    def test_denies_action(self):
        out=prepare(*self.fixture(),now=1001)
        self.assertIs(out["action_authorized"],False)
        self.assertEqual(out["max_attempts"],0)
        self.assertEqual(out["operational_decision"],"DENY")
    def test_stale(self):
        with self.assertRaises(ValueError):prepare(*self.fixture(),now=1021)
    def test_changed_target(self):
        a=self.fixture();a[5]["service_version"]=3
        with self.assertRaises(ValueError):prepare(*a,now=1001)
    def test_recovered_or_foreign_dependency(self):
        for i,k,v in ((2,"triggered",False),(3,"value",0),(3,"resource","production"),(1,"volume","foreign")):
            a=self.fixture();a[i][k]=v
            with self.assertRaises(ValueError):prepare(*a,now=1001)
    def test_missing_media(self):
        a=self.fixture();a[4][0]["status"]=200
        with self.assertRaises(ValueError):prepare(*a,now=1001)
class SwarmTransitionTests(unittest.TestCase):
    def fixture(self):
        base={"ID":"a"*25,"Version":{"Index":1},"Spec":{"Name":"novashop_s3",
              "Labels":{"com.docker.stack.namespace":"novashop"},
              "Mode":{"Replicated":{"Replicas":1}},
              "TaskTemplate":{"ContainerSpec":{"Image":"chrislusf/seaweedfs:4.54",
                  "Mounts":[{"Type":"volume","Source":"novashop_s3data","Target":"/data"}],
                  "Args":["server"],"Env":["LAB=1"]},"Networks":[{"Target":"lab-net"}]}}}
        fault=copy.deepcopy(base)
        fault["Version"]["Index"]=2
        fault["Spec"]["Mode"]["Replicated"]["Replicas"]=0
        return base,fault
    def test_exact_scale(self):
        base,fault=self.fixture()
        original=copy.deepcopy(base)
        self.assertEqual(scale_only_transition(base,fault),identity(fault))
        self.assertEqual(base,original)
    def test_oci_exact_scale_and_pin(self):
        pin="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
        base,fault=self.fixture()
        for row in (base,fault):row["Spec"]["TaskTemplate"]["ContainerSpec"]["Image"]=pin
        self.assertEqual(scale_only_transition(base,fault,expected_oci_image=pin),identity(fault,expected_oci_image=pin))
        with self.assertRaises(ValueError):scale_only_transition(base,fault)
        with self.assertRaises(ValueError):scale_only_transition(base,fault,expected_oci_image=pin[:-1]+"b")
        fault["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"].append("OTHER=1")
        with self.assertRaises(ValueError):scale_only_transition(base,fault,expected_oci_image=pin)
    def test_foreign_spec_changes(self):
        mutations=[
            lambda s:s["TaskTemplate"]["ContainerSpec"]["Env"].append("OTHER=1"),
            lambda s:s["TaskTemplate"]["ContainerSpec"]["Args"].append("other"),
            lambda s:s["TaskTemplate"]["ContainerSpec"]["Mounts"].append({"Type":"bind","Source":"/tmp","Target":"/other"}),
            lambda s:s["TaskTemplate"]["Networks"][0].update(Target="other-net"),
            lambda s:s["Labels"].update(other="1"),
        ]
        for mutate in mutations:
            base,fault=self.fixture()
            mutate(fault["Spec"])
            with self.subTest(mutation=mutate),self.assertRaises(ValueError):
                scale_only_transition(base,fault)
    def test_version_and_service_identity(self):
        for key,value in (("ID","b"*25),("Version",{"Index":1})):
            base,fault=self.fixture()
            fault[key]=value
            with self.assertRaises(ValueError):scale_only_transition(base,fault)

if __name__=="__main__":unittest.main()
