import json,sqlite3,tempfile,unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import Mock
from copy import deepcopy
from policy.lab_authority import checked_capacity_context,capacity_dispatch,CAPACITY_ISSUE,CAPACITY_CONSUME,CAPACITY_READ
from policy.lab_admission_journal import CapacityAdmissionJournal
from policy.lab_autonomy import digest,CAPACITY_PROFILE,CAPACITY_SCOPES
from policy.test_capacity_admission import input_for,rehash,REVIEW,RUN,OTHER,INC

ENV={"AIOPS_LAB_AUTONOMY_PROFILE":CAPACITY_PROFILE,"V3_CAPACITY_ISSUER_TOKEN":"a"*64,
    "V3_CAPACITY_CONSUMER_TOKEN":"b"*64,"V3_CAPACITY_CONTEXT_TOKEN":"c"*64,
    "V3_CAPACITY_READBACK_TOKEN":"d"*64,"AIOPS_INTERNAL_TOKEN":"e"*64}

class CapacityAuthorityTest(unittest.TestCase):
    def canonical(self,kind):
        a=input_for(kind);p=a["plan"];o=a["observation"]
        resource=CAPACITY_SCOPES[kind][1]
        runs={};evidence={}
        for ref in list(p["observed_evidence"]):
            rid,inc=ref["run_id"],ref["incident_id"]
            runs[rid]={"run":{"run_id":rid,"incident_id":inc,"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}}
            payload={"run_id":rid,"incident_id":inc,"resource":resource}
            if rid==RUN:
                fault={"p":"fault","t":o["target_id"],"m":o["probe"],"at":o["measured_at"]}
                payload["signal"]={"source":"event:lab-capacity-live-probe","enterprise":{"asset_id":resource,"message":json.dumps(fault),
                    "occurred_at":datetime.fromisoformat(fault["at"]).strftime("%Y-%m-%dT%H:%M:%SZ")}}
            ref["payload_hash"]=digest(payload)
            evidence[rid]={"items":[{"evidence_id":ref["evidence_id"],"payload":payload,"payload_hash":ref["payload_hash"],
                "source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True}}]}
        payload=deepcopy(evidence[RUN]["items"][0]["payload"])
        data=json.loads(payload["signal"]["enterprise"]["message"]);data["p"]="baseline"
        data["at"]=(datetime.fromisoformat(data["at"])-timedelta(seconds=1)).isoformat()
        payload["signal"]["enterprise"].update(message=json.dumps(data),occurred_at=datetime.fromisoformat(data["at"]).strftime("%Y-%m-%dT%H:%M:%SZ"))
        eid="EVD-"+"C"*16
        ref={"evidence_id":eid,"payload_hash":digest(payload),"run_id":RUN,"incident_id":INC}
        p["observed_evidence"].append(ref)
        evidence[RUN]["items"].append({"evidence_id":eid,"payload":payload,"payload_hash":ref["payload_hash"],
            "source":"v3-synthetic-ingestion","provenance":{"run_id":RUN,"synthetic":True}})
        refs=sorted(({k:e[k] for k in ("evidence_id","payload_hash")} for e in evidence[RUN]["items"]),key=lambda x:x["evidence_id"])
        p["target_context_sha256"]=digest([INC,RUN,refs]);rehash(a)
        return a,runs,evidence
    def test_exact_canonical_evidence(self):
        for kind in CAPACITY_SCOPES:
            a,r,e=self.canonical(kind)
            self.assertEqual(checked_capacity_context(a,r.__getitem__,e.__getitem__),a)
            e[RUN]["items"][0]["payload"]["signal"]["source"]="event:lab-component-archive"
            with self.assertRaises(ValueError):checked_capacity_context(a,r.__getitem__,e.__getitem__)
    def test_refresh_keeps_original_evidence_immutable(self):
        from datetime import timezone
        from policy.lab_autonomy import evaluate_capacity_admission
        for kind in CAPACITY_SCOPES:
            a,r,e=self.canonical(kind)
            p=a["plan"];o=a["observation"]
            # Move the original observation beyond the admission window,
            # before building the review digest. Never rewrite after issuance.
            old=(datetime.now(timezone.utc)-timedelta(seconds=90))
            for item in e[RUN]["items"]:
                ent=item["payload"]["signal"]["enterprise"]
                msg=json.loads(ent["message"])
                at=old-timedelta(seconds=1) if msg["p"]=="baseline" else old
                msg["at"]=at.isoformat();ent.update(message=json.dumps(msg),occurred_at=at.strftime("%Y-%m-%dT%H:%M:%SZ"))
                item["payload_hash"]=digest(item["payload"])
                next(x for x in p["observed_evidence"] if x["evidence_id"]==item["evidence_id"])["payload_hash"]=item["payload_hash"]
            o["measured_at"]=old.isoformat()
            refs=sorted(({k:x[k] for k in ("evidence_id","payload_hash")} for x in e[RUN]["items"]),key=lambda x:x["evidence_id"])
            p["target_context_sha256"]=digest([INC,RUN,refs]);rehash(a)
            self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:a,enabled=True)["decision"],"ESCALATE")
            rid="RUN-"+"D"*16;iid="INC-CI-INGEST-"+"d"*32;eid="EVD-"+"D"*16
            stamp=datetime.now(timezone.utc)
            fresh={"classification":"SYNTHETIC_LAB_CAPACITY_REFRESH","target_id":o["target_id"],
                "incident_type":kind,"resource":o["resource"],"original_run_id":RUN,
                "run_id":rid,"incident_id":iid,"measured_at":stamp.isoformat(),"probe":deepcopy(o["probe"]),
                "evidence_id":eid,"production_authorized":False,"operational_decision":"DENY"}
            payload={"run_id":rid,"incident_id":iid,"resource":o["resource"],"signal":{
                "source":"event:lab-capacity-live-refresh","enterprise":{"asset_id":o["resource"],
                "occurred_at":stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),"message":json.dumps({"p":"refresh",
                "t":o["target_id"],"m":o["probe"],"at":stamp.isoformat(),"r":RUN})}}}
            fresh["payload_hash"]=digest(payload)
            r[rid]={"run":{"run_id":rid,"incident_id":iid,"mode":"DEMO","scenario_id":"CI-INGEST","status":"CREATED"}}
            e[rid]={"items":[{"evidence_id":eid,"payload_hash":digest(payload),"payload":payload,
                "source":"v3-synthetic-ingestion","provenance":{"run_id":rid,"synthetic":True}}]}
            original=deepcopy(e[RUN])
            a["fresh_observation"]=fresh;p["fresh_observation_sha256"]=digest(fresh);rehash(a)
            self.assertEqual(checked_capacity_context(a,r.__getitem__,e.__getitem__),a)
            self.assertEqual(e[RUN],original)
            for updates in ({"target_id":"f"*32},{"original_run_id":OTHER},{"run_id":RUN},
                            {"measured_at":(stamp-timedelta(seconds=61)).isoformat()},{"probe":{}}):
                bad=deepcopy(a);bad["fresh_observation"].update(updates)
                bad["plan"]["fresh_observation_sha256"]=digest(bad["fresh_observation"]);rehash(bad)
                self.assertEqual(evaluate_capacity_admission(REVIEW,lambda _:bad,enabled=True)["decision"],"ESCALATE")
            e[rid]["items"][0]["payload"]["signal"]["source"]="event:lab-component-archive"
            with self.assertRaises(ValueError):checked_capacity_context(a,r.__getitem__,e.__getitem__)

    def test_roles_and_readback(self):
        for kind in CAPACITY_SCOPES:
            with tempfile.TemporaryDirectory() as root:
                a,r,e=self.canonical(kind)
                journal=CapacityAdmissionJournal(lambda:sqlite3.connect(Path(root)/"policy.sqlite3"),
                    lambda _:checked_capacity_context(a,r.__getitem__,e.__getitem__),lambda:True)
                factory=Mock(return_value=journal)
                def call(path,role,body=None,env=ENV):
                    return capacity_dispatch(path,"Bearer "+role*64,b"" if body is None else json.dumps(body).encode(),env=env,factory=factory)
                self.assertEqual(call(CAPACITY_ISSUE,"a",{"review_id":REVIEW},env={})[0],404)
                self.assertEqual(call(CAPACITY_ISSUE,"d",{"review_id":REVIEW})[0],401)
                self.assertEqual(call(CAPACITY_ISSUE,"a",{"review_id":REVIEW,"plan":{}})[0],422)
                status,grant=call(CAPACITY_ISSUE,"a",{"review_id":REVIEW})
                self.assertEqual(status,200)
                route=CAPACITY_READ+grant["admission_id"]
                self.assertEqual(call(route,"d")[0],409)
                self.assertEqual(call(CAPACITY_CONSUME,"d",{**grant,"workflow_id":RUN})[0],401)
                status,used=call(CAPACITY_CONSUME,"b",{**grant,"workflow_id":RUN})
                self.assertEqual(status,200)
                self.assertEqual(call(route,"d"),(200,used))
                self.assertEqual(call(route,"a")[0],401)
                self.assertEqual(call(CAPACITY_CONSUME,"b",{**grant,"workflow_id":RUN})[0],409)
                self.assertEqual(call(route,"d"),(200,used))

if __name__=="__main__":unittest.main()
