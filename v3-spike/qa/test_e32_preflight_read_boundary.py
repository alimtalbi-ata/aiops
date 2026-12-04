"""PO negative qualification of the exact #1035 parent: no grants, no actions."""
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch
from ai_invocation_ledger import InvocationLedger
from dependency_preaction import PreactionOwner,MAX_AGE_NS
from dependency_policy_preflight import preflight
from lab_service_dependency_fixtures import DependencyFixture
import test_dependency_policy_preflight as existing

CACHE="CACHE_CONNECTION_FAILURE"
BROKER="BROKER_CONSUMER_FAILURE"

class ReadBoundaryTests(unittest.TestCase):
    def check(self,result,decision):
        self.assertEqual(result["decision"],decision)
        self.assertEqual(result["max_attempts"],0)
        self.assertIs(result["action_authorized"],False)
        self.assertIs(result["production_authorized"],False)
        self.assertEqual(result["operational_decision"],"DENY")

    def boundary(self,kind,mutation):
        with tempfile.TemporaryDirectory() as root,DependencyFixture(kind) as target,ExitStack() as stack:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=existing.PolicyPreflightTests().episode(ledger,target)
            rid=record["review_id"]
            self.check(preflight(ledger,owner,receipt,rid,existing.RID,read),"PREFLIGHT_PASSED")
            original=ledger.read_preaction
            seen=[]
            def between(*args,**kwargs):
                stored=original(*args,**kwargs)
                seen.append(stored["receipt_sha256"])
                if mutation=="expired":
                    stack.enter_context(patch("dependency_preaction.time.monotonic_ns",
                        return_value=owner._fault_ns+MAX_AGE_NS+1))
                elif mutation=="recovered":
                    # The controller still says FAULT; only physical state changes.
                    if target.server is not None:
                        with target.server.state_lock:target.server.failed=False
                    else:target.consumer_paused.clear()
                else:self.fail("unknown mutation")
                return stored
            stack.enter_context(patch.object(ledger,"read_preaction",side_effect=between))
            self.check(preflight(ledger,owner,receipt,rid,existing.RID,read),"ESCALATE")
            self.assertEqual(seen,[record["receipt_sha256"]])
            self.assertEqual(target.attempts,0)
            self.assertEqual(target.state,"FAULT")

    def replacement(self,kind):
        with tempfile.TemporaryDirectory() as root,DependencyFixture(kind) as target,DependencyFixture(kind) as other:
            ledger=InvocationLedger(root)
            owner,receipt,record,read=existing.PolicyPreflightTests().episode(ledger,target)
            rid=record["review_id"]
            self.check(preflight(ledger,owner,receipt,rid,existing.RID,read),"PREFLIGHT_PASSED")
            replacement=PreactionOwner(other);other.inject();replacement.observe()
            self.assertNotEqual(target.target_id,other.target_id)
            with patch.object(ledger,"read_preaction",wraps=ledger.read_preaction) as stored:
                self.check(preflight(ledger,replacement,receipt,rid,existing.RID,read),"ESCALATE")
                stored.assert_not_called()
            self.assertEqual((target.attempts,other.attempts),(0,0))

    def test_cache_expires_during_persistent_read(self):self.boundary(CACHE,"expired")
    def test_broker_expires_during_persistent_read(self):self.boundary(BROKER,"expired")
    def test_cache_recovers_during_persistent_read(self):self.boundary(CACHE,"recovered")
    def test_broker_recovers_during_persistent_read(self):self.boundary(BROKER,"recovered")
    def test_cache_replacement_owner(self):self.replacement(CACHE)
    def test_broker_replacement_owner(self):self.replacement(BROKER)

if __name__=="__main__":unittest.main(verbosity=2)
