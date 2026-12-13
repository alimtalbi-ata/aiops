"""Targeted GLPI preflight contract; no native REST or physical attestation."""
import copy
import unittest
from novashop_glpi_campaign import project, publish
from novashop_lab import collect, records, topology_impact
from ingestion_demo import ingest
from enterprise_context import digest


def canonical():
    cases=[]
    for i,(scenario,value) in enumerate((
        ("NOVASHOP_S3_DOWN",0),("NOVASHOP_S3_MEDIA_MISSING",1),
        ("NOVASHOP_S3_LATENCY",0.9)),1):
        obs=collect(scenario,reader=lambda p,q,t: 995 if q.startswith("min(timestamp(") else value,clock=lambda:1000)
        incident=ingest(records(obs))["incidents"][0]
        run={"run_id":f"RUN-{i:016X}","incident_id":"INC-CI-INGEST-"+digest(incident)[:32],
             "mode":"DEMO","status":"CREATED"}
        payload={"run_id":run["run_id"],"incident_id":run["incident_id"],"signal":incident["evidence"][0],
                 "correlation_id":incident["id"],"resource":incident["resource"]}
        cases.append({"observation":obs,"impact":topology_impact(scenario),"run":run,
                      "evidence":[{"evidence_id":f"EVD-{i:016X}","payload_hash":digest(payload)}],
                      "rca":"UNKNOWN","policy":"DENY"})
    return {"classification":"NOVASHOP_HISTORICAL_PHYSICAL_EVIDENCE_AND_MODELED_TWIN",
            "source_sha":"a"*40,"action_authorized":False,"production_authorized":False,
            "live_recovery_attested":False,"cases":cases}


class MemoryClient:
    def __init__(self):
        self.rows=[]
        self.posts=0
    def list_tickets(self):
        return [{"id":x["id"],"name":x["name"]} for x in self.rows]
    def create_once(self,title,content):
        self.posts+=1
        tid=len(self.rows)+1
        self.rows.append({"id":tid,"name":title,"content":content,"status":1,
                          "entities_id":0,"is_deleted":0})
        return tid
    def read_ticket(self,tid):
        return copy.deepcopy(next(x for x in self.rows if x["id"]==tid)),[]


class GLPIPreflightTests(unittest.TestCase):
    def test_create_and_replay_same_three_ids(self):
        c=MemoryClient(); batch=canonical()
        first=publish(c,batch,allow_create=True)
        self.assertEqual(c.posts,3)
        self.assertEqual(publish(c,batch,allow_create=False),first)
        self.assertEqual(publish(c,batch,allow_create=True),first)
        self.assertEqual(c.posts,3)
        self.assertEqual(len({x["ticket_id"] for x in first["tickets"]}),3)
        self.assertFalse(first["production_authorized"])

    def test_invalid_last_case_before_any_write(self):
        for mutation in ("duplicate","foreign_hash","duplicate_evidence","foreign_policy"):
            with self.subTest(mutation=mutation):
                c=MemoryClient(); batch=canonical()
                if mutation=="duplicate": batch["cases"][2]=copy.deepcopy(batch["cases"][0])
                elif mutation=="foreign_hash": batch["cases"][2]["evidence"][0]["payload_hash"]="0"*64
                elif mutation=="duplicate_evidence": batch["cases"][2]["evidence"][0]["evidence_id"]=batch["cases"][0]["evidence"][0]["evidence_id"]
                else: batch["cases"][2]["policy"]="ALLOW"
                with self.assertRaises(ValueError): publish(c,batch,allow_create=True)
                self.assertEqual(c.posts,0)

    def test_existing_last_ticket_conflict_before_any_write(self):
        for mutation in ("duplicate","content","status"):
            with self.subTest(mutation=mutation):
                c=MemoryClient(); batch=canonical()
                title,content,_=project(batch["cases"][2])
                c.create_once(title,content)
                if mutation=="duplicate": c.create_once(title,content)
                elif mutation=="content": c.rows[0]["content"]="foreign"
                else: c.rows[0]["status"]=2
                before=c.posts
                with self.assertRaises(ValueError): publish(c,batch,allow_create=True)
                self.assertEqual(c.posts,before)

    def test_missing_readback_does_not_create(self):
        c=MemoryClient()
        with self.assertRaises(ValueError): publish(c,canonical(),allow_create=False)
        self.assertEqual(c.posts,0)


if __name__=="__main__": unittest.main()
