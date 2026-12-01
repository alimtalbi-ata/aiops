"""Offline boundary tests; actual product transport exercised by existing CI."""
import asyncio,unittest
from unittest.mock import patch
from capacity_product_transport import ROLES,deployment_roles,policy_readback,run_action,collect

def valid():
    return {"AIOPS_LAB_AUTONOMY_PROFILE":"CAPACITY_DISPOSABLE_LAB_V1",
            "AIOPS_INTERNAL_TOKEN":"f"*64,
            **{k:str(i+1)*64 for i,k in enumerate(ROLES)}}

class TransportTests(unittest.TestCase):
    def test_explicit_distinct_role_snapshot(self):
        env=valid();env["OTHER"]="private"
        roles=deployment_roles(env)
        self.assertNotIn("OTHER",roles)
        env[ROLES[0]]="a"*64
        self.assertEqual(roles[ROLES[0]],"1"*64)
    def test_invalid_configuration_prevents_http(self):
        for mutation in ("duplicate","internal","profile","missing"):
            with self.subTest(mutation=mutation),patch("capacity_product_transport.read_json") as http:
                env=valid()
                if mutation=="duplicate":env[ROLES[0]]=env[ROLES[1]]
                if mutation=="internal":env["AIOPS_INTERNAL_TOKEN"]=env[ROLES[0]]
                if mutation=="profile":env["AIOPS_LAB_AUTONOMY_PROFILE"]="LIVE"
                if mutation=="missing":del env[ROLES[0]]
                with self.assertRaises(ValueError):policy_readback("LAB-"+"a"*32,env=env)
                http.assert_not_called()
    def test_readback_fixed_route(self):
        env=valid();ident="LAB-"+"a"*32
        with patch("capacity_product_transport.read_json",return_value={"receipt":"fixture"}) as http:
            self.assertEqual(policy_readback(ident,env=env),{"receipt":"fixture"})
            http.assert_called_once_with("policy",813,"GET","/internal/capacity/admissions/"+ident,env["V3_CAPACITY_READBACK_TOKEN"])
            with self.assertRaises(ValueError):policy_readback("../issue",env=env)
            self.assertEqual(http.call_count,1)
    def test_readback_only_container_has_no_write_credentials(self):
        env={"AIOPS_INTERNAL_TOKEN":"f"*64,"V3_CAPACITY_READBACK_TOKEN":"4"*64}
        ident="LAB-"+"a"*32
        with patch("capacity_product_transport.read_json",return_value={"receipt":"fixture"}) as http:
            self.assertEqual(policy_readback(ident,env=env),{"receipt":"fixture"})
            http.assert_called_once_with("policy",813,"GET","/internal/capacity/admissions/"+ident,"4"*64)
            with self.assertRaises(ValueError):run_action(None,{},None,None,load_verified=None,env=env)
            self.assertEqual(http.call_count,1)
    def test_readback_rejects_bad_token_and_partial_write_roles(self):
        base={"AIOPS_INTERNAL_TOKEN":"f"*64,"V3_CAPACITY_READBACK_TOKEN":"4"*64}
        for extra in ({"V3_CAPACITY_READBACK_TOKEN":"f"*64},
                      {"V3_CAPACITY_READBACK_TOKEN":"bad"},
                      {"V3_CAPACITY_ISSUER_TOKEN":"1"*64},
                      {"AIOPS_LAB_AUTONOMY_PROFILE":"LIVE"}):
            with self.subTest(extra=tuple(extra)),patch("capacity_product_transport.read_json") as http:
                with self.assertRaises(ValueError):policy_readback("LAB-"+"a"*32,env={**base,**extra})
                http.assert_not_called()
    def test_no_proposal_reader_or_invalid_workflow(self):
        with patch("capacity_product_transport.read_json") as http:
            with self.assertRaises(ValueError):run_action(None,{},None,None,load_verified=None,env=valid())
            http.assert_not_called()
        with patch("capacity_product_transport.Client.connect") as conn:
            with self.assertRaises(ValueError):asyncio.run(collect("invalid",{}))
            conn.assert_not_called()

if __name__=="__main__":unittest.main()
