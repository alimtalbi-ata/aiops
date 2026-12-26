import base64
import hashlib
import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from storage_play import play, COMPOSE, PlayInterrupted

RUN="RUN-1234567890ABCDEF"
INSTANCE="11111111-2222-3333-4444-555555555555"


def response(row, phase, rev):
    profile, scenario = row
    return {"run_id":RUN,"profile":profile,"scenario":scenario,
            "phase":phase,"revision":rev,"simulator_instance":INSTANCE,
            "simulated":True,"physical_io_verified":False,"production_authorized":False}


def draft(row, rev, phase="BASELINE"):
    packet=response(row,"unused",rev)
    packet.update(api_version="aiops-storage-mock/v1",resource="bundle",vendor_api_compatible=False)
    raw=json.dumps(packet).encode()
    digest=hashlib.sha256(raw).hexdigest()
    identity={"sim_run_id":RUN,"simulator_instance":INSTANCE,"revision":rev,"profile":row[0]}
    healthy=phase in ("BASELINE","RESTORED")
    signals={"active_paths":2 if healthy else 1,"quota_free_bytes":100 if healthy else 0,
             "target_within_rpo":healthy,"replication_link_up":phase!="DEGRADED"}
    return {"result":"STORAGE_EVIDENCE_DRAFT_ONLY",
            **{k:False for k in ("submitted","core_written","evidence_written","action_authorized","physical_io_verified","production_authorized")},
            "evidence_request":{"source":"aiops-storage-sim-lab/v1","external_id":f"{RUN}:{INSTANCE}:{rev}",
                "payload":{**identity,"schema":"aiops-storage-evidence-draft/v1","signals":signals,"scenario":row[1],"input_sha256":digest,"source_packet_base64":base64.b64encode(raw).decode()},
                "provenance":{**identity,"source_contract":"aiops-storage-mock/v1","synthetic":True,"scope":"LAB","input_sha256":digest}}}


def mock_runner(row, phases):
    items=[]
    for rev,phase in enumerate(phases,1):
        for doc in (response(row,phase,rev),draft(row,rev,phase)):
            items.append(SimpleNamespace(stdout=json.dumps(doc)))
    return Mock(side_effect=items)


