"""Isolate the installed-owner identity fence; no Docker mutations or real signatures."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from novashop_oci_owner import VerifiedOCIInstall
from novashop_oci_candidate import SERVICES
from test_novashop_oci_candidate import NovaShopOCIContract
from test_novashop_s3_preaction import SwarmTransitionTests

RELEASE=Path(__file__).resolve().parents[1]/"kit/release-lab"
if str(RELEASE) not in sys.path:sys.path.insert(0,str(RELEASE))

class InstalledOwnerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);(self.root/"support").mkdir()
        self.bom=NovaShopOCIContract().fixture()
        self.pin=self.bom["images"]["nova-s3"]["reference"]
        self.engine=self.bom["images"]["nova-s3"]["engine_image_id"]
        self.daemon="c"*64;self.producer="d"*64;self.key="sha256:"+"e"*64
        self.files={"image-bom.json":"sha256:"+"f"*64}
        self.doc={"support_files":self.files,"archive_sha256":"sha256:"+"1"*64}
        self.receipt={"classification":"NOVASHOP_SIGNED_LAB_IMPORT","result":"PASS",
            "source_sha":"a"*40,"producer_daemon_id":self.producer,"consumer_daemon_id":self.daemon,
            "public_key_sha256":self.key,"archive_sha256":self.doc["archive_sha256"],
            "bom_sha256":self.files["image-bom.json"],"altered_signature_rejected":True,
            "fresh_target_references":True,"upstream_image_pull_performed":False,"production_authorized":False,
            "restore":{"result":"PASS","manifests":{k:r["manifest_digest"] for k,r in self.bom["images"].items()}}}
        (self.root/"support/image-bom.json").write_text(json.dumps(self.bom))
        self.write_receipt()
        self.base,_=SwarmTransitionTests().fixture()
        self.base["Spec"]["TaskTemplate"]["ContainerSpec"]["Image"]=self.pin
        self.rows={"novashop_s3":deepcopy(self.base)}
        for name,(alias,n) in SERVICES.items():
            if name=="s3":continue
            self.rows["novashop_"+name]={"Spec":{"Mode":{"Replicated":{"Replicas":n}},
                 "TaskTemplate":{"ContainerSpec":{"Image":self.bom["images"][alias]["reference"]}}}}
        self.tasks={name:{"replicas":n,"reference":self.bom["images"][alias]["reference"],"tasks":[{} for _ in range(n)]} for name,(alias,n) in SERVICES.items()}
        stack=ExitStack();self.addCleanup(stack.close)
        self.auth=stack.enter_context(patch("novashop_signed_distribution.authenticate",return_value=deepcopy(self.doc)))
        stack.enter_context(patch("novashop_signed_distribution.support_hashes",return_value=deepcopy(self.files)))
        stack.enter_context(patch("novashop_oci_owner.guard"))
        stack.enter_context(patch("novashop_oci_owner.docker",side_effect=self.docker))
        stack.enter_context(patch("novashop_oci_owner.service",side_effect=lambda n:deepcopy(self.rows[n])))
        self.snapshot=stack.enter_context(patch("novashop_oci_owner.task_snapshot",side_effect=lambda _:deepcopy(self.tasks)))
    def write_receipt(self):
        (self.root/"import-receipt.json").write_text(json.dumps(self.receipt))
    def docker(self,*args):
        if args==("info","--format","{{.ID}}"):return self.daemon
        if args==("info","--format","{{.Swarm.ControlAvailable}}"):return "true"
        if args==("node","ls","-q"):return "node"
        if args==("stack","services","novashop","--format","{{.Name}}"):return "\n".join(self.rows)
        if args==("image","inspect","--format","{{.Id}}",self.pin):return self.engine
        self.fail("unexpected Docker request "+repr(args))
    def owner(self):
        return VerifiedOCIInstall(self.root/"bundle",self.root,source="a"*40,producer=self.producer,key_sha=self.key)
    def fault(self):
        row=self.rows["novashop_s3"]
        row["Version"]["Index"]+=1
        row["Spec"]["Mode"]["Replicated"]["Replicas"]=0
    def test_exact_owner_and_nonrenewed_authentication(self):
        o=self.owner();self.assertEqual(o.pin,self.pin)
        self.assertEqual(o.provenance()["consumer_daemon_id"],self.daemon)
        self.fault();self.assertEqual(o.check(0)["ID"],self.base["ID"])
        self.rows["novashop_s3"]["Version"]["Index"]+=1
        self.rows["novashop_s3"]["Spec"]["Mode"]["Replicated"]["Replicas"]=1
        self.assertEqual(o.final_tasks(),self.tasks)
        self.auth.assert_called_once()
    def test_foreign_import_or_task_inventory(self):
        initial=deepcopy(self.receipt)
        for key,value in (("consumer_daemon_id",self.producer),("bom_sha256","sha256:"+"0"*64),
                          ("public_key_sha256","sha256:"+"0"*64),("altered_signature_rejected",False)):
            self.receipt=deepcopy(initial);self.receipt[key]=value;self.write_receipt()
            with self.subTest(key=key),self.assertRaises(ValueError):self.owner()
        self.receipt=initial;self.write_receipt()
        self.tasks["api"]["replicas"]=1;self.tasks["nginx"]["replicas"]=3
        with self.assertRaises(ValueError):self.owner()
    def test_live_substitutions_rejected(self):
        o=self.owner();self.fault()
        initial=deepcopy(self.rows)
        mutations=[lambda:self.rows["novashop_s3"]["Spec"]["TaskTemplate"]["ContainerSpec"].update(Image=self.pin[:-1]+"0"),
                   lambda:self.rows["novashop_s3"]["Spec"]["TaskTemplate"]["ContainerSpec"]["Env"].append("FOREIGN=1"),
                   lambda:self.rows["novashop_s3"].update(ID="z"*25),
                   lambda:self.rows["novashop_api"]["Spec"]["TaskTemplate"]["ContainerSpec"].update(Image="foreign"),
                   lambda:self.rows.pop("novashop_redis")]
        for mutate in mutations:
            self.rows=deepcopy(initial);mutate()
            with self.subTest(mutation=mutate),self.assertRaises(ValueError):o.check(0)
        self.rows=initial
        old=self.daemon;self.daemon=self.producer
        with self.assertRaises(ValueError):o.check(0)
        self.daemon=old;self.engine="sha256:"+"0"*64
        with self.assertRaises(ValueError):o.check(0)
if __name__=="__main__":unittest.main()
