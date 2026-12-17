from contextlib import ExitStack
from copy import deepcopy
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import novashop_s3_closure_acquire as m
from test_novashop_s3_closure_plan import PIN, fixture
from policy.lab_autonomy import digest


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.stack=stack
        run,original,policy,effect,history,physical=fixture()
        self.values=(original,policy,effect,history,physical)
        def local():raise AssertionError("fixture must not open storage")
        self.connect=local
        self.install=object.__new__(m.VerifiedOCIInstall); self.install._pin=PIN
        self.pub=object.__new__(m.EvidencePublisher); self.pub.owner=SimpleNamespace(expected_oci_image=PIN);self.pub.connect=local
        self.journal=object.__new__(m.NovaShopAdmissionJournal);self.journal._owner=self.pub.owner;self.journal._connect=local
        self.verify=object.__new__(m.VerifyJournal);self.verify.connect=local;self.verify._expected_oci_image=PIN
        self.worker={"container_id":"a"*64,"worker_ip":"172.17.0.2","gateway":"172.17.0.1","network_id":"d"*64}
        self.provenance={"consumer_daemon_id":"receiver","producer_daemon_id":"producer","s3_reference":PIN,
                         "bom_sha256":"sha256:"+"b"*64,"production_authorized":False}
        self.tasks={k:{"replicas":count,"tasks":[{"container_id":str(i),"engine_image_id":"sha256:"+"a"*64}
                                               for i in range(count)]} for k,(_,count) in m.SERVICES.items()}
        self.args=dict(installation=self.install,publisher=self.pub,journal=self.journal,verify=self.verify,
                       worker=self.worker,admission_id=physical["admission_id"],run_id=run["run_id"])
        stack.enter_context(patch.dict(os.environ,{"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
                          "NOVASHOP_S3_EFFECT_LAB":"1","NOVASHOP_E34_COMPONENT_FIXTURE":"0","NOVASHOP_E34_RAG":"0",
                          "V3_NOVASHOP_OCI_S3_IMAGE":PIN,"V3_NOVASHOP_OCI_BOM_SHA256":self.provenance["bom_sha256"]}))
        stack.enter_context(patch.object(m.VerifiedOCIInstall,"provenance",side_effect=lambda:deepcopy(self.provenance)))
        stack.enter_context(patch.object(m.VerifiedOCIInstall,"check",return_value=effect["after_target"]))
        stack.enter_context(patch.object(m,"identity",side_effect=lambda target,**_:target))
        self.inventory=stack.enter_context(patch.object(m.VerifiedOCIInstall,"final_tasks",return_value=self.tasks))
        self.identity=stack.enter_context(patch.object(m,"worker_identity",return_value=self.worker))
        self.original=stack.enter_context(patch.object(m.EvidencePublisher,"read_exact",return_value=original))
        stack.enter_context(patch.object(m.NovaShopAdmissionJournal,"read",return_value=policy))
        stack.enter_context(patch.object(m,"read_effect",return_value=effect))
        stack.enter_context(patch.object(m.VerifyJournal,"read",return_value=physical))
        self.history=stack.enter_context(patch.object(m,"read_temporal",return_value=history))

    def test_reads_same_provenance_no_effect(self):
        r=m.acquire_live(**self.args)
        self.assertEqual(r["effect_sha256"],digest(self.values[2]))
        self.assertFalse(r["core_write_performed"])
        self.assertFalse(r["action_authorized"])
        self.original.assert_called()
        self.assertEqual(self.original.call_count,2)
        self.history.assert_called_once_with(self.worker,self.args["run_id"])

    def test_runtime_replacement_after_receipts_fails(self):
        altered=deepcopy(self.tasks); altered["s3"]["tasks"][0]["container_id"]="replacement"
        self.inventory.side_effect=[self.tasks,altered]
        with self.assertRaises(ValueError): m.acquire_live(**self.args)

    def test_wrong_temporal_run_fails(self):
        foreign=deepcopy(self.values[3]);foreign["workflow_id"]="RUN-AAAAAAAAAAAAAAAA"
        self.history.return_value=foreign
        with self.assertRaises(ValueError): m.acquire_live(**self.args)

    def test_wrong_journal_identity_and_fixture_switch_refused(self):
        self.verify.connect=lambda: None
        with self.assertRaises(ValueError): m.acquire_live(**self.args)
        with patch.dict(os.environ,{"NOVASHOP_E34_COMPONENT_FIXTURE":"1"}), self.assertRaises(ValueError):
            m.acquire_live(**self.args)
        self.original.assert_not_called()

    def test_internal_readers_reject_changed_receipt_and_report_drift(self):
        acquired=m._acquire_live(**self.args)
        self.assertEqual(acquired.confirm_runtime(),acquired.report["runtime_sha256"])
        self.assertEqual(acquired.read_owner(),self.values)
        returned=acquired.read_owner()
        returned[0]["run"]["status"]="RESOLVED"
        self.assertEqual(acquired.read_owner(),self.values)
        foreign=deepcopy(self.values[0])
        foreign["run"]["status"]="RESOLVED"
        self.original.return_value=foreign
        with self.assertRaises(ValueError):
            acquired.read_owner()