class StoragePlayTests(unittest.TestCase):
    def test_ontap_path_loss_single_run(self):
        row=("ontap","path-loss")
        phases=["BASELINE","DEGRADED","RESTORED"]
        runner=mock_runner(row,phases)
        report=play("storage.block.ontap.path-loss",runner=runner,run_id=RUN)
        self.assertEqual([x["phase"] for x in report["phases"]],phases)
        self.assertEqual(runner.call_count,6)
        for i,call in enumerate(runner.call_args_list):
            args=call.args[0]
            self.assertEqual(args[:len(COMPOSE)],COMPOSE)
            if i%2==0:
                self.assertEqual(args[len(COMPOSE):len(COMPOSE)+6],
                                 ["exec","-T","san-sim","node","--input-type=module","-"])
                self.assertIn("process.argv.slice(2)", call.kwargs["input"])
                self.assertNotIn(call.kwargs["input"], args)
                self.assertEqual(args[-2:],list(row))
            else:
                self.assertEqual(args[-6:],["storage-observer",row[0],RUN,INSTANCE,str(i//2+1),"--prepare-evidence"])
                self.assertEqual(args[len(COMPOSE):-6], ["--profile", "collect", "run", "--rm", "--no-deps", "-T", "--pull", "never"])
                self.assertNotIn("--build", args)
                self.assertNotIn("--no-build", args)
            self.assertNotIn("--volumes",args)
        self.assertFalse(report["canonical_incident_admitted"])
        self.assertFalse(report["enterprise_ingested"])

    def test_legacy_quota_alias_and_stop_at_fault(self):
        row=("ontap-nas","quota-exhaustion")
        runner=mock_runner(row,["BASELINE","DEGRADED"])
        report=play("storage.nas.ontap-nas.quota-saturated",stop_at_fault=True,runner=runner,run_id=RUN)
        self.assertEqual(report["simulator_scenario"],"quota-exhaustion")
        self.assertEqual(report["final_phase"],"DEGRADED")
        self.assertEqual(runner.call_count,4)

    def test_replication_waits_for_explicit_convergence(self):
        row=("powermax","replication-link")
        runner=mock_runner(row,["BASELINE","DEGRADED","CATCHING_UP","RESTORED"])
        report=play("storage.block.powermax.replication-link",runner=runner,run_id=RUN)
        self.assertEqual([p["phase"] for p in report["phases"]],["BASELINE","DEGRADED","CATCHING_UP","RESTORED"])
        self.assertEqual(runner.call_count,8)

    def test_foreign_revision_and_hash_mismatch_stop_before_fault(self):
        row=("ontap","path-loss")
        for field in ("revision","input_sha256"):
            forged=draft(row,1)
            forged["evidence_request"]["payload"][field]=2 if field=="revision" else "0"*64
            runner=Mock(side_effect=[SimpleNamespace(stdout=json.dumps(response(row,"BASELINE",1))),SimpleNamespace(stdout=json.dumps(forged))])
            with self.assertRaisesRegex(RuntimeError,RUN):
                play("storage.block.ontap.path-loss",runner=runner,run_id=RUN)
            self.assertEqual(runner.call_count,2)

    def test_oversized_observer_packet_stops_before_fault(self):
        row = ("ontap", "path-loss")
        forged = draft(row, 1)
        forged["evidence_request"]["payload"]["source_packet_base64"] = "A" * 87388
        runner = Mock(side_effect=[
            SimpleNamespace(stdout=json.dumps(response(row, "BASELINE", 1))),
            SimpleNamespace(stdout=json.dumps(forged))])
        with self.assertRaisesRegex(PlayInterrupted, RUN):
            play("storage.block.ontap.path-loss", runner=runner, run_id=RUN)
        self.assertEqual(runner.call_count, 2)

    def test_premature_recovery_stops_before_convergence(self):
        row=("powermax","replication-link")
        runner=mock_runner(row,["BASELINE","DEGRADED"])
        bad=draft(row,3,"CATCHING_UP")
        bad["evidence_request"]["payload"]["signals"]["target_within_rpo"]=True
        items=list(runner.side_effect)+[SimpleNamespace(stdout=json.dumps(response(row,"CATCHING_UP",3))),SimpleNamespace(stdout=json.dumps(bad))]
        runner=Mock(side_effect=items)
        with self.assertRaisesRegex(PlayInterrupted,RUN) as error:
            play("storage.block.powermax.replication-link",runner=runner,run_id=RUN)
        self.assertEqual(runner.call_count,6)
        self.assertFalse(error.exception.receipt["complete"])
        self.assertIsNone(error.exception.receipt["final_phase"])
        self.assertEqual(error.exception.receipt["last_observed_phase"],"DEGRADED")

    def test_ambiguous_controller_failure_not_retried(self):
        runner=Mock(side_effect=subprocess.TimeoutExpired("docker",60))
        with self.assertRaisesRegex(RuntimeError,RUN):
            play("storage.block.ontap.path-loss",runner=runner,run_id=RUN)
        runner.assert_called_once()

    def test_controller_failure_reports_safe_operation_and_exit(self):
        failure=subprocess.CalledProcessError(17, ["docker", "secret-argument"], stderr="private-token")
        runner=Mock(side_effect=failure)
        with self.assertRaises(PlayInterrupted) as error:
            play("storage.block.ontap.path-loss",runner=runner,run_id=RUN)
        self.assertIn("create: CalledProcessError(exit=17)",str(error.exception))
        self.assertNotIn("private-token",str(error.exception))
        self.assertNotIn("secret-argument",str(error.exception))
        self.assertEqual(error.exception.receipt["phases"],[])
        runner.assert_called_once()

    def test_controller_http_status_is_bounded_and_redacted(self):
        failure=subprocess.CalledProcessError(
            1, ["docker", "private-arg"],
            stderr="Error: controller rejected operation status=400\\nsecret=never-print")
        runner=Mock(side_effect=failure)
        with self.assertRaises(PlayInterrupted) as error:
            play("storage.block.ontap.path-loss",runner=runner,run_id=RUN)
        self.assertIn("create: CalledProcessError(exit=1)(http=400)",str(error.exception))
        self.assertNotIn("never-print",str(error.exception))
        self.assertNotIn("private-arg",str(error.exception))
        runner.assert_called_once()

    def test_unknown_scenario_before_commands(self):
        runner=Mock()
        with self.assertRaises(ValueError):
            play("storage.block.ontap.missing",runner=runner,run_id=RUN)
        runner.assert_not_called()


if __name__=="__main__":
    unittest.main()
