import unittest
from copy import deepcopy
from unittest.mock import Mock
from lab_autonomy import evaluate_lab_admission,digest

R="AI-"+"a"*32
A="RUN-"+"A"*16
B="RUN-"+"B"*16
I="INC-CI-INGEST-"+"a"*32

def admission():
    p=dict(classification="SYNTHETIC_LAB_RESOLUTION_PROPOSAL",review_id=R,
        run_id=A,incident_id=I,decision_sha256="a"*64,review_receipt_sha256="b"*64,
        target_context_sha256="c"*64,state="PROPOSED",root_cause="UNKNOWN",
        causality_established=False,approval_required=True,action_authorized=False,
        production_authorized=False,operational_decision="DENY",max_attempts=1,
        lab_action=dict(action="RESET_LAB_HTTP_DELAY",resource="NODE-CI-ROOT",target_id="d"*32),
        observed_evidence=[dict(evidence_id="EVD-"+"A"*16,payload_hash="e"*64,run_id=A,incident_id=I),
            dict(evidence_id="EVD-"+"B"*16,payload_hash="f"*64,run_id=B,incident_id="INC-CI-INGEST-"+"b"*32)])
    return dict(classification="SYNTHETIC_LAB_POLICY_ADMISSION_INPUT",review_id=R,plan=p,
        plan_sha256=digest(p),decision="POLICY_REVIEW_REQUIRED",action_authorized=False,
        production_authorized=False,operational_decision="DENY")

class LabPolicyTest(unittest.TestCase):
    def evaluate(self,a,enabled=True):
        return evaluate_lab_admission(R,lambda _:a,enabled=enabled)
    def test_opt_in_and_default(self):
        a=admission()
        self.assertEqual(evaluate_lab_admission(R,lambda _:a)["decision"],"HITL_REQUIRED")
        result=self.evaluate(a)
        self.assertEqual(result["decision"],"LAB_ELIGIBLE")
        self.assertEqual(result["max_attempts"],1)
        self.assertIs(result["action_authorized"],False)
        self.assertIs(result["production_authorized"],False)
    def test_changed_hash(self):
        a=admission();a["plan"]["lab_action"]["target_id"]="e"*32
        self.assertEqual(self.evaluate(a)["decision"],"ESCALATE")
    def test_scope_and_budget(self):
        for changes in ({"max_attempts":2},{"max_attempts":True},{"production_authorized":True},
                {"lab_action":{"action":"RESET_LAB_HTTP_DELAY","resource":"NODE-CI-OTHER","target_id":"d"*32}},
                {"root_cause":"CERTAIN"},{"approval_required":False}):
            a=admission();a["plan"].update(changes);a["plan_sha256"]=digest(a["plan"])
            self.assertEqual(self.evaluate(a)["decision"],"ESCALATE")
    def test_missing_duplicate_foreign_evidence(self):
        for mutation in (lambda e:e.clear(),lambda e:e.append(deepcopy(e[0])),
                lambda e:e[0].update(incident_id="INC-CI-INGEST-"+"c"*32)):
            a=admission();mutation(a["plan"]["observed_evidence"]);a["plan_sha256"]=digest(a["plan"])
            self.assertEqual(self.evaluate(a)["decision"],"ESCALATE")
    def test_escalation_and_loader_failure(self):
        a=admission();a["plan"].update(state="ESCALATE",lab_action=None,max_attempts=0)
        a["decision"]="ESCALATE";a["plan_sha256"]=digest(a["plan"])
        self.assertEqual(self.evaluate(a)["decision"],"ESCALATE")
        self.assertEqual(evaluate_lab_admission(R,Mock(side_effect=ValueError()),enabled=True)["decision"],"ESCALATE")
    def test_invalid_review_does_not_load(self):
        loader=Mock()
        self.assertEqual(evaluate_lab_admission("invalid",loader,enabled=True)["decision"],"ESCALATE")
        loader.assert_not_called()
if __name__=="__main__":unittest.main()
