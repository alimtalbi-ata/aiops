from copy import deepcopy
import unittest
from storage_signed_internal_plan import PROJECT,ROLES,SERVICES,overlay,validate,validate_container,validate_members

def fixture():
    b={"name":PROJECT,"networks":{"backend":{"internal":True}},"services":{}}
    for r in SERVICES:
        b["services"][r]={"image":"signed-"+r,"environment":{},"networks":{"backend":None}}
    b["services"]["gamma"]["ports"]=[{"host_ip":"127.0.0.1","published":"18080","target":18080}]
    m=deepcopy(b);m["services"]["core"]["environment"].update(overlay()["services"]["core"]["environment"])
    return b,m
def container():
    return {"Config":{"Labels":{"com.docker.compose.project":PROJECT,"com.docker.compose.service":"core"}},
            "Image":"sha256:example","State":{"Running":True},
            "HostConfig":{"Privileged":False,"PortBindings":{}},
            "NetworkSettings":{"Networks":{PROJECT+"_backend":{}},"Ports":{"810/tcp":None}}}
class Tests(unittest.TestCase):
    def test_exact(self):
        b,m=fixture();self.assertEqual(validate(b,m)["host_ports_added"],0)
        validate_container(container(),"core","sha256:example",PROJECT+"_backend")
    def test_render_mutations(self):
        b,m=fixture()
        for change in (lambda x:x["services"]["core"].update(ports=["127.0.0.1:18141:810"]),
                       lambda x:x["services"]["core"]["networks"].update(edge={}),
                       lambda x:x["services"]["evidence"].update(image="foreign"),
                       lambda x:x["networks"]["backend"].update(internal=False),
                       lambda x:x["services"]["core"]["environment"].update(AIOPS_V3_STORAGE_READBACK="0")):
            bad=deepcopy(m);change(bad)
            with self.assertRaises(ValueError):validate(b,bad)
    def test_inspect_mutations(self):
        for change in (lambda x:x["HostConfig"].update(PortBindings={"810/tcp":[{}]}),
                       lambda x:x["NetworkSettings"]["Ports"].update({"810/tcp":[{}]}),
                       lambda x:x["NetworkSettings"]["Networks"].update(edge={}),
                       lambda x:x["State"].update(Running=False),
                       lambda x:x.update(Image="foreign")):
            row=container();change(row)
            with self.assertRaises(ValueError):validate_container(row,"core","sha256:example",PROJECT+"_backend")

    def test_exact_full_network_membership(self):
        ids={r:format(i+1,"064x") for i,r in enumerate(sorted(ROLES))}
        members=set(ids.values())
        validate_members(ids,members)
        for foreign in (set(list(members)[:-1]),members|{"f"*64},
                        {v[:12] for v in members}):
            with self.assertRaises(ValueError):validate_members(ids,foreign)
        with self.assertRaises(ValueError):validate_members({r:v[:12] for r,v in ids.items()},members)
        duplicates={r:"a"*64 for r in ROLES}
        with self.assertRaises(ValueError):validate_members(duplicates,{"a"*64})
