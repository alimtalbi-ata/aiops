"""Offline receiver preflight using the effective shape of the stock template."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest

import e32_cache_receiver_overlay as overlay


class ReceiverOverlayTest(unittest.TestCase):
    def setUp(self):
        images={k:{"reference":"localhost/aiops-v3/"+k+"@sha256:"+"a"*64}
                for k in (*overlay.ROLES,"gamma","grafana","prometheus","alertmanager","temporal-ui",
                          "e17-target","capacity-client","enterprise-owner","enterprise-browser")}
        self.assertEqual(len(images),17)
        self.sha="b"*40
        self.raw=json.dumps(dict(images=images,source_sha=self.sha,production_authorized=False)).encode()
        self.cold=dict(classification="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER",result="PASS",
            source_sha=self.sha,producer_run=222,bom_sha256="sha256:"+sha256(self.raw).hexdigest(),
            production_authorized=False,product_build=False,product_source_checkout=False,business_campaign_executed=False)
        self.stock={"services":{k:{"image":images[k]["reference"],"networks":["backend"],"environment":{}}
                               for k in overlay.ROLES},
                    "volumes":{"postgres-data":{},"temporal-data":{}},"networks":{"backend":{"internal":True}}}
        self.stock["services"]["worker"]["environment"].update(
            AIOPS_V3_BOUNDARY="1",CORE_URL="http://core:810",TEMPORAL_ADDRESS="temporal:7233",
            AIOPS_INTERNAL_TOKEN=overlay.envrefs(overlay.LAB)[overlay.LAB])

    def plan(self, **kw):
        args=dict(receipt=self.cold,raw_bom=self.raw,compose=self.stock,source_sha=self.sha,producer_run=222)
        return overlay.plan(**(args|kw))

    def test_receipt_gate_and_only_private_overlay(self):
        result=self.plan()
        overrides=result["compose_overlay"]["services"]
        self.assertEqual(set(overrides),{"evidence","policy","worker"})
        self.assertTrue(all(not set(k)&{"ports","build","image","networks","cap_add","privileged"}
                            for k in overrides.values()))
        self.assertEqual(overrides["policy"]["volumes"],
                         [overlay.POLICY_VOLUME+":"+overlay.POLICY_STATE])
        self.assertEqual(result["private_state_init"]["mode"],"0700")
        self.assertFalse(result["runtime_qualified"])

    def test_only_required_role_references_are_distributed(self):
        p=self.plan()
        d=p["driver_environment"]
        o=p["owner_environment"]
        w=p["compose_overlay"]["services"]["worker"]["environment"]
        self.assertEqual(set(d)&{overlay.ISSUER,overlay.CONSUMER,overlay.OWNER_READ,overlay.ACTION,overlay.READ},
                         {overlay.ISSUER,overlay.READ})
        self.assertNotIn(overlay.ISSUER,o)
        self.assertNotIn(overlay.CONSUMER,o)
        self.assertNotIn(overlay.ISSUER,w)
        self.assertEqual(w[overlay.CONSUMER],overlay.envrefs(overlay.CONSUMER)[overlay.CONSUMER])

    def test_rejects_receipts_for_another_or_already_executed_candidate(self):
        for kwargs in ({"source_sha":overlay.READBACK_SOURCE},{"producer_run":221},
                       {"raw_bom":self.raw+b" "},{"receipt":self.cold|{"business_campaign_executed":True}},
                       {"receipt":self.cold|{"product_build":True}}):
            with self.subTest(kwargs=list(kwargs)),self.assertRaises(ValueError):
                self.plan(**kwargs)

    def test_rejects_unsafe_or_foreign_stock_even_with_matching_receipt(self):
        for patch in ({"image":"different:tag"},{"ports":["0.0.0.0:818:818"]},{"build":"."},
                      {"networks":["backend","edge"]},{"volumes":["/var/run/docker.sock:/x"]},
                      {"cap_add":["SYS_ADMIN"]},{"environment":{"AIOPS_V3_E32_CACHE_ADMISSION":"1"}}):
            stock=deepcopy(self.stock)
            stock["services"]["policy"].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                self.plan(compose=stock)
        stock=deepcopy(self.stock)
        stock["networks"]["backend"]["internal"]=False
        with self.assertRaises(ValueError):
            self.plan(compose=stock)
