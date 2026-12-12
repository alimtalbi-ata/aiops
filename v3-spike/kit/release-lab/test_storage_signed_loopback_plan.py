from copy import deepcopy
import unittest
from storage_signed_loopback_plan import PROJECT,PORTS,SERVICES,overlay,validate

def port(host,target):
    return {"host_ip":"127.0.0.1","published":str(host),"target":target,"protocol":"tcp","mode":"ingress"}

def fixture():
    b={"name":PROJECT,"networks":{"backend":{"internal":True},"edge":{}},"services":{}}
    for r in SERVICES:
        b["services"][r]={"image":"127.0.0.1:15080/aiops-v3/"+r+"@sha256:"+"a"*64,"environment":{},"networks":{"backend":None}}
    b["services"]["gamma"]["ports"]=[port(18080,18080)]
    m=deepcopy(b)
    for r,(h,t) in PORTS.items():m["services"][r]["ports"]=[port(h,t)]
    m["services"]["core"]["environment"]["AIOPS_V3_STORAGE_READBACK"]="1"
    return b,m

class Tests(unittest.TestCase):
    def test_exact_delta(self):
        b,m=fixture()
        r=validate(b,m)
        self.assertEqual(r["unchanged_images"],9)
        self.assertFalse(r["runtime_exercised"])
        self.assertEqual(overlay()["services"]["twin"]["ports"],["127.0.0.1:18143:811"])
    def test_refuse_mutations(self):
        b,m=fixture()
        mutations=[
            lambda x:x["services"]["core"]["ports"][0].update(host_ip="0.0.0.0"),
            lambda x:x["services"]["evidence"]["ports"][0].update(target=810),
            lambda x:x["services"]["twin"]["ports"].append(port(18144,811)),
            lambda x:x["services"]["core"]["environment"].update(AIOPS_V3_STORAGE_READBACK="0"),
            lambda x:x["services"]["core"]["environment"].update(AIOPS_INTERNAL_TOKEN="changed"),
            lambda x:x["services"]["worker"].update(ports=[port(18145,815)]),
            lambda x:x["services"]["core"]["networks"].update(edge=None),
            lambda x:x["networks"]["backend"].update(internal=False),
            lambda x:x["services"]["gamma"].update(image="foreign"),
            lambda x:x["services"]["core"].update(privileged=True),
            lambda x:x["services"]["postgres"].update(volumes=["/var/run/docker.sock:/docker.sock"]),
            lambda x:x.update(name="another"),
        ]
        for change in mutations:
            bad=deepcopy(m);change(bad)
            with self.assertRaises(ValueError):validate(b,bad)
    def test_refuse_modified_base(self):
        b,m=fixture()
        b["services"]["core"]["ports"]=[port(18141,810)]
        with self.assertRaises(ValueError):validate(b,m)
