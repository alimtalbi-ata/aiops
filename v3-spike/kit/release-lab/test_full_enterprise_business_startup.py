import importlib
from pathlib import Path
import unittest
m=importlib.import_module("full-enterprise-business-startup")
class StartupContract(unittest.TestCase):
    def fixture(self):
        images={role:{"reference":"127.0.0.1:15080/aiops-v3/"+role+"@sha256:"+"a"*64} for role in m.BUSINESS_SERVICES}
        roles=m.PROFILES["mattermost"]
        cfg={"services":{s:dict(image=images[r]["reference"],platform="linux/amd64",pull_policy="never") for s,r in roles.items()},"networks":{"backend":{"internal":True}}}
        return images,cfg
    def test_exact_profiles_and_foreign_configuration(self):
        images,cfg=self.fixture()
        m.validate_config("mattermost",cfg,images,Path("/bundle"),Path("/binding"))
        for field,value in (("image","foreign"),("privileged",True),("pull_policy","always"),("ports",[{"host_ip":"0.0.0.0","published":8065}]),("volumes",[{"type":"bind","source":"/foreign","target":"/binding","read_only":True}])):
            images,cfg=self.fixture()
            cfg["services"]["callback"][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                m.validate_config("mattermost",cfg,images,Path("/bundle"),Path("/binding"))

    def test_generated_technical_credentials_admitted(self):
        env=m.technical_credentials()
        m.validate_technical_credentials(env)
        self.assertEqual({k:len(v) for k,v in env.items()},
                         {"V3_DB_PASSWORD":48,"V3_LAB_TOKEN":64,"V3_GRAFANA_PASSWORD":64})
        for k in env:
            for bad in ("a"*47,"G"*len(env[k]),None):
                altered={**env,k:bad}
                with self.subTest(key=k),self.assertRaises(ValueError):
                    m.validate_technical_credentials(altered)
        with self.assertRaises(ValueError):
            m.validate_technical_credentials({**env,"V3_GRAFANA_PASSWORD":"a"*48})
