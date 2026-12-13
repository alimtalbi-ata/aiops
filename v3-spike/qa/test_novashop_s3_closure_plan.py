import copy
from datetime import datetime
import unittest

from novashop_s3_closure_plan import build_plan, prepare_plan
from novashop_s3_admission import ACTION, PROFILE, RESOURCE
from policy.lab_autonomy import digest

PIN="127.0.0.1:15080/aiops-v3/nova-s3@sha256:"+"a"*64
AID="LAB-"+"c"*32


def fixture():
    rid="RUN-0123456789ABCDEF"
    iid="INC-CI-INGEST-"+"a"*32
    run={"run_id":rid,"incident_id":iid,"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}
    canonical={**run,"version":1,"synthetic":True,"production_authorized":False}
    before={"service_id":"x"*25,"service_version":2,"image":PIN,"volume":"novashop_s3data","replicas":0,"spec_sha256":"b"*64}
    hash_fault="f"*64
    obs={"BASELINE":{"target":dict(before,replicas=1)}, "FAULT":{"target":before,"observation_sha256":hash_fault},
         "REFRESH":{"target":before,"observation_sha256":"d"*64}}
    evidence=[{"run_id":rid,"incident_id":iid,"observation_role":role,"evidence_id":f"EVD-{i:016X}",
               "payload_hash":digest({"run_id":rid,"incident_id":iid,"observation_role":role,"observation":row})}
              for i,(role,row) in enumerate(obs.items(),1)]
    original={"run":run,"evidence":evidence,"observations":obs}
    review_hash="e"*64
    binding={"review_id":"NSP-"+"a"*32,"run_id":rid,"incident_id":iid,"workflow_id":rid,
             "plan_sha256":digest([PROFILE,ACTION,before,review_hash]),"context_sha256":digest(evidence),
             "review_receipt_sha256":review_hash,"observation_sha256":hash_fault,"deadline_monotonic_ns":100,
             "lab_action":{"action":ACTION,"resource":RESOURCE,"target_id":before["service_id"]},
             "target":before,"rule":PROFILE,"profile":PROFILE,"max_attempts":1}
    flags={"production_authorized":False,"operational_decision":"DENY"}
    record={"classification":"LAB_POLICY_ADMISSION","admission_id":AID,"binding":binding,"ttl_seconds":60,
            "issued_at":"2026-01-01T10:00:00+00:00","executed_on_host":False,**flags}
    args={"admission_id":AID,"admission_sha256":digest(record),"plan_sha256":binding["plan_sha256"],"review_id":binding["review_id"]}
    consumed_at="2026-01-01T10:00:02+00:00"
    policy={"record":record,"admission_sha256":args["admission_sha256"],"consumed_at":consumed_at}
    used={"classification":"LAB_POLICY_ADMISSION_CONSUMED","admission_id":AID,"admission_sha256":args["admission_sha256"],
          "binding":binding,"consumed_at":consumed_at,"execution_status":"NOT_EXECUTED","executed_on_host":False,**flags}
    after=dict(before, service_version=3, replicas=1, spec_sha256="7"*64)
    done="2026-01-01T10:00:07+00:00"
    effect={**args,"classification":"NOVASHOP_S3_PRIVATE_EFFECT_RECEIPT","status":"SERVICE_UPDATE_ACCEPTED","binding":binding,
            "policy_readback_sha256":digest(used),"after_target":after,"consumed_at":consumed_at,"completed_at":done,
            "worker_action_verified":False,"physical_recovery_verified":False,"learn_eligible":False,**flags}
    ids=("workflow_execution_started","activity_task_scheduled","activity_task_started","activity_task_completed","workflow_execution_completed")
    history={"classification":"NOVASHOP_TEMPORAL_SERVER_HISTORY","workflow_id":rid,"activity_attempt":1,"maximum_attempts":1,
             "history_event_count":11,"history_sha256":"8"*64,"event_ids":dict(zip(ids,(1,5,7,9,11))),"result":effect,"production_authorized":False}
    verify={"classification":"NOVASHOP_S3_PRIVATE_VERIFY","run_id":rid,"incident_id":iid,"admission_id":AID,
            "action_receipt_sha256":digest(effect),"history_sha256":history["history_sha256"],"original_evidence":evidence,
            "measurements":{"target":after,"observed_at_ns":int(datetime.fromisoformat(done).timestamp())*10**9+1000},
            "checks":dict.fromkeys(("s3_available","three_media_intact","witness_intact","order_replayed","catalog_available"),True),
            "status":"RECOVERED","operator_cleanup_performed":False,"causality_established":False,"learn_eligible":False,**flags}
    return canonical,original,policy,effect,history,verify


class ClosurePlanTest(unittest.TestCase):
    def run_plan(self, *args):
        return build_plan(*args, expected_oci_image=PIN)

    def test_terminal_state_is_derived_not_inferred_from_execution(self):
        args=fixture()
        r=self.run_plan(*args)
        self.assertEqual(r["proposed_transitions"],["RUNNING","RESOLVED"])
        self.assertFalse(r["core_write_performed"])
        self.assertFalse(r["action_authorized"])
        self.assertEqual(r,self.run_plan(*args))
        args[-1]["checks"]["order_replayed"]=False
        with self.assertRaises(ValueError):self.run_plan(*args)
        args[-1]["status"]="NOT_RECOVERED"
        failed=self.run_plan(*args)
        self.assertEqual(failed["proposed_transitions"],["RUNNING","BLOCKED"])
        self.assertNotEqual(failed["idempotency_key"],r["idempotency_key"])

    def test_reject_foreign_mutated_or_unqualified_receipts(self):
        negatives=[
            lambda a:a[0].update(mode="LIVE"),
            lambda a:a[0].update(status="RESOLVED"),
            lambda a:a[0].update(version=True),
            lambda a:a[1]["evidence"][0].update(payload_hash="0"*64),
            lambda a:a[2].update(consumed_at=None),
            lambda a:a[3].update(policy_readback_sha256="0"*64),
            lambda a:a[4].update(activity_attempt=2),
            lambda a:a[4].update(workflow_id="RUN-FFFFFFFFFFFFFFFF"),
            lambda a:a[5].update(run_id="RUN-FFFFFFFFFFFFFFFF"),
            lambda a:a[5].update(operator_cleanup_performed=True),
            lambda a:a[5]["measurements"].update(observed_at_ns=0),
            lambda a:a[5]["checks"].update(witness_intact=1),
        ]
        for change in negatives:
            args=fixture()
            change(args)
            with self.subTest(mutation=negatives.index(change)),self.assertRaises((ValueError,TypeError)):
                self.run_plan(*args)
        with self.assertRaises(ValueError):build_plan(*fixture(),expected_oci_image=PIN.replace("a"*64,"b"*64))

    def test_reject_race_on_second_read(self):
        args=fixture()
        it=iter([args[0],dict(args[0],version=2)])
        kw=dict(zip(("read_original","read_policy","read_effect","read_history","read_verify"),(lambda a=a:copy.deepcopy(a) for a in args[1:])))
        self.assertEqual(prepare_plan(read_core=lambda:args[0],expected_oci_image=PIN,**kw),self.run_plan(*args))
        with self.assertRaises(ValueError):
            prepare_plan(read_core=lambda:next(it),expected_oci_image=PIN,**kw)

class LockedReviewedPlanTest(unittest.TestCase):
    def test_divergent_reviewed_plan_rejects_before_any_write(self):
        # Reuse the qualified closure-plan fixture; isolate the new locked-plan
        # comparison without needing a new physical incident or Docker.
        from unittest.mock import Mock, patch
        from core import v3_novashop_s3_reconcile as tx
        canonical,original,policy,effect,history,verify=fixture()
        rid,iid=canonical["run_id"],canonical["incident_id"]
        plan=build_plan(canonical,original,policy,effect,history,verify,expected_oci_image=PIN)
        changed={**plan,"original_evidence_sha256":"0"*64}
        conn=Mock(autocommit=True)
        conn.transaction.return_value.__enter__=Mock()
        conn.transaction.return_value.__exit__=Mock(return_value=False)
        conn.execute.side_effect=[Mock(**{"fetchone.return_value":(iid,"DEMO","CI-INGEST","CREATED",1)}),
            Mock(**{"fetchone.return_value":("v3-synthetic-ingestion",True,iid.removeprefix("INC-"),
                    {"classification":"SYNTHETIC_INGESTION","batch_sha256":"a"*64})})]
        with patch.object(tx,"_locked_original",return_value=original) as locked, patch.object(tx,"_event") as event:
            with self.assertRaises(ValueError):
                tx._record_closure(conn,rid,1,read_owner=lambda:(policy,effect,history,verify),
                    expected_oci_image=PIN,installation_sha256="b"*64,
                    confirm_runtime=lambda:"b"*64,admit_database=lambda c:c is conn,
                    expected_plan=changed)
            locked.assert_called_once()
            event.assert_not_called()
            self.assertEqual(conn.execute.call_count,2)
            self.assertIn("FOR UPDATE",conn.execute.call_args_list[0].args[0])
            self.assertIn("FOR SHARE",conn.execute.call_args_list[1].args[0])
