"""Offline boundary tests; actual product transport exercised by existing CI."""
import asyncio,unittest
from unittest.mock import patch
from capacity_product_transport import ROLES,deployment_roles,policy_readback,run_action,collect,activity_event_chain

def valid():
    return {"AIOPS_LAB_AUTONOMY_PROFILE":"CAPACITY_DISPOSABLE_LAB_V1",
            "AIOPS_INTERNAL_TOKEN":"f"*64,
            **{k:str(i+1)*64 for i,k in enumerate(ROLES)}}

class TransportTests(unittest.TestCase):
    def test_activity_history_links(self):
        from temporalio.api.enums.v1 import EventType
        from types import SimpleNamespace as N
        def fixture():
            kinds=[EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED,
                   EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED,
                   EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED,
                   EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,
                   EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED]
            events=[N(event_id=i+1,event_type=k) for i,k in enumerate(kinds)]
            events[2].activity_task_started_event_attributes=N(scheduled_event_id=2,attempt=1)
            events[3].activity_task_completed_event_attributes=N(scheduled_event_id=2,started_event_id=3)
            return events
        self.assertEqual(activity_event_chain(fixture()),{"workflow_started":1,"activity_scheduled":2,
            "activity_started":3,"activity_completed":4,"workflow_completed":5})
        for mutate in (
            lambda e:setattr(e[2].activity_task_started_event_attributes,"scheduled_event_id",1),
            lambda e:setattr(e[2].activity_task_started_event_attributes,"attempt",2),
            lambda e:setattr(e[3].activity_task_completed_event_attributes,"started_event_id",2),
            lambda e:setattr(e[3].activity_task_completed_event_attributes,"scheduled_event_id",1),
            lambda e:setattr(e[3],"event_id",3),
            lambda e:e.pop(2),
            lambda e:e.insert(3,N(event_id=4,event_type=EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED)),
        ):
            events=fixture();mutate(events)
            with self.assertRaises(ValueError):activity_event_chain(events)

    def test_server_history_timing_and_overlap(self):
        from types import SimpleNamespace as N
        from copy import deepcopy
        from capacity_product_transport import event_timing,summarize_overlap,TIMING_NAMES
        chain=dict(zip(TIMING_NAMES,range(1,6)))
        def row(i,points):
            events=[N(event_id=n+1,event_time=N(seconds=1_700_000_000,nanos=x))
                    for n,x in enumerate(points)]
            return {"run_id":"RUN-"+str(i)*16,"receipt_sha256":"a"*64,
                    "history_sha256":"b"*64,"event_time_ns":event_timing(events,chain)}
        rows=[row(1,[0,10,20,60,90]),row(2,[10,20,30,70,100]),row(3,[15,25,40,50,80])]
        result=summarize_overlap(rows)
        self.assertEqual(result["workflow"],{"all_overlap_ns":65,"overlapping_pairs":3,"possible_pairs":3})
        self.assertEqual(result["activity"],{"all_overlap_ns":10,"overlapping_pairs":3,"possible_pairs":3})
        self.assertEqual(result,summarize_overlap(list(reversed(rows))))
        sequential=[row(1,[0,1,2,3,4]),row(2,[4,5,6,7,8])]
        self.assertEqual(summarize_overlap(sequential)["workflow"]["all_overlap_ns"],0)
        self.assertEqual(summarize_overlap(sequential)["workflow"]["overlapping_pairs"],0)
        # Workflows can overlap even when activity execution is sequential.
        mixed=[row(1,[0,1,2,3,10]),row(2,[4,5,6,7,8])]
        self.assertEqual(summarize_overlap(mixed)["workflow"]["all_overlap_ns"],4)
        self.assertEqual(summarize_overlap(mixed)["activity"]["all_overlap_ns"],0)
        for mutation in (lambda r:r[0]["event_time_ns"].update(activity_started=True),
                         lambda r:r[0]["event_time_ns"].update(activity_started=r[0]["event_time_ns"]["workflow_completed"]),
                         lambda r:r[1].update(run_id=r[0]["run_id"])):
            bad=deepcopy(rows);mutation(bad)
            with self.assertRaises(ValueError):summarize_overlap(bad)
        with self.assertRaises(ValueError):row(1,[0,1,2,3,1_000_000_000])
        with self.assertRaises(ValueError):row(1,[0,3,2,4,5])

    def test_explicit_distinct_role_snapshot(self):
        env=valid();env["OTHER"]="private"
        roles=deployment_roles(env)
        self.assertNotIn("OTHER",roles)
        env[ROLES[0]]="a"*64
        self.assertEqual(roles[ROLES[0]],"1"*64)
    def test_invalid_configuration_prevents_http(self):
        for mutation in ("duplicate","internal","profile","missing"):
            with self.subTest(mutation=mutation),patch("capacity_product_transport.read_json") as http:
                env=valid()
                if mutation=="duplicate":env[ROLES[0]]=env[ROLES[1]]
                if mutation=="internal":env["AIOPS_INTERNAL_TOKEN"]=env[ROLES[0]]
                if mutation=="profile":env["AIOPS_LAB_AUTONOMY_PROFILE"]="LIVE"
                if mutation=="missing":del env[ROLES[0]]
                with self.assertRaises(ValueError):policy_readback("LAB-"+"a"*32,env=env)
                http.assert_not_called()
    def test_readback_fixed_route(self):
        env=valid();ident="LAB-"+"a"*32
        with patch("capacity_product_transport.read_json",return_value={"receipt":"fixture"}) as http:
            self.assertEqual(policy_readback(ident,env=env),{"receipt":"fixture"})
            http.assert_called_once_with("policy",813,"GET","/internal/capacity/admissions/"+ident,env["V3_CAPACITY_READBACK_TOKEN"])
            with self.assertRaises(ValueError):policy_readback("../issue",env=env)
            self.assertEqual(http.call_count,1)
    def test_readback_only_container_has_no_write_credentials(self):
        env={"AIOPS_INTERNAL_TOKEN":"f"*64,"V3_CAPACITY_READBACK_TOKEN":"4"*64}
        ident="LAB-"+"a"*32
        with patch("capacity_product_transport.read_json",return_value={"receipt":"fixture"}) as http:
            self.assertEqual(policy_readback(ident,env=env),{"receipt":"fixture"})
            http.assert_called_once_with("policy",813,"GET","/internal/capacity/admissions/"+ident,"4"*64)
            with self.assertRaises(ValueError):run_action(None,{},None,None,load_verified=None,env=env)
            self.assertEqual(http.call_count,1)
    def test_readback_rejects_bad_token_and_partial_write_roles(self):
        base={"AIOPS_INTERNAL_TOKEN":"f"*64,"V3_CAPACITY_READBACK_TOKEN":"4"*64}
        for extra in ({"V3_CAPACITY_READBACK_TOKEN":"f"*64},
                      {"V3_CAPACITY_READBACK_TOKEN":"bad"},
                      {"V3_CAPACITY_ISSUER_TOKEN":"1"*64},
                      {"AIOPS_LAB_AUTONOMY_PROFILE":"LIVE"}):
            with self.subTest(extra=tuple(extra)),patch("capacity_product_transport.read_json") as http:
                with self.assertRaises(ValueError):policy_readback("LAB-"+"a"*32,env={**base,**extra})
                http.assert_not_called()
    def test_no_proposal_reader_or_invalid_workflow(self):
        with patch("capacity_product_transport.read_json") as http:
            with self.assertRaises(ValueError):run_action(None,{},None,None,load_verified=None,env=valid())
            http.assert_not_called()
        with patch("capacity_product_transport.Client.connect") as conn:
            with self.assertRaises(ValueError):asyncio.run(collect("invalid",{}))
            conn.assert_not_called()

    def test_batch_preflight_concurrency_and_no_retry(self):
        from contextlib import ExitStack,contextmanager
        from threading import Barrier,Lock
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from policy.test_capacity_admission import input_for,rehash,PROBES
        from lab_capacity_fixtures import CapacityFixture
        from capacity_product_transport import run_actions,BatchActionError
        with TemporaryDirectory() as root,ExitStack() as stack:
            items=[]
            for i,kind in enumerate(PROBES):
                target=stack.enter_context(CapacityFixture(kind,orchestrated=True))
                target.inject()
                a=input_for(kind)
                review="AI-"+str(i+1)*32
                rid="RUN-"+str(i+1)*16
                a["review_id"]=review
                a["observation"].update(run_id=rid,target_id=target.target_id)
                a["plan"].update(review_id=review,run_id=rid)
                a["plan"]["lab_action"]["target_id"]=target.target_id
                rehash(a)
                items.append((target,a,lambda rid=rid:{"run_id":rid},lambda _,a=a:a))
            calls=[];lock=Lock();opened=[]
            @contextmanager
            def serve(routes):
                opened.append(True)
                self.assertEqual(len(routes._by_run),3)
                yield
            def execute(owner,a,roles):
                with lock:calls.append(owner.run_id)
                barrier.wait(timeout=5)
                if owner.run_id==fail:raise TimeoutError("ambiguous response")
                return owner.run_id,"fixture"
            with patch("capacity_product_transport.serve_capacity",side_effect=serve) as server,patch("capacity_product_transport._execute_action",side_effect=execute):
                with self.assertRaises(ValueError):run_actions([items[0],items[0]],Path(root),env=valid())
                server.assert_not_called();self.assertEqual(calls,[])
                malformed=[*items[:2],(*items[2][:3],None)]
                with self.assertRaises(ValueError):run_actions(malformed,Path(root),env=valid())
                server.assert_not_called();self.assertEqual(calls,[])
                fail=None;barrier=Barrier(3)
                self.assertEqual(run_actions(items,Path(root),env=valid()),[(a["plan"]["run_id"],"fixture") for _,a,_,_ in items])
                self.assertEqual(len(set(calls)),len(calls))
                calls.clear();fail=items[1][1]["plan"]["run_id"];barrier=Barrier(3)
                with self.assertRaises(BatchActionError) as err:run_actions(items,Path(root),env=valid())
                self.assertEqual([x["state"] for x in err.exception.outcomes],["COMPLETED","UNCONFIRMED","COMPLETED"])
                self.assertEqual(len(set(calls)),len(calls))
                self.assertEqual(len(calls),3);self.assertEqual(len(opened),2)

if __name__=="__main__":unittest.main()
