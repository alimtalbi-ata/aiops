"""Driver contracts: actual Worker client/TCP owner and simulated Temporal/Policy."""
import asyncio
from contextlib import ExitStack
from copy import deepcopy
import unittest

from dependency_cache_policy_driver import drive, CACHE_RESOURCE
from dependency_component_archive import digest
import test_dependency_cache_policy_owner as fixture
from worker.v3_e32_policy_transport import execute_e32_policy_transport, OWNER_PREFIX


class CachePolicyDriverTest(unittest.TestCase):
    setUp = fixture.CachePolicyOwnerTest.setUp
    http = fixture.CachePolicyOwnerTest.http

    def handoff(self):
        return dict(classification="E32_CACHE_POLICY_OWNER_READY_ONLY",source_sha="f"*40,
                    review_id=self.request["review_id"],run_id=self.run["run_id"],
                    incident_id=self.run["incident_id"],resource=CACHE_RESOURCE,
                    target_id=self.target.target_id,plan_sha256=self.request["plan_sha256"],
                    window_seconds=8,action_authorized=False,production_authorized=False)

    def test_driver_links_real_tcp_owner_and_existing_worker_transport(self):
        handoff = self.handoff()
        events = []
        consumed = deepcopy(self.used)
        self.used.update(classification="E32_CACHE_POLICY_ISSUED_ONLY",consumed_at=None)
        with ExitStack() as stack:
            call = self.http(stack)
            async def issue(body):
                self.assertEqual(body,{"review_id":handoff["review_id"]})
                events.append("issue")
                return {k:self.request[k] for k in ("admission_id","admission_sha256")}
            async def submit(rid,args):
                events.append("submit")
                def consume(body):
                    events.append("consume")
                    self.used = consumed
                    return deepcopy(self.used)
                action = execute_e32_policy_transport(rid,args,lambda _:deepcopy(self.run),call,consume)
                return action, dict(classification="E32_TEMPORAL_SERVER_HISTORY", workflow_id=rid,
                    activity_attempt=1,receipt_sha256=digest(action),history_sha256="b"*64,
                    production_authorized=False)
            async def read_action(aid):
                events.append("read")
                return call("GET",OWNER_PREFIX+"receipt/"+aid)
            result=asyncio.run(drive(handoff,"f"*40,issue,submit,read_action))
        self.assertEqual(events,["issue","submit","consume","read"])
        self.assertEqual(self.target.attempts,1)
        self.assertEqual(result["target_id"],self.target.target_id)
        self.assertEqual(result["verify_status"],"NOT_RUN")
        self.assertFalse(result["learn_eligible"])

    def test_invalid_handoff_does_not_issue(self):
        async def unexpected(*args):
            self.fail("unexpected call")
        for mutation in ({"source_sha":"c"*40},{"resource":"NODE-CI-OTHER"},{"production_authorized":True},
                         {"window_seconds":True},{"window_seconds":46},{"extra":0}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                asyncio.run(drive(self.handoff()|mutation,"f"*40,unexpected,unexpected,unexpected))

    def test_ambiguous_responses_never_retry_or_advance(self):
        for failure in ("issue","submit"):
            events=[]
            async def issue(body):
                events.append("issue")
                if failure=="issue":
                    raise TimeoutError
                return {k:self.request[k] for k in ("admission_id","admission_sha256")}
            async def submit(*args):
                events.append("submit")
                raise TimeoutError
            async def read_action(*args):
                self.fail("read without confirmed submit")
            with self.subTest(failure=failure), self.assertRaises(TimeoutError):
                asyncio.run(drive(self.handoff(),"f"*40,issue,submit,read_action))
            self.assertEqual(events,["issue"] if failure=="issue" else ["issue","submit"])

    def test_foreign_history_and_unpersisted_action_are_not_proof(self):
        with ExitStack() as stack:
            call = self.http(stack)
            async def issue(body):
                return {k:self.request[k] for k in ("admission_id","admission_sha256")}
            action = call("POST",OWNER_PREFIX+"restore",self.request)
            async def submit(rid,args):
                return action,dict(classification="E32_TEMPORAL_SERVER_HISTORY",workflow_id="RUN-"+"B"*16,
                                   activity_attempt=1,receipt_sha256=digest(action),history_sha256="b"*64,
                                   production_authorized=False)
            async def read_action(aid):
                return call("GET",OWNER_PREFIX+"receipt/"+aid)
            async def altered_read(aid):
                return {}
            for reader in (read_action,altered_read):
                with self.assertRaises(ValueError):
                    asyncio.run(drive(self.handoff(),"f"*40,issue,submit,reader))
        self.assertEqual(self.target.attempts,1)
