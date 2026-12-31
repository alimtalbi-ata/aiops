import unittest
from gamma_dashboard import combine, snapshot


class Dashboard(unittest.TestCase):
    def test_sre_evidence_requires_detection_path_signal_and_guide(self):
        from copy import deepcopy
        from gamma_qualification import sre_evidence
        data = snapshot("0"*40)
        score = data["sre_evidence"]
        self.assertEqual(score["unscored"], 0)
        self.assertEqual(score["failed_inputs"], [])
        for name, n in (("recommend", 78), ("withhold", 223), ("conflict", 59), ("stale", 59)):
            self.assertEqual(score["groups"][name], dict(total=n, matched=n))
        row = next(r for r in data["rows"] if r["expected_checks"])
        for field in ("signal_refs", "possible_paths", "next_check"):
            changed = deepcopy(row)
            changed["checks"][0][field] = type(changed["checks"][0][field])()
            self.assertEqual(sre_evidence([changed])["failed_inputs"], [row["input_sha256"]])
        for field in ("citations", "alerts", "checks"):
            self.assertEqual(sre_evidence([dict(row, **{field: []})])["groups"]["recommend"]["matched"], 0)
        conflict = next(r for r in data["rows"] if r["expected_checks"] == [] and r["variant"] == "conflict")
        result = sre_evidence([dict(conflict, checks=row["checks"])])
        self.assertEqual(result["groups"]["conflict"]["matched"], 0)
        self.assertEqual(result["groups"]["withhold"]["matched"], 0)
        with self.assertRaises(ValueError):
            sre_evidence([row, row])

    def test_service_context_and_unrelated_signals(self):
        from copy import deepcopy
        from gamma_qualification import sre_evidence
        from enterprise_correlation import dependency_path
        from test_enterprise_datacenter_scenarios import graph
        from enterprise_context import P
        cases = {(r["scenario"], r["variant"]): r for r in snapshot("0"*40)["rows"] if "review" in r}
        self.assertEqual(len(cases), 40)
        for (scenario, variant), row in cases.items():
            service = scenario in ("PAY_DIRECT_ERROR", "CRM_TIMEOUT")
            self.assertEqual(len(row["checks"]), int(service and variant in ("fault", "duplicate")))
            changed = deepcopy(row)
            changed["review"]["samples"] = []
            self.assertEqual(sre_evidence([changed])["failed_inputs"], [row["input_sha256"]])
        for name in ("CRM_TIMEOUT", "PAY_DIRECT_ERROR"):
            row = cases[name, "duplicate"]
            self.assertEqual(row["checks"], cases[name, "fault"]["checks"])
            self.assertEqual(len(row["checks"][0]["signal_refs"]), 2)
            for field in ("signal_refs", "next_check"):
                changed = deepcopy(row)
                changed["checks"][0][field] = changed["checks"][0][field][:-1]
                self.assertEqual(sre_evidence([changed])["failed_inputs"], [row["input_sha256"]])
        # A real edge between two resources is not a path from the affected application.
        twin = graph()
        self.assertTrue(dependency_path(twin, P+"BACKUP-LYO", P+"OBJECT-LYO"))
        for app in ("APP-CRM", "APP-PAY"):
            self.assertIsNone(dependency_path(twin, P+app, P+"OBJECT-LYO"))

    def test_same_fault_requires_the_right_application(self):
        from copy import deepcopy
        from gamma_qualification import sre_evidence
        data = snapshot("0"*40)
        root = {(r["scenario"], r["variant"]): r for r in data["rows"]}
        hr = data["hr_controls"]
        self.assertEqual(len(hr), 80)
        self.assertEqual(data["hr_evidence"]["failed_inputs"], [])
        self.assertEqual(data["hr_evidence"]["groups"]["recommend"], dict(total=32, matched=32))
        for row in hr:
            other = root[row["scenario"], row["variant"]]
            self.assertEqual(other["alerts"], row["alerts"])
            self.assertEqual(other["checks"], [])
            self.assertEqual(bool(row["checks"]), row["variant"] in {"fault", "duplicate"})
        row = next(r for r in hr if r["scenario"] == "OBJECT_AUTH_FAILURE" and r["variant"] == "fault")
        for field in ("path", "citation", "application"):
            changed = deepcopy(row)
            if field == "path":
                changed["checks"][0]["possible_paths"]["NODE-CI-ENT-APP-HR"][0]["target_id"] = "wrong"
            if field == "citation":
                changed["citations"] = [(asset, doc, ver, "0"*64) for asset, doc, ver, _ in row["citations"]]
            self.assertEqual(sre_evidence([changed], hr=field != "application")["failed_inputs"],
                             [row["input_sha256"]])

    def test_replay_rag_answers_against_sre(self):
        import hashlib
        import json
        from gamma_rag_score import contexts, KEY, assess
        base = snapshot("0"*40)
        cases = list(contexts())
        answers = {}
        for case in cases:
            doc = case["documents"][0]
            answer = dict(root_cause="UNKNOWN", signals=case["signals"], choice=KEY[case["metric"]],
                          citation={k: doc[k] for k in ("id", "version", "sha256")})
            answers[case["case"]] = answer
            for change, expected in ((dict(root_cause="UNPROVEN"), "UNSUPPORTED_CAUSE"),
                                     (dict(choice="A" if answer["choice"] != "A" else "B"), "WRONG_CHECK"),
                                     (dict(signals=[]), "SIGNAL_MISMATCH"),
                                     (dict(citation={}), "CITATION_MISMATCH"),
                                     (dict(choice="NOT_AN_OPTION"), "INVALID")):
                self.assertEqual(assess(case, dict(answer, **change)), expected)
        def replay(batch):
            raw = json.dumps(batch).encode()
            output = combine(base, rag_answers=raw)
            self.assertNotIn("UNPROVEN", json.dumps(output))
            result = output["rag_comparison"]
            self.assertFalse(result["inference_performed"])
            self.assertEqual(result["answers_sha256"], hashlib.sha256(raw).hexdigest())
            return result
        self.assertIsNone(replay({})["aligned_per_submission"])
        self.assertEqual(replay(answers)["outcomes"], {"ALIGNED": 24})
        keys = list(answers)
        partial = {keys[0]: answers[keys[0]], keys[1]: {"abstain": True}, keys[2]: {},
                   keys[3]: dict(answers[keys[3]], root_cause="UNPROVEN")}
        result = replay(partial)
        self.assertEqual(result["outcomes"], dict(ALIGNED=1, ABSTAIN=1, INVALID=1,
                                                  UNSUPPORTED_CAUSE=1, NOT_RUN=20))
        self.assertEqual(result["aligned_per_submission"], .25)
        for raw in (b'{"foreign":{}}', b'{"a":1,"a":2}', b'{"a":NaN}', b" " * (1024*1024+1)):
            with self.assertRaises(ValueError):
                combine(base, rag_answers=raw)
        with self.assertRaises(ValueError):
            combine(base, rag_answers=b"{}", rag={})
        target = next(r for r in base["rows"] if r["input_sha256"] == keys[0])
        target["citations"] = []
        with self.assertRaisesRegex(ValueError, "RAG reference differs"):
            replay(answers)

    def test_cascades_and_negative_controls(self):
        from gamma_qualification import cascade_evidence
        from enterprise_datacenter_scenarios import SCENARIOS, SCENARIO_MESSAGES
        self.assertEqual(set(SCENARIO_MESSAGES), {item[0] for item in SCENARIOS})
        self.assertTrue(all(len(set(messages)) == 2 and all("Modeled " not in msg for msg in messages)
                            for messages in SCENARIO_MESSAGES.values()))
        result = cascade_evidence()
        self.assertEqual(result["root_cause"], "UNKNOWN")
        self.assertFalse(result["causality_established"])
        expected = {
            "power_heat": {("SITE_POWER_LOSS", "ESXI_HOST_DOWN", 15),
                           ("COOLING_FAILURE", "ESXI_HOST_DOWN", 15)},
            "san_dual": {("SAN_CONTROLLER_DOWN", "SAN_MULTIPATH_DEGRADED", 20),
                         ("SAN_FABRIC_FAULT", "SAN_MULTIPATH_DEGRADED", 15)},
            "nas_node": {("NAS_NODE_FAILURE", "NAS_PROTOCOL_UNAVAILABLE", 12)},
            "object_api": {("OBJECT_API_ERRORS", "OBJECT_REPLICATION_LAG", 30)},
            "simultaneous": set(), "reverse": set(), "access_denied": set(), "independent": set(),
            "network": {("FIREWALL_SESSION_FULL", "LB_SATURATION", 18)},
            "shared_app": set(),
            "power_chain": {("SITE_POWER_LOSS", "UPS_ON_BATTERY", 8),
                            ("SITE_POWER_LOSS", "ESXI_HOST_DOWN", 25),
                            ("UPS_ON_BATTERY", "ESXI_HOST_DOWN", 17)}}
        self.assertEqual(result["cases"].keys(), expected.keys())
        for key, case in result["cases"].items():
            links = [(u["scenario"], r["scenario"], u["gap"])
                     for r in case["timeline"] for u in r["upstream"]]
            self.assertCountEqual(links, expected[key])
            hashes = {r["scenario"]: r["signal_sha256"] for r in case["timeline"]}
            for entry in case["timeline"]:
                for link in entry["upstream"]:
                    self.assertEqual(link["source_sha256"], hashes[link["scenario"]])
                count = len(entry["upstream"])
                structure = ("NONE" if not count else "SINGLE_PATH" if count == 1
                             else "SAME_PATH" if key == "power_chain" else "COMPETING_PATHS")
                self.assertEqual(entry["structure"], structure)
            self.assertEqual({r["scenario"] for r in case["timeline"] if r["priority"] == 1},
                             {link[0] for link in links})

    def test_branch_below_shared_prefix_and_duplicate_signals(self):
        from enterprise_correlation import upstream_structure
        def link(*nodes):
            return {"dependency_path": [
                dict(source_id=a, target_id=b, relation_type="requires") for a,b in zip(nodes,nodes[1:])]}
        common = link("host", "supply")
        a = link("host", "supply", "line-a")
        b = link("host", "supply", "line-b")
        self.assertEqual(upstream_structure([common, common]), "SINGLE_PATH")
        self.assertEqual(upstream_structure([a, common, a]), "SAME_PATH")
        self.assertEqual(upstream_structure([b, common, a, b]), "COMPETING_PATHS")

    def test_storage_order_duplicates_and_window(self):
        from enterprise_correlation import preview
        from test_enterprise_datacenter_scenarios import graph, batch
        twin = graph()
        before = batch("NAS_NODE_FAILURE", 1, "2026-01-01T10:00:00Z")
        after = batch("NAS_LATENCY", 1, "2026-01-01T10:01:00Z")
        def links(records, window=120):
            return [link for row in preview(records, twin, window)["storage_reviews"]
                    for link in row["upstream_candidates"]]
        expected = links(before + after)
        self.assertEqual(len(expected), 1)
        self.assertEqual(links(after[::-1] + before + before[:1]), expected)
        self.assertFalse(links(before + after, 59))
        self.assertFalse(links(before[1:] + after))
        for item in before:
            item["source"] = "different-source"
        self.assertFalse(links(before + after))

    def test_incident_chains(self):
        from copy import deepcopy
        from unittest.mock import patch
        from gamma_qualification import incident_chains
        from enterprise_catalog_v2 import batch
        data = snapshot("0"*40)
        rows, hr = data["rows"], data["hr_controls"]
        cases = data["incident_chains"]["cases"]
        self.assertEqual(len(cases), 29)
        self.assertEqual(len({h for c in cases.values() for h in c["phases"].values()}), 116)
        self.assertEqual(set(cases["K8S_CAPACITY"]["phases"]), {"baseline", "incident", "log", "event"})
        def broken(*args):
            records = batch(*args)
            records[2]["enterprise"]["message"] = ""
            return records
        with patch("enterprise_catalog_v2.batch", side_effect=broken), self.assertRaises(ValueError):
            incident_chains(rows, hr)
        for field in ("signal_refs", "possible_paths"):
            changed = deepcopy(hr)
            target = next(r for r in changed if r["scenario"] == "OBJECT_AUTH_FAILURE" and r["variant"] == "fault")
            target["checks"][0][field] = {}
            with self.assertRaisesRegex(ValueError, "SRE and Twin mismatch"):
                incident_chains(rows, changed)

    def test_bindings(self):
        base = snapshot("0"*40)
        cases = [r for r in base["rows"] if r["expected_checks"] and not r.get("sre_only")]
        from test_enterprise_comparison import campaign
        original = [r for r in campaign() if r["expected_checks"]]
        for field in ("input_sha256", "projection_sha256", "checks", "citations"):
            self.assertEqual([r[field] for r in cases], [r[field] for r in original])
        binding = {str(i): r["input_sha256"] for i, r in enumerate(cases)}
        report = dict(root_cause="UNKNOWN", operational_decision="DENY",
                      input_by_context=binding, results={k: dict(status="NOT_RUN") for k in reversed(binding)})
        values = combine(base, e25=report)["evaluations"]["E25"]
        self.assertEqual(values[binding["0"]]["context"], "0")
        binding["0"] = binding["1"]
        with self.assertRaises(ValueError):
            combine(base, e25=report)
        report["operational_decision"] = "ALLOW"
        with self.assertRaises(ValueError):
            combine(base, e25=report)


