"""Offline LAB tests. Controlled responses here must never appear in the experiment."""
import copy
from collections import Counter
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import gamma_focus as mod
from gamma_cmdb_controls import EXTRA, recommend


class Focus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["INPUT"])
        cls.rev = "4"*40
        cls.cases, cls.screens, cls.baseline = mod.references(cls.folder)
        cls.assets = {r["run_id"]: r["asset_id"] for f in ("datacenter.json", "expanded.json")
                      for r in mod.read(cls.folder/f)["scenarios"]}
        cls.questions = {r: mod.questions(cls.screens, r) for r in mod.ROLES}

    def test_scopes_and_negative_windows(self):
        added = []
        for c in self.cases.values():
            signals = c["wire"]["signals"]
            asset = self.assets[c["run_id"]]
            rule = recommend(asset, signals)
            if not signals:
                self.assertEqual(rule, {"state":"ABSTAIN", "guide":None})
                continue
            self.assertEqual(rule, {"state":"SRE_GUIDE", "guide":c["wire"]["choices"][c["target"]]})
            if self.baseline["runs"][c["run_id"]]["triage"]["state"] == "MANUAL":
                added.append(c["scenario_id"])
            self.assertEqual(recommend("UNKNOWN",signals), {"state":"MANUAL", "guide":None})
            a,b = [next(x for x in signals.values() if x["phase"] == p) for p in ("baseline","incident")]
            for bad in ({"a":a}, {"b":b}, {"a":a,"b":b,"c":b}, {"a":a,"b":dict(b, unit="other")},
                        {"a":dict(a, unit="other"), "b":dict(b, unit="other")}, {"a":a,"b":dict(b, metric="other")},
                        {"a":a,"b":dict(b, at=a["at"])}, {"a":a,"b":dict(b, value=a["value"])},
                        {"a":a,"b":dict(b, value=True)}, {"a":a,"b":dict(b, value=float("nan"))},
                        {"a":dict(a,value=b["value"]), "b":dict(b,value=a["value"])}):
                self.assertEqual(recommend(asset,bad), {"state":"ABSTAIN","guide":None})
        self.assertEqual(sorted(added),sorted(EXTRA.values()))

    def test_no_case_label_or_answer_in_requests(self):
        for role, qs in self.questions.items():
            self.assertEqual(len(qs),130)
            self.assertEqual(Counter(len(q[0]["measurements"]) for q in qs.values()), {0:1,1:43,2:86})
            for k,c in self.cases.items():
                if not c["target"]:
                    continue
                full,rot,partial = [qs[mod.digest([k,m])][0] for m in mod.MODES]
                self.assertEqual(full["checks"],partial["checks"])
                self.assertEqual(full["measurements"],rot["measurements"])
                self.assertEqual(full["context"],rot["context"])
                self.assertEqual(set(full["checks"].values()), set(rot["checks"].values()))
                self.assertTrue(all(rot["checks"][i] != t for i,t in full["checks"].items()))
                for w in (full,rot,partial):
                    self.assertEqual(set(w), {"measurements","checks","context"})
                    for private in (k,c["scenario_id"],c["binding_sha256"],c["run_id"],c["target"]):
                        self.assertNotIn(private, str(w))
        self.assertNotEqual(self.questions["ANALYST"],self.questions["CRITIC"])

    def test_empty_control_keeps_presented_aliases_even_if_cases_are_reordered(self):
        def choose(folder, screens, role, revision, questions, form=mod.MAIN):
            return {k:dict(status="RECEIVED", request=mod.digest(q[0]), answer=(
                dict(choice=q[1]["A"], signals=[], root_cause="UNKNOWN")
                if k=="empty" else {"abstain":True})) for k,q in questions.items()}
        selected = mod.empty_key(self.screens)
        self.assertEqual(selected, min(k for k,w in self.screens.items() if not w["signals"]))
        for role, qs in self.questions.items():
            payload, aliases, refs = qs["empty"]
            wire = self.screens[selected]
            self.assertEqual(refs, {})
            self.assertEqual(payload["checks"], {k:wire["choices"][v] for k,v in aliases.items()})
        cases = dict(sorted(self.cases.items(), reverse=True))
        screens = dict(reversed(list(self.screens.items())))
        with patch.object(mod,"verify",choose), patch.object(mod,"references",
                return_value=(cases, screens, self.baseline)):
            main = mod.score(self.folder, self.rev)
            trials = mod.score_trials(self.folder, self.rev, mod.ORIGINAL)
        for series in (*main["scores"].values(), *trials["trials"].values()):
            self.assertEqual(series["empty"], "UNSUPPORTED_SELECTION")
        with self.assertRaises(ValueError):
            mod.empty_key({k:v for k,v in self.screens.items() if v["signals"]})

    def test_shortlist_never_forces_a_target(self):
        for c in self.cases.values():
            if not c["target"]:
                continue
            wire=c["wire"]
            text=mod.shortlist(wire)
            self.assertEqual(len(set(text)),5)
            self.assertLessEqual(set(text),set(wire["choices"].values()))
            opaque = dict(wire,choices=dict(enumerate(reversed(list(wire["choices"].values())))))
            self.assertEqual(mod.shortlist(opaque),text)
        q=next(c["wire"] for c in self.cases.values() if c["target"])
        with self.assertRaises(ValueError):
            mod.shortlist(dict(q,choices={}))

    def test_boundaries(self):
        with self.assertRaises(ValueError):
            mod.segment(self.questions["ANALYST"],"ANALYST",1)
        with self.assertRaises(ValueError):
            mod.questions(dict(list(self.screens.items())[1:]),"ANALYST")
        with self.assertRaises(ValueError):
            mod.pinned_input(self.folder,"results.json","0"*64)
        with self.assertRaises(ValueError):
            mod.config(dict(endpoint="http://example.invalid:8000/v1/chat/completions", model="not-used"))

    def test_wire_shape_refusals_and_unknown_citations(self):
        provider=mod.config(dict(model="model",endpoint="http://127.0.0.1:18134/v1/chat/completions"))
        payload,aliases,refs=self.questions["ANALYST"]["empty"]
        reply={"choice":"A","signals":["BEFORE","DURING"],"root_cause":"UNKNOWN"}
        for args,ok in [({"content":json.dumps(reply)},True), ({"content":'{"abstain":true}'},True),
                        ({"content":'{"abstain":1}'},False), ({"content":'{"abstain":true,"abstain":true}'},False),
                        ({"content":json.dumps(reply),"tool_calls":[1]},False),
                        ({"content":json.dumps(dict(reply,choice="F"))},False)]:
            response=MagicMock()
            response.open.return_value.__enter__.return_value.read.return_value=json.dumps(
                dict(model="model",choices=[dict(message=args,finish_reason="stop")])).encode()
            with patch.object(mod,"build_opener",return_value=response):
                raw,status=mod.transport(provider,payload)
            self.assertEqual(status,"RECEIVED" if ok else "REJECTED")
            if raw==reply:
                self.assertEqual(mod.canonical(raw,status,aliases,refs)["signals"],["?","?"])

    def test_shards_reject_cross_role_missing_and_forged_records(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"blind.json").write_bytes((self.folder/"blind.json").read_bytes())
            def attest(port,model,sha):
                return dict(model=model, manifest_sha256=sha, expected_digest=sha,
                            full_digest_preconfigured=True, engine_version="0.11.4")
            def respond(provider,payload,form):
                return {"abstain":True},"RECEIVED"
            with patch.object(mod,"attest",attest),patch.object(mod,"transport",respond):
                mod.collect(path,"ANALYST",0,self.rev)
            file=path/mod.stamp("ANALYST",0)
            original=mod.read(file)
            args=(path,self.screens,"ANALYST",self.rev,self.questions["ANALYST"])
            self.assertEqual(len(mod.verify(*args)),130)
            for change in (lambda r:r.update(role="CRITIC"), lambda r:r.update(complete=False),
                           lambda r:r.update(action_authorized=True),lambda r:r["receipts"].pop("empty"),
                           lambda r:r["receipts"]["empty"].update(answer={}),
                           lambda r:r["attestation"].update(expected_digest="bad")):
                new=copy.deepcopy(original)
                change(new)
                mod.save(file,new)
                with self.assertRaises(ValueError):
                    mod.verify(*args)

    def test_protocol_isolation(self):
        p0,s0,h0=mod.contract(mod.MAIN)
        p1,s1,h1=mod.contract("reversed")
        p2,s2,h2=mod.contract("single")
        self.assertEqual(p0,p1)
        self.assertEqual(s0["anyOf"],list(reversed(s1["anyOf"])))
        self.assertEqual(len({h0,h1,h2}),3)
        self.assertNotEqual(p1,p2)
        self.assertIn("SKIP",s2["properties"]["choice"]["enum"])
        with self.assertRaises(ValueError):
            mod.metadata(self.screens,"CRITIC",0,self.rev,"reversed")
        with self.assertRaises(ValueError):
            mod.contract("unknown")

    def test_skip_requires_no_claim_and_no_citations(self):
        provider=mod.config(dict(model="model",endpoint="http://127.0.0.1:18134/v1/chat/completions"))
        payload=self.questions["ANALYST"]["empty"][0]
        skip=dict(choice="SKIP",signals=[],root_cause="UNKNOWN")
        for raw,ok in [(skip,True),(dict(skip,signals=["BEFORE"]),False),
                       (dict(skip,root_cause="DNS"),False),({"abstain":True},False)]:
            response=MagicMock()
            response.open.return_value.__enter__.return_value.read.return_value=json.dumps(
                dict(model="model",choices=[dict(message={"content":json.dumps(raw)},finish_reason="stop")])).encode()
            with patch.object(mod,"build_opener",return_value=response):
                answer,status=mod.transport(provider,payload,"single")
            self.assertEqual((answer,status),({"abstain":True},"RECEIVED") if ok else (None,"REJECTED"))

    def test_perfect_and_wrong_answers_remain_separate(self):
        def oracle(folder,screens,role,revision,qs):
            replies={"empty":dict(answer={"abstain":True},status="RECEIVED")}
            for key, c in self.cases.items():
                if not c["target"]:
                    continue
                for mode in mod.MODES:
                    qkey=mod.digest([key,mode])
                    answer={"abstain":True}
                    if mode!="partial" and c["target"] in qs[qkey][1].values():
                        answer=dict(choice=c["target"],signals=sorted(c["required"]),root_cause="UNKNOWN")
                        if role=="ANALYST" and mode=="rotation":
                            answer["signals"].pop()
                    replies[qkey]=dict(answer=answer,status="RECEIVED")
            return replies
        with patch.object(mod,"verify",oracle):
            result=mod.score(self.folder,self.rev)
        self.assertEqual(result["controls"],dict(SRE_GUIDE=43,partial_blocked=43,empty_blocked=43))
        self.assertEqual(result["matched"],0)
        self.assertEqual(result["scores"]["ANALYST"]["rotation"]["SIGNAL_MISMATCH"],result["in_five"])
        self.assertEqual(result["scores"]["CRITIC"]["stable"],result["in_five"])
        self.assertEqual(result["scores"]["CRITIC"]["partial"],{"EXPECTED_ABSTENTION":43})
        self.assertEqual(result["scores"]["ANALYST"]["prior"].get("ALIGNED",0),0)
        self.assertEqual(result["scores"]["CRITIC"]["prior"]["ALIGNED"],12)
        self.assertFalse(result["action_authorized"])
        self.assertEqual(mod.render(self.folder,result).count('id="focus-data"'),1)


if __name__=="__main__":
    unittest.main()
