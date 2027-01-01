"""Offline regression for the paired LAB assessment. Stubs never enter a campaign."""
import copy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gamma_cmdb_blind as lab


class PairedReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["INPUT"])
        cls.rev = "4"*40
        cls.cases, cls.screens = lab.inputs(cls.folder)
        cls.full = next(k for k, c in cls.cases.items() if c["target"])
        cls.masked = next(k for k, c in cls.cases.items() if not c["target"])
        cls.records = {}
        # A transport stub exercises the entire collector with neither network nor answer key.
        def attest(port, model, sha):
            return dict(model=model, manifest_sha256=sha, expected_digest=sha,
                        full_digest_preconfigured=True, engine_version="0.11.4")
        def respond(provider, timeout, role, wire):
            assert set(wire) == {"choices", "signals"}
            return {"abstain": True}, dict(role=role, model=provider["model"], status="RECEIVED")
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab, "attest", attest), patch.object(lab, "cmdb_transport", respond):
            for role in lab.ROLES:
                path = Path(tmp)/role
                lab.collect(cls.screens, role, cls.rev, path)
                cls.records[role] = lab.read(path)

    def test_blind_catalog(self):
        for role in lab.ROLES:
            screens = []
            for key, wire in self.screens.items():
                b, choices, refs = lab.aliases(key, wire, role)
                self.assertEqual(len(b["choices"]), 59)
                self.assertEqual({choices[a]: t for a, t in b["choices"].items()}, wire["choices"])
                self.assertEqual({refs[a]: t for a, t in b["signals"].items()}, wire["signals"])
                self.assertNotIn(self.cases[key]["scenario_id"], str(b))
                self.assertNotIn(self.cases[key]["run_id"], str(b))
                screens.append(lab.digest(b))
            self.assertEqual(len(set(screens)), 44)  # 43 full windows, one repeated blank control
        self.assertNotEqual(*(lab.aliases(self.full, self.screens[self.full], r)[0] for r in lab.ROLES))

    def test_private_context_rejected(self):
        for attack in ("target", "run_id", "review", "guide"):
            wire = dict(self.screens[self.full], **{attack: "private"})
            with self.assertRaises(ValueError):
                lab.aliases(self.full, wire, "CRITIC")
        wire = copy.deepcopy(self.screens[self.full])
        next(iter(wire["signals"].values()))["scenario_id"] = "private"
        with self.assertRaises(ValueError):
            lab.aliases(self.full, wire, "ANALYST")

    def test_aggregate_distinguishes_missing_invalid_blanks_and_excess(self):
        records = copy.deepcopy(self.records)
        for key, status, a in [(self.full, "UNAVAILABLE_OR_INVALID", None), (self.masked, "REJECTED", {})]:
            entry = records["ANALYST"]["receipts"][key]
            del entry["sha256"]
            entry.update(answer=a, status=status)
            entry["sha256"] = lab.digest(entry)
        summary = lab.score(self.cases, records, self.rev)
        self.assertEqual(summary["scores"]["ANALYST"]["full"], {"NOT_RUN": 1, "EXCESS_ABSTENTION": 42})
        self.assertEqual(summary["scores"]["ANALYST"]["masked"], {"INVALID": 1, "EXPECTED_ABSTENTION": 42})
        self.assertEqual(summary["received"], 170)
        self.assertEqual(len(summary["review_queue"]), 43)
        self.assertEqual(summary["paired_checks"], 0)

    def test_reject_substitutions(self):
        for fn in (lambda r: r.update(role="CRITIC"), lambda r: r.update(complete=False),
                   lambda r: r.update(revision="0"*40), lambda r: r.update(action_authorized=True),
                   lambda r: r["attestation"].update(manifest_sha256="0"*64),
                   lambda r: r["receipts"].pop(self.full),
                   lambda r: r["receipts"].update({self.full: r["receipts"][self.masked]}),
                   lambda r: r["receipts"][self.full].update(answer={"choice": "bogus"})):
            r = copy.deepcopy(self.records["ANALYST"])
            fn(r)
            with self.assertRaises(ValueError):
                lab.verify_role(r, self.screens, "ANALYST", self.rev)

    def test_no_output_repair(self):
        row = self.cases[self.full]
        _, choices, refs = lab.aliases(self.full, row["wire"], "ANALYST")
        selected, = [k for k, v in choices.items() if v == row["target"]]
        answer = dict(choice=selected, signals=[k for k, v in refs.items() if v in row["required"]], root_cause="UNKNOWN")
        from gamma_rag_score import cmdb_verdict
        for changes, verdict in [({}, "ALIGNED"), (dict(signals=[answer["signals"][0]]), "SIGNAL_MISMATCH"),
                                 (dict(choice="not in the catalog"), "INVALID"),
                                 (dict(root_cause="UNPROVEN"), "UNSUPPORTED_CAUSE")]:
            mapped = lab.canonical(dict(answer, **changes), "RECEIVED", choices, refs)
            self.assertEqual(cmdb_verdict(row, mapped), verdict)

    def test_no_mixing_in_blind_pair(self):
        altered = copy.deepcopy(self.cases)
        altered[self.masked]["binding_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            lab.score(altered, self.records, self.rev)

    def test_scoped_runbooks_without_labels_or_model_answers(self):
        rules, _ = lab.scoped_guidance()
        power = dict(metric="outlet_power_watts", unit="watts")
        measures = dict(a=dict(power, phase="baseline", value=310, at="2026-01-01T08:59:30Z"),
                        b=dict(power, phase="incident", value=0, at="2026-01-01T09:00:00Z"))
        def state(signals):
            return lab.triage("NODE-CI-ENT-PDU-PAR", signals, rules)["state"]
        self.assertEqual(state(measures), "SRE_GUIDE")
        self.assertEqual(lab.triage("NODE-CI-ENT-POD-PAY", measures, rules)["state"], "MANUAL")
        for bad in ({}, {"a":measures["a"]}, dict(measures, c=measures["a"])):
            self.assertEqual(state(bad), "ABSTAIN")
        for change in (dict(value=310), dict(unit="bytes"), dict(value=True), dict(metric="host_health"),
                       dict(at="2025-01-01T09:00:00Z")):
            self.assertEqual(state(dict(measures, b=dict(measures["b"], **change))), "ABSTAIN")

    def test_recovery_never_replaces_rejected_or_wrong_answers(self):
        originals = {r:lab.original(self.folder,r) for r in lab.ROLES}
        self.assertFalse(lab.missing(originals["ANALYST"], self.screens, "ANALYST"))
        before = originals["CRITIC"]
        key, = lab.missing(before, self.screens, "CRITIC")
        calls = []
        def respond(provider, timeout, role, wire):
            calls.append(wire)
            return {"abstain": True},dict(role=role,model=provider["model"],status="RECEIVED")
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab, "attest", return_value=before["attestation"]), patch.object(lab, "cmdb_transport", respond):
            path = Path(tmp)/"retry.json"
            lab.collect(self.screens, "CRITIC", self.rev, path, previous=before)
            retry = lab.read(path)
        self.assertEqual(calls, [lab.aliases(key, self.screens[key], "CRITIC")[0]])
        s = lab.score(self.cases, originals, self.rev, retries={"CRITIC":retry})
        self.assertEqual(s["unavailable"],0)
        self.assertEqual(s["runs"][self.cases[key]["run_id"]]["full"]["CRITIC"]["verdict"], "EXCESS_ABSTENTION")
        self.assertEqual(before["receipts"][key]["status"], "UNAVAILABLE_OR_INVALID")
        self.assertEqual(s["scores"]["ANALYST"]["masked"]["UNSUPPORTED_CAUSE"],43)
        lab.guard(self.cases, s, self.folder)
        self.assertEqual(s["operator_controls"], {"SRE_GUIDE":36, "MANUAL":7, "ABSTAIN":43})
        html = lab.render(self.folder, self.cases, s)
        self.assertEqual(html.count('id="blind"'),1)
        self.assertNotIn("@@GAMMA_CASES@@", html)
        invalid = dict(retry, retry_of="0"*64)
        with self.assertRaises(ValueError):
            lab.score(self.cases, originals, self.rev, retries={"CRITIC":invalid})
        another = next(k for k in before["receipts"] if k != key)
        retry["receipts"][another] = before["receipts"][another]
        with self.assertRaises(ValueError):
            lab.score(self.cases, originals, self.rev, retries={"CRITIC":retry})