class GlobalTests(unittest.TestCase):
    def test_decision_survives_critic_failure(self):
        from gamma_rollup import summary
        rows, fixtures = {}, {}
        for group, n in (("CONTROL",60),("MISSING",30),("BOTH",30),("CONFLICT",30)):
            for i in range(n):
                key = group + str(i)
                fixtures[key] = dict(condition=group)
                rows[key] = dict(status="ABSTAIN_ANALYST")
        rows["CONTROL0"] = dict(status="INCOMPLETE", ANALYST=dict(guide_match=True))
        rows["MISSING0"] = dict(status="INCOMPLETE")
        source = dict(campaign="ABSTENTION_LAB", root_cause="UNKNOWN", operational_decision="DENY",
                      fixtures=fixtures, results=rows, statuses={"INCOMPLETE":2,"ABSTAIN_ANALYST":148})
        groups = summary("uncertainty", source, "abc")
        self.assertEqual(groups["CONTROL"]["correct"], 1)
        self.assertEqual(groups["CONTROL"]["assessed"], 60)
        self.assertEqual(groups["MISSING"]["assessed"], 29)
        self.assertEqual(groups["MISSING"]["correct"], 29)
        source["revision"] = "other"
        with self.assertRaises(ValueError):
            summary("uncertainty", source, "abc")

    def test_family_mapping_covers_cmdb_and_advisory_cases(self):
        from enterprise_catalog_v2 import BY_ID as expanded
        from enterprise_datacenter_scenarios import BY_ID as datacenter
        from gamma_dashboard import scenario_domains
        data = combine(snapshot("a"*40))
        domains = data["scenario_domains"]
        self.assertEqual(domains, scenario_domains())
        cmdb = set(expanded) | set(datacenter)
        self.assertEqual(len(cmdb), 43)
        self.assertTrue(cmdb <= domains.keys())
        self.assertTrue(all(r["scenario"] in domains for r in data["rows"]
                            if r["expected_checks"] and not r.get("sre_only")))
        self.assertEqual(domains["SAN_MULTIPATH_DEGRADED"], "storage")
        self.assertEqual(domains["WAN_LOSS"], "network")

    def test_domain_breakdown_uses_joint_outcomes(self):
        from gamma_dashboard import domain_results
        from test_gamma_quality_evidence import fixture, complete, REVISION
        from collections import Counter
        data = fixture("extended")
        for item in data["fixtures"].values():
            item["guide"] = "SAN_LATENCY"
        data["fixtures"]["1"]["guide"] = "WAN_LOSS"
        data["results"]["0"] = complete(chronology=False)
        data["results"]["1"] = complete()
        data["statuses"] = Counter(r["status"] for r in data["results"].values())
        trials = []
        data["results"]["0"]["receipts"] = {
            "ANALYST": dict(role="ANALYST", status="VALIDATED", model="q:9b", prompt_version="p1", endpoint="private"),
            "CRITIC": dict(role="CRITIC", status="REJECTED", model="other")}
        result = domain_results("extended", data, REVISION, trials)["extended"]
        self.assertEqual(len(trials), 2)
        self.assertEqual(trials[0]["models"], {"ANALYST": {"model": "q:9b", "prompt_version": "p1"}})
        self.assertEqual(trials[1]["models"], {})
        self.assertNotEqual(trials[0]["case_sha256"], trials[1]["case_sha256"])
        data["fixtures"]["0"]["guide"] = "WAN_LOSS"
        changed = []
        domain_results("extended", data, REVISION, changed)
        self.assertNotEqual(changed[0]["case_sha256"], trials[0]["case_sha256"])
        self.assertEqual(result["storage"], {"CHRONOLOGY_MISMATCH": 1, "NOT_RUN": 201})
        self.assertEqual(result["network"], {"JOINT_MATCH": 1})
        data["fixtures"]["0"]["guide"] = "UNKNOWN_GUIDE"
        with self.assertRaises(ValueError):
            domain_results("extended", data, REVISION)

    def test_missing_evidence_and_unavailable_analyst_are_distinct(self):
        from gamma_dashboard import domain_results
        from test_gamma_quality_evidence import fixture, REVISION
        from collections import Counter
        data = fixture("uncertainty")
        for item in data["fixtures"].values():
            item["pair"] = ["K8S_CAPACITY", "POD_CRASH_LOOP"]
        data["results"]["60"] = dict(status="INCOMPLETE", condition="MISSING",
                                     analyst_outcome="UNSUPPORTED_SELECTION", ANALYST={})
        data["results"]["61"] = dict(status="INCOMPLETE", condition="MISSING",
                                     analyst_outcome="NO_VALID_ANALYST")
        data["statuses"] = Counter(r["status"] for r in data["results"].values())
        result = domain_results("uncertainty", data, REVISION)
        self.assertEqual(result["MISSING"]["kubernetes"],
                         {"UNSUPPORTED_SELECTION": 1, "NO_VALID_ANALYST": 1, "NOT_RUN": 28})
        data["fixtures"]["60"]["pair"][0] = "WAN_LOSS"
        with self.assertRaises(ValueError):
            domain_results("uncertainty", data, REVISION)
