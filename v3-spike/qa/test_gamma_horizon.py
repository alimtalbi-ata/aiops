"""Offline checks. A stubbed provider is used only in temporary test directories."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import gamma_horizon as app
from gamma_horizon_cases import catalog, rules, batches
from gamma_scenario_guides import GUIDES
from gamma_lab_guides import SERVICE_TEXT
from ingestion_demo import ingest
from enterprise_context import digest


class Horizon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = catalog()
        cls.public = {r["key"]:r["wire"] for r in cls.rows if r["group"]=="E10"}

    def test_scopes_and_thresholds(self):
        index = {(r["resource"],r["metric"]):r for r in rules()}
        self.assertEqual(len(index),59)
        scopes = set()
        for row in self.rows:
            a,b = row["sample"]["signals"][:2]
            key = a["resource"],a["metric"]
            scopes.add(key)
            rule = index[key]
            self.assertEqual(rule["guide"],SERVICE_TEXT.get(row["label"],GUIDES[row["label"]]))
            self.assertEqual(rule["unit"],a["unit"])
            self.assertEqual(rule["unit"],b["unit"])
            self.assertTrue(b["value"]<=rule["threshold"]<a["value"] if rule["low"]
                            else a["value"]<rule["threshold"]<=b["value"])
            for p in rule["paths"]:
                self.assertEqual(p["nodes"][-1],key[0])
                self.assertEqual(len(p["nodes"]),len(p["edges"])+1)
        self.assertEqual(scopes,set(index))

    def test_nearby_does_not_invent_application_paths(self):
        from gamma_rag_score import cmdb_graph
        graph=cmdb_graph(True)
        edges=set(graph.edges)
        visible=[r for r in rules() if not r["paths"]]
        self.assertEqual(len(visible),5)
        self.assertEqual(sum(bool(r["nearby"]) for r in rules()),5)
        count=0
        for rule in visible:
            self.assertTrue(rule["nearby"])
            root=rule["resource"]
            for link in rule["nearby"]:
                if link["kind"]=="access":
                    count+=1
                    self.assertIn((link["user"], root, "uses_device"),edges)
                    self.assertIn((link["user"],link["group"],"member_of"),edges)
                    self.assertIn((link["group"],link["application"],"uses"),edges)
                else:
                    self.assertEqual(link["kind"],"requires")
                    self.assertIn(root,(link["source"],link["target"]))
                    self.assertIn((link["source"],link["target"],"requires"),edges)
        self.assertEqual(count,3)

    def test_real_generator_deduplication(self):
        for _,batch in batches():
            normal=ingest(batch)
            replay=ingest([*batch,batch[0]])
            self.assertEqual(normal["incidents"],replay["incidents"])
            self.assertEqual((replay["ingestion"]["received"],replay["ingestion"]["unique"]),(5,4))
            altered=dict(batch[0],severity="warning" if batch[0]["severity"]=="critical" else "critical")
            with self.assertRaises(ValueError):
                ingest([*batch,altered])

    def test_separation_and_rotation(self):
        self.assertEqual(digest(self.public),app.INPUT)
        self.assertEqual(sum(len(x["signals"]) for x in self.public.values()),64)
        self.assertEqual(sum(len(x["sample"]["signals"]) for x in self.rows),204)
        old={r["label"] for r in self.rows if r["group"]!="E10"}
        self.assertEqual(len(old),43)
        self.assertFalse(old.intersection(r["label"] for r in self.rows if r["group"]=="E10"))
        for role in app.ROLES:
            q=app.questions(self.public,role)
            for key,wire in self.public.items():
                full,rot,partial=[q[digest([key,m])][0] for m in app.focus.MODES]
                self.assertEqual(len(full["checks"]),5)
                self.assertEqual(full["checks"],partial["checks"])
                self.assertEqual(set(full["checks"].values()), set(rot["checks"].values()))
                self.assertTrue(all(rot["checks"][k]!=v for k,v in full["checks"].items()))
                self.assertEqual(full["measurements"],rot["measurements"])
                self.assertEqual(len(partial["measurements"]),1)
                self.assertEqual(full["context"],rot["context"])
                self.assertEqual(full["context"],partial["context"])
                self.assertEqual(len(full["context"]),2)
                for prompt in (full,rot,partial):
                    self.assertEqual(set(prompt),{"checks","measurements","context"})
                    for name,value in {**prompt["measurements"],**prompt["context"]}.items():
                        self.assertEqual(set(value),{"phase","at","message"} if name in ("EVENT","LOG")
                                         else {"phase","at","metric","value","unit"})
                    for name in ("scenario_id","source_hashes","NODE-CI-",key):
                        self.assertNotIn(name,str(prompt))
                    for r in self.rows:
                        self.assertNotIn(r["label"],str(prompt))
            segments=[set(app.focus.segment(q,role,i)) for i in range(app.focus.PARTS[role])]
            self.assertEqual(sum(map(len,segments)),48)
            self.assertEqual(set.union(*segments),set(q))

    def test_corrupt_input(self):
        altered=copy.deepcopy(self.public)
        altered.pop(next(iter(altered)))
        with self.assertRaises(ValueError):
            app.questions(altered,"ANALYST")
        with self.assertRaises(ValueError):
            app.questions(self.public,"FOREIGN")

    def test_grading_and_receipt_integrity(self):
        def fake_attestation(port,model,sha):
            return dict(model=model,manifest_sha256=sha,expected_digest=sha,
                        full_digest_preconfigured=True,engine_version="0.11.4")
        with TemporaryDirectory() as tmp:
            folder,rev=Path(tmp),"4"*40
            app.prepare(folder)
            with patch.object(app.focus,"attest",fake_attestation),patch.object(
                app.focus,"transport",return_value=({"abstain":True},"RECEIVED")):
                for r in app.ROLES:
                    for part in range(app.focus.PARTS[r]):
                        app.collect(folder,r,part,rev)
            summary=app.compare(self.rows,folder,rev)
            for item in summary["scores"].values():
                self.assertEqual(item["full"],{"EXCESS_ABSTENTION":16})
                self.assertEqual(item["partial"],{"EXPECTED_ABSTENTION":16})
                self.assertEqual(item["all_three"],0)
            with self.assertRaises(ValueError):
                app.compare(self.rows,folder,"3"*40)
            path=folder/app.focus.stamp("CRITIC",1,"single")
            original=app.read(path)
            for change in (lambda r:r.update(action_authorized=True), lambda r:r.update(part=2),
                           lambda r:r["receipts"].popitem(),lambda r:next(iter(r["receipts"].values())).update(answer={})):
                item=copy.deepcopy(original)
                change(item)
                app.save(path,item)
                with self.assertRaises(ValueError):
                    app.compare(self.rows,folder,rev)

    def test_archived_first_results_without_transport(self):
        with TemporaryDirectory() as tmp, patch.object(app.focus,"transport",side_effect=AssertionError):
            folder=Path(tmp)
            app.replay(folder,"1"*40)
            manifest=app.read(folder/"triage.json")
            study=manifest["study"]
            self.assertEqual(study["revision"],app.COLLECTION)
            self.assertEqual(manifest["revision"],"1"*40)
            self.assertEqual(study["input_sha256"],app.INPUT)
            self.assertEqual(len(study["results"]),16)
            for role in app.ROLES:
                self.assertEqual(sum(study["scores"][role]["transport"].values()),48)
            altered=app.read(app.HERE/"gamma_horizon_replay.json")
            altered["revision"]="0"*40
            with patch.object(app,"read",return_value=altered), self.assertRaises(ValueError):
                app.replay(folder,"1"*40)

    def test_offline_never_fabricates_votes(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            app.render(folder,"4"*40,False)
            data=app.read(folder/"triage.json")
            self.assertIsNone(data["study"])
            self.assertFalse(data["production_authorized"])
            self.assertEqual(data["worker_submissions"],0)
            self.assertNotIn("/*MANIFEST*/",(folder/app.PAGE).read_text())


if __name__=="__main__":
    unittest.main()
