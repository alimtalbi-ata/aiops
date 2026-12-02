import copy
import unittest
from capacity_profile_contract import validate,PROFILE,ROLES

def graph(root="/tmp/aiops-capacity-contract"):
    services={name:{"environment":{}} for name in ("postgres","core","twin","evidence","policy","temporal-postgres","temporal","worker","temporal-ui")}
    p,w=services["policy"],services["worker"]
    for service in (p,w):
        service.update(cap_drop=["ALL"],security_opt=["no-new-privileges:true"],networks={"backend":None})
        service["environment"].update(AIOPS_LAB_AUTONOMY_PROFILE=PROFILE,AIOPS_INTERNAL_TOKEN="f"*64)
    w["environment"]["AIOPS_V3_CAPACITY_TARGET"]="http://capacity-target:817"
    for role,value in zip(ROLES,"abcde"):
        key="V3_CAPACITY_"+role+"_TOKEN"
        (w if role=="ACTIVITY" else p)["environment"][key]=value*64
        if role=="READBACK":w["environment"][key]=value*64
    p["volumes"]=[{"type":"bind","source":root+"/policy-capacity","target":"/var/lib/aiops-lab-policy"}]
    return {"services":services,"networks":{"backend":{"internal":True}}}

class ContractTest(unittest.TestCase):
    def test_exact_profile(self):
        self.assertEqual(validate(graph(),"/tmp/aiops-capacity-contract")["result"],"PASS")

    def test_explicit_oci_profile_is_not_source_profile(self):
        g=graph()
        g["services"]["gamma"]=g["services"].pop("temporal-ui")
        self.assertEqual(validate(g,"/tmp/aiops-capacity-contract",oci=True)["classification"],"OCI_CAPACITY_PROFILE_CONTRACT")
        with self.assertRaises(ValueError):validate(g,"/tmp/aiops-capacity-contract")
        g["services"]["gamma"]["environment"]["V3_CAPACITY_ISSUER_TOKEN"]="a"*64
        with self.assertRaises(ValueError):validate(g,"/tmp/aiops-capacity-contract",oci=True)
        with self.assertRaises(ValueError):validate(graph(),"/tmp/aiops-capacity-contract",oci=True)

    def test_reject_unsafe_mutations(self):
        for mutation in (
            lambda g:g["services"]["worker"].update(ports=[{"published":"815"}]),
            lambda g:g["services"]["worker"]["environment"].update(AIOPS_V3_CAPACITY_TARGET="http://foreign:817"),
            lambda g:g["services"]["worker"]["environment"].update(V3_CAPACITY_ISSUER_TOKEN="a"*64),
            lambda g:g["services"]["worker"]["environment"].update(V3_CAPACITY_ACTIVITY_TOKEN="a"*64),
            lambda g:g["services"]["worker"]["environment"].update(V3_CAPACITY_READBACK_TOKEN="a"*64),
            lambda g:g["services"]["policy"]["volumes"][0].update(source="/tmp/foreign"),
            lambda g:g["services"]["policy"].update(privileged=True),
            lambda g:g["networks"]["backend"].update(internal=False),
            lambda g:g["services"]["core"]["environment"].update(V3_CAPACITY_ISSUER_TOKEN="a"*64),
            lambda g:g["services"].update(foreign={}),
        ):
            with self.subTest(mutation=mutation):
                g=graph();mutation(g)
                with self.assertRaises(ValueError):validate(g,"/tmp/aiops-capacity-contract")

if __name__=="__main__":unittest.main()
