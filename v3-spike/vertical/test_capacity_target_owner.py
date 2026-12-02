"""Actual owner HTTP and local Policy journal; scheduler callback fixture only."""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from policy.test_capacity_admission import input_for,rehash,REVIEW,RUN,INC,PROBES
from policy.lab_admission_journal import CapacityAdmissionJournal
from worker.v3_autonomous_contract import validate_capacity_result
from lab_capacity_fixtures import CapacityFixture
from capacity_target_owner import CapacityOwner,CapacityOwnerSet,serve_capacity,INPUT,RESTORE

ENV={"AIOPS_LAB_AUTONOMY_PROFILE":"CAPACITY_DISPOSABLE_LAB_V1","V3_CAPACITY_CONTEXT_TOKEN":"a"*64,
    "V3_CAPACITY_ACTIVITY_TOKEN":"b"*64,"V3_CAPACITY_CONSUMER_TOKEN":"c"*64,"AIOPS_INTERNAL_TOKEN":"d"*64}
class OwnerTest(unittest.TestCase):
    def test_owner_http(self):
        for kind in PROBES:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as root,CapacityFixture(kind) as target:
                baseline=target.probe();target.inject()
                a=input_for(kind)
                a["observation"].update(target_id=target.target_id,probe=target.probe())
                a["plan"]["lab_action"]["target_id"]=target.target_id;rehash(a)
                run={"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED","run_id":RUN,"incident_id":INC}
                scheduled=[];consumed=[]
                journal=CapacityAdmissionJournal(lambda:sqlite3.connect(Path(root)/"policy.sqlite3"),lambda _:deepcopy(a),lambda:True)
                def consume(i,h,r):
                    consumed.append(journal.consume(i,h,r));return consumed[-1]
                def verify(r,args):scheduled.append((r,args))
                owner=CapacityOwner(target=target,review_id=REVIEW,run_id=RUN,context_sha256=a["plan"]["target_context_sha256"],
                    load_verified=lambda _:a,read_run=lambda:run,receipt_root=Path(root),env=ENV,verify=verify,consume=consume)
                with serve_capacity(owner,("127.0.0.1",0)) as server:
                    def call(path,role,body):
                        try:
                            with urlopen(Request("http://127.0.0.1:"+str(server.server_port)+path,
                                data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+role*64}),timeout=5) as res:
                                return res.status,json.load(res)
                        except HTTPError as e:return e.code,json.load(e)
                    self.assertEqual(call(INPUT,"b",{"review_id":REVIEW})[0],401)
                    self.assertEqual(call(INPUT,"a",{"review_id":REVIEW}),(200,a))
                    grant=journal.issue(REVIEW)
                    args={**grant,"review_id":REVIEW,"plan_sha256":a["plan_sha256"]}
                    body={"workflow_id":RUN,**args}
                    self.assertEqual(call(RESTORE,"a",body)[0],401)
                    self.assertEqual(call(RESTORE,"b",{**body,"command":"bad"})[0],409)
                    positive=deepcopy(a)
                    a["plan"].update(state="ESCALATE",lab_action=None,max_attempts=0)
                    a["decision"]="ESCALATE";rehash(a)
                    self.assertEqual(call(INPUT,"a",{"review_id":REVIEW}),(200,a))
                    self.assertEqual(call(RESTORE,"b",body)[0],409)
                    self.assertEqual(target.attempts,0)
                    self.assertEqual(consumed,[]);self.assertEqual(scheduled,[])
                    a["plan"]["max_attempts"]=1;rehash(a)
                    self.assertEqual(call(INPUT,"a",{"review_id":REVIEW})[0],409)
                    a.clear();a.update(positive)
                    status,result=call(RESTORE,"b",body)
                    self.assertEqual(status,200)
                    validate_capacity_result(result,run,args,consumed[0])
                    self.assertEqual(json.loads((Path(root)/(result["receipt_id"]+".json")).read_text()),result)
                    self.assertEqual(target.probe(),baseline)
                    self.assertEqual(call(RESTORE,"b",body)[0],409)
                    self.assertEqual(len(consumed),1);self.assertEqual(len(scheduled),1)

    def test_three_overlapping_owned_targets_on_one_http_service(self):
        from contextlib import ExitStack
        from concurrent.futures import ThreadPoolExecutor
        from policy.lab_autonomy import digest
        with tempfile.TemporaryDirectory() as root,ExitStack() as stack:
            owners=[];plans={};runs=[];baselines=[]
            journal=CapacityAdmissionJournal(lambda:sqlite3.connect(Path(root)/"policy.sqlite3"),
                                             lambda ident:deepcopy(plans[ident]),lambda:True)
            for i,kind in enumerate(PROBES):
                target=stack.enter_context(CapacityFixture(kind,orchestrated=True))
                baselines.append(target.probe())
                target.inject()
                primary="ACE"[i];support="BDF"[i]
                review="AI-"+primary.lower()*32
                rid="RUN-"+primary*16;iid="INC-CI-INGEST-"+primary.lower()*32
                a=input_for(kind)
                a["review_id"]=review
                a["observation"].update(target_id=target.target_id,probe=target.probe(),run_id=rid,incident_id=iid)
                p=a["plan"]
                refs=[{"evidence_id":"EVD-"+primary*16,"payload_hash":primary.lower()*64}]
                p.update(review_id=review,run_id=rid,incident_id=iid,
                         target_context_sha256=digest([iid,rid,refs]),
                         observed_evidence=[{**refs[0],"run_id":rid,"incident_id":iid},
                            {"evidence_id":"EVD-"+support*16,"payload_hash":support.lower()*64,
                             "run_id":"RUN-"+support*16,"incident_id":"INC-CI-INGEST-"+support.lower()*32}])
                p["lab_action"]["target_id"]=target.target_id;rehash(a);plans[review]=a
                run={"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED","run_id":rid,"incident_id":iid}
                runs.append(run)
                owners.append(CapacityOwner(target=target,review_id=review,run_id=rid,
                    context_sha256=p["target_context_sha256"],load_verified=lambda ident:plans[ident],
                    read_run=lambda run=run:run,receipt_root=Path(root),env=ENV,
                    verify=lambda *_:None,consume=journal.consume))
            self.assertTrue(all(o.target.probe()!=b for o,b in zip(owners,baselines)))
            for invalid in ([],[owners[0],owners[0]]):
                with self.assertRaises(ValueError):CapacityOwnerSet(invalid)
            with serve_capacity(CapacityOwnerSet(owners),("127.0.0.1",0)) as server:
                def call(path,role,body):
                    try:
                        with urlopen(Request("http://127.0.0.1:"+str(server.server_port)+path,
                                data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+role*64}),timeout=10) as res:
                            return res.status,json.load(res)
                    except HTTPError as e:return e.code,json.load(e)
                for owner in owners:
                    self.assertEqual(call(INPUT,"a",{"review_id":owner.review_id}),(200,plans[owner.review_id]))
                self.assertEqual(call(INPUT,"a",{"review_id":"AI-"+"f"*32})[0],409)
                bodies=[{"workflow_id":o.run_id,**journal.issue(o.review_id),"review_id":o.review_id,
                         "plan_sha256":plans[o.review_id]["plan_sha256"]} for o in owners]
                self.assertEqual(call(RESTORE,"b",{**bodies[0],"workflow_id":owners[1].run_id})[0],409)
                self.assertEqual(call(RESTORE,"a",bodies[0])[0],401)
                self.assertTrue(all(o.target.attempts==0 for o in owners))
                with ThreadPoolExecutor(max_workers=3) as pool:
                    results=list(pool.map(lambda body:call(RESTORE,"b",body),bodies))
                self.assertEqual([status for status,_ in results],[200,200,200])
                self.assertEqual(len({result["receipt_id"] for _,result in results}),3)
                for o,b,body,(_,result),run in zip(owners,baselines,bodies,results,runs):
                    self.assertEqual(o.target.probe(),b)
                    self.assertEqual(o.target.attempts,1)
                    self.assertEqual(result["binding"]["run_id"],run["run_id"])
                    self.assertEqual(result["binding"]["lab_action"]["target_id"],o.target.target_id)
                    self.assertEqual(json.loads((Path(root)/(result["receipt_id"]+".json")).read_text()),result)
                    self.assertEqual(call(RESTORE,"b",body)[0],409)
            self.assertEqual(len(list(Path(root).glob("ACT-*.json"))),3)

if __name__=="__main__":unittest.main()
