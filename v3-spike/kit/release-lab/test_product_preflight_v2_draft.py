"""Structural contract fixtures only; not product or registry proof."""
import json
from pathlib import Path
import unittest

import product_preflight_v2_draft as p
from product_topology_compose import render


def raw(x):
    return json.dumps(x,sort_keys=True,separators=(",",":")).encode()


class Contract(unittest.TestCase):
    def setUp(self):
        self.source="a"*40
        self.bom=dict(classification=p.BOM_CLASS, source_sha=self.source, platform="linux/amd64",
                      capabilities=dict(p.CAPABILITIES), state_owners=dict(p.OWNERS),
                      schema_profile="base",runtime={},qualification={})
        for i,name in enumerate(sorted(p.RUNTIME|p.QUALIFICATION),1):
            manifest="sha256:"+f"{i:064x}"
            image={"reference":"fixture.invalid/"+name+"@"+manifest,"manifest_digest":manifest,
                   "config_digest":"sha256:"+f"{i+50:064x}"}
            self.bom["runtime" if name in p.RUNTIME else "qualification"][name]=image
        tpl=Path(p.__file__).with_name("compose.template.yml").read_bytes()
        self.compose=render(tpl,self.bom["runtime"]).encode()
        self.pin=p.sha(self.compose)
        rows=self.bom["runtime"]|self.bom["qualification"]
        self.prov=dict(classification=p.PROVENANCE_CLASS,source_sha=self.source,compose_sha256=self.pin,
                       records={k:dict(reference=v["reference"],config_digest=v["config_digest"],
                           source_ref="unit test",license="test-only",registry_receipt_sha256="sha256:"+"e"*64,
                           spdx_sha256="sha256:"+"f"*64) for k,v in rows.items()})

    def check(self,**changes):
        b=changes.get("bom",raw(self.bom))
        self.prov["bom_sha256"]=p.sha(b)
        return p.audit(b,raw(self.prov),changes.get("compose",self.compose),
                       changes.get("source",self.source),changes.get("pin",self.pin))

    def test_static_only_never_qualifies(self):
        got=self.check()
        self.assertEqual((got["runtime_count"],got["qualification_count"],got["product_bom"]),(9,2,"NOT_QUALIFIED"))
        self.assertTrue(all(got[k] is False for k in ("registry_verified","signature_verified","cold_install_verified","production_authorized")))

    def test_deny_legacy_lab_and_mismatched_pin(self):
        for old in ({"schema":1,"services":{}},{"classification":"V3_PINNED_LAB_INVENTORY_NOT_PRODUCT_BOM"}):
            with self.assertRaises(ValueError):
                self.check(bom=raw(old))
        with self.assertRaises(ValueError):
            self.check(source="b"*40)
        with self.assertRaises(ValueError):
            self.check(compose=self.compose+b" ")

    def test_deny_promoted_qa_and_separate_hitl(self):
        self.bom["runtime"]["e17-target"]=self.bom["qualification"].pop("e17-target")
        with self.assertRaises(ValueError):
            self.check()
        self.bom["qualification"]["e17-target"]=self.bom["runtime"].pop("e17-target")
        self.bom["capabilities"]["hitl"]="hitl"
        with self.assertRaises(ValueError):
            self.check()

    def test_deny_unbounded_provenance(self):
        self.prov["records"]["worker"]["registry_receipt_sha256"]="trust me"
        with self.assertRaises(ValueError):
            self.check()

    def test_deny_public_compose_even_if_consistent_digests(self):
        self.compose=self.compose.replace(b"127.0.0.1:18080:18080",b"0.0.0.0:18080:18080")
        self.pin=self.prov["compose_sha256"]=p.sha(self.compose)
        with self.assertRaises(ValueError):
            self.check()

    def test_deny_duplicate_keys_even_with_correct_hash(self):
        b=raw(self.bom)
        with self.assertRaises(ValueError):
            self.check(bom=b'{"source_sha":"'+self.source.encode()+b'",'+b[1:])
