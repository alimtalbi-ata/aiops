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
from capacity_target_owner import CapacityOwner,serve_capacity,INPUT,RESTORE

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

if __name__=="__main__":unittest.main()
