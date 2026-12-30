"""E35 compatibility tests for stored advisory references only."""
from copy import deepcopy
import unittest

from enterprise_context import digest
from learned_decision_projection import validate_sre_projection
from sre_skill_candidate import candidate


class StoredSreTests(unittest.TestCase):
    def setUp(self):
        run = 'RUN-6E6A59E17DBB29A1'
        resource = 'NODE-CI-ENT-K8S-PAR'
        skill = candidate(resource)
        data = dict(run_id=run, reference_id=skill['id'], sha256=skill['sha256'])
        cid = 'REF-' + digest(data)
        self.ref = dict(data, citation_id=cid, resource=resource, version=1,
                        observed_evidence=False, model_reviews={
                            'ANALYST': 'APPLICABLE_CHECK', 'CRITIC': 'UNCERTAIN'})
        self.decision = dict(run_ids=[run], sre_references=[self.ref],
                             analyst=dict(candidate_id='C1', reference_ids=[cid]),
                             critic=dict(candidate_id='C1', reference_ids=[]))

    def test_legacy(self):
        validate_sre_projection({})

    def test_preserve_disagreement(self):
        before = deepcopy(self.decision)
        validate_sre_projection(self.decision)
        self.assertEqual(self.decision, before)

    def test_non_citing_candidate_requires_explicit_review(self):
        for verdict in ('UNCERTAIN', 'NOT_APPLICABLE'):
            with self.subTest(verdict=verdict):
                self.ref['model_reviews']['CRITIC'] = verdict
                validate_sre_projection(self.decision)
                del self.ref['model_reviews']['CRITIC']
                with self.assertRaises(ValueError):
                    validate_sre_projection(self.decision)
        self.decision['critic']['candidate_id'] = None
        validate_sre_projection(self.decision)
        self.decision['critic'] = None
        validate_sre_projection(self.decision)

    def test_invalid_claims(self):
        for key, value in [('observed_evidence', True), ('action_authorized', True),
                           ('run_id', 'RUN-0000000000000000'), ('version', True),
                           ('model_reviews', {'ANALYST': 'UNCERTAIN'}),
                           ('resource', 'NODE-CI-ENT-POD-PAY')]:
            with self.subTest(key=key):
                bad = deepcopy(self.decision)
                bad['sre_references'][0][key] = value
                with self.assertRaises(ValueError):
                    validate_sre_projection(bad)

    def test_duplicate_reference(self):
        self.decision['sre_references'].append(self.ref)
        with self.assertRaises(ValueError):
            validate_sre_projection(self.decision)

    def test_substituted_hash_with_matching_citation(self):
        self.ref['sha256'] = '0' * 64
        cid = 'REF-' + digest({k: self.ref[k] for k in ('run_id', 'reference_id', 'sha256')})
        self.ref['citation_id'] = cid
        self.decision['analyst']['reference_ids'] = [cid]
        with self.assertRaises(ValueError):
            validate_sre_projection(self.decision)

    def test_sqlite_readback_rejects_rehashed_invalid_reference(self):
        import json
        import sqlite3
        import tempfile
        from contextlib import closing
        from pathlib import Path
        from types import SimpleNamespace
        from gamma_ai_telemetry import decision_snapshot

        ids = ['RUN-' + c * 16 for c in 'AB']
        key = 'AI-' + 'a' * 32
        common = dict(review_id=key, run_ids=ids, state='UNKNOWN',
                      context_sha256='1' * 64, production_authorized=False,
                      operational_decision='DENY')
        record = dict(common, classification='SYNTHETIC_AI_INVOCATION_LEDGER_E23',
                      recorded_at='2026-12-26T19:39:48+00:00',
                      correlation_sha256='2' * 64, invocations=[])
        decision = dict(common, classification='SYNTHETIC_AI_DECISION_HANDOFF',
                        receipt_sha256=digest(record), action_authorized=False)
        with tempfile.TemporaryDirectory() as root:
            clock = SimpleNamespace(path=Path(root) / 'world.sqlite3')
            with closing(sqlite3.connect(clock.path)) as db:
                for table, obj in [('ai_invocation_reviews', record),
                                   ('ai_decision_handoffs', decision)]:
                    db.execute(f'CREATE TABLE {table}(review_id,payload,payload_hash)')
                    db.execute(f'INSERT INTO {table} VALUES (?,?,?)',
                               (key, json.dumps(obj), digest(obj)))
                db.commit()
                snapshot = decision_snapshot(clock, key, ids)
                self.assertFalse(snapshot['inference_performed'])
                self.assertFalse(snapshot['action_authorized'])
                decision['sre_references'] = [{'observed_evidence': True}]
                db.execute('UPDATE ai_decision_handoffs SET payload=?,payload_hash=?',
                           (json.dumps(decision), digest(decision)))
                db.commit()
                with self.assertRaises(ValueError):
                    decision_snapshot(clock, key, ids)

    def test_restored_no_sre_requires_original_scenario_owners(self):
        import json
        import tempfile
        import threading
        from contextlib import closing
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from ai_invocation_ledger import InvocationLedger
        from http_demo import server
        from test_dual_model_advisory import provider

        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as restored:
            source = InvocationLedger(root)
            history = seed_scope(source.clock)
            ids = history["run_ids"]
            with provider("fixture-a", "ANALYST") as (a, _), provider("fixture-c", "CRITIC") as (c, _):
                result = source.execute(history, a, c)
            key = result["review_id"]
            valid = source.read_decision(key)["decision"]
            self.assertFalse(valid.get("sre_references"))
            self.assertEqual(valid["receipt_sha256"], result["receipt_sha256"])
            ledger = InvocationLedger(restored)
            with closing(source.clock.connect()) as src, closing(ledger.clock.connect()) as db, \
                    server(enterprise_clock=ledger.clock) as http:
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
                base = "http://127.0.0.1:%d" % http.server_port
                req = Request(base+"/api/v1/ai-decision", headers={"Origin":base,"Content-Type":"application/json"},
                              data=json.dumps(dict(review_id=key, run_ids=ids)).encode())
                try:
                    for case in ("valid", "partial", "deleted", "null", "table", "both_rehashed"):
                        with self.subTest(case=case):
                            src.backup(db)
                            batches, owners = map(json.loads, db.execute("SELECT batches,receipt FROM scenarios").fetchone())
                            if case == "partial":
                                batches.pop()
                                owners.pop()
                            if case == "both_rehashed":
                                d = deepcopy(valid)
                                item = d["observed_evidence"][0]
                                owner = next(o for o in owners if o["run_id"] == item["run_id"])
                                ref = next(e for e in owner["evidence"]
                                           if e["evidence_id"] == item["evidence_id"])
                                self.assertEqual(ref["payload_hash"], item["payload_hash"])
                                item["payload_hash"] = ref["payload_hash"] = "f"*64
                                db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=?",
                                           (json.dumps(d), digest(d)))
                            if case in ("partial", "both_rehashed"):
                                db.execute("UPDATE scenarios SET batches=?,batch_hash=?,receipt=?",
                                           (json.dumps(batches), digest(batches), json.dumps(owners)))
                            if case == "deleted": db.execute("DELETE FROM scenarios")
                            if case == "null": db.execute("UPDATE scenarios SET receipt=NULL")
                            if case == "table": db.execute("DROP TABLE scenarios")
                            db.commit()
                            before = list(db.iterdump())
                            if case == "valid":
                                self.assertEqual(ledger.read_decision(key)["decision"], valid)
                                with urlopen(req, timeout=5) as response:
                                    self.assertEqual(json.load(response)["decision"], valid)
                            else:
                                with self.assertRaises(HTTPError) as error: urlopen(req, timeout=5)
                                self.assertEqual(error.exception.code, 503)
                                self.assertEqual(json.load(error.exception)["policy"], "DENY")
                                with self.assertRaises(ValueError): ledger.read_decision(key)
                            self.assertEqual(list(db.iterdump()), before)
                finally:
                    http.shutdown()
                    thread.join(5)

    def test_restored_analyst_abstention_keeps_owner_checks(self):
        import json
        import tempfile
        import threading
        from contextlib import closing
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from ai_invocation_ledger import InvocationLedger
        from http_demo import server
        from test_dual_model_advisory import change, provider

        def abstain(payload, result):
            change(payload, result, verdict="ABSTAIN", candidate_id=None, evidence_ids=[])

        with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory() as restored:
            writer, reader = InvocationLedger(source), InvocationLedger(restored)
            history = seed_scope(writer.clock)
            ids = history["run_ids"]
            with provider("fixture-a", "ANALYST", abstain) as (a, _), provider("fixture-c", "CRITIC") as (c, calls):
                review_id = writer.execute(history, a, c)["review_id"]
                self.assertEqual(len(calls), 0)
            with closing(writer.clock.connect()) as src, closing(reader.clock.connect()) as db, \
                    server(enterprise_clock=reader.clock) as http:
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
                base = "http://127.0.0.1:%d" % http.server_port
                req = Request(base+"/api/v1/ai-decision", headers={"Origin":base,"Content-Type":"application/json"},
                              data=json.dumps(dict(review_id=review_id, run_ids=ids)).encode())
                try:
                    for case in ("valid", "missing_owner", "observed_evidence"):
                        with self.subTest(case=case):
                            src.backup(db)
                            if case == "missing_owner":
                                db.execute("UPDATE scenarios SET receipt=NULL")
                            elif case == "observed_evidence":
                                decision = json.loads(db.execute(
                                    "SELECT payload FROM ai_decision_handoffs WHERE review_id=?", (review_id,)
                                ).fetchone()[0])
                                owner = json.loads(db.execute("SELECT receipt FROM scenarios").fetchone()[0])[0]
                                decision["observed_evidence"] = [dict(
                                    owner["evidence"][0], run_id=owner["run_id"],
                                    incident_id=owner["incident_id"])]
                                db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",
                                           (json.dumps(decision), digest(decision), review_id))
                            db.commit()
                            before = list(db.iterdump())
                            if case == "valid":
                                valid = reader.read_decision(review_id)["decision"]
                                self.assertEqual(valid["state"], "UNKNOWN")
                                self.assertEqual(valid["analyst"]["verdict"], "ABSTAIN")
                                self.assertIsNone(valid["critic"])
                                self.assertEqual(valid["observed_evidence"], [])
                                with urlopen(req, timeout=5) as response:
                                    self.assertEqual(response.status, 200)
                                    out = json.load(response)
                                self.assertEqual(out["decision"], valid)
                                self.assertFalse(out["action_authorized"])
                                self.assertFalse(out["inference_performed"])
                                self.assertEqual(out["operational_decision"], "DENY")
                            else:
                                with self.assertRaises(ValueError):
                                    reader.read_decision(review_id)
                                with self.assertRaises(HTTPError) as error:
                                    urlopen(req, timeout=5)
                                self.assertEqual(error.exception.code, 503)
                                self.assertEqual(json.load(error.exception)["policy"], "DENY")
                            self.assertEqual(list(db.iterdump()), before)
                finally:
                    http.shutdown()
                    thread.join(5)

    def test_http_and_ledger_owner_binding(self):
        self._check_owner_binding(disputed=False)

    def test_restored_disputed_owner_binding(self):
        self._check_owner_binding(disputed=True)

    def _check_owner_binding(self, disputed):
        import json, tempfile, threading
        from contextlib import closing
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from ai_invocation_ledger import InvocationLedger
        from http_demo import server
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as restored:
            source = InvocationLedger(root)
            # This readback fixture starts without scenario ownership, as the
            # original historical handoff did. Restore a real campaign below.
            ids, review = scenario_fixture(source, disputed=disputed)
            ledger = InvocationLedger(restored)
            valid = source.read_decision(review)["decision"]
            self.assertEqual(valid["state"], "DISPUTED" if disputed else "CANDIDATE_ONLY")
            self.assertEqual(valid["critic"]["verdict"], "AGREE_CANDIDATE")
            if disputed:
                self.ref["model_reviews"]["CRITIC"] = "NOT_APPLICABLE"
            valid["sre_references"] = [self.ref]
            def bind(d, run):
                ref = d["sre_references"][0]
                ref["run_id"] = run
                ref["citation_id"] = "REF-" + digest({k:ref[k] for k in ("run_id","reference_id","sha256")})
                d["analyst"]["reference_ids"] = [ref["citation_id"]]
            bind(valid, ids[0])
            with closing(source.clock.connect()) as src, closing(ledger.clock.connect()) as dst:
                self.assertEqual(seed_scope(source.clock, order="dependent_first" if disputed else "dependency_first")["run_ids"], ids)
                src.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",
                            (json.dumps(valid), digest(valid), review))
                src.commit()
                src.backup(dst)
            self.assertEqual(ledger.read_decision(review)["decision"], valid)
            with closing(ledger.clock.connect()) as db, server(enterprise_clock=ledger.clock) as http:
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
                base = "http://127.0.0.1:%d" % http.server_port
                req = Request(base+"/api/v1/ai-decision", headers={"Origin":base,"Content-Type":"application/json"},
                              data=json.dumps(dict(review_id=review, run_ids=ids)).encode())
                try:
                    cases = ["valid", "opaque_legacy", "missing_sre", "missing_sre_hash",
                             "empty_sre_hash", "partial_sre", "critic_only", "candidate", "evidence", "duplicate", "swap"]
                    if disputed:
                        cases.extend(["absent", "abstain", "hash", "incident", "run_swap",
                                      "hash_swap", "omit_both"])
                    cases.extend([
                        "no_sre_valid", "no_sre_hash",
                        "no_sre_incident", "no_sre_run_swap",
                        "no_sre_omit", "opaque_bad_hash",
                        "empty_sre_no_citation_hash"
                    ])
                    if disputed:
                        cases.append("no_sre_hash_swap")
                    for case in cases + ["owner_missing"]:
                        with self.subTest(case=case):
                            d = deepcopy(valid)
                            evidence = d["observed_evidence"]
                            if case == "opaque_legacy":
                                del d["sre_references"]
                                d["analyst"]["reference_ids"] = ["REF-" + "a"*64]
                            if case in ("missing_sre", "missing_sre_hash", "critic_only"):
                                del d["sre_references"]
                            if case == "critic_only":
                                d["critic"]["reference_ids"] = d["analyst"]["reference_ids"]
                                d["analyst"]["reference_ids"] = []
                            if case == "partial_sre":
                                skill = candidate("NODE-CI-ENT-POD-PAY")
                                citation = "REF-" + digest(dict(run_id=ids[1], reference_id=skill["id"],
                                                                sha256=skill["sha256"]))
                                d["analyst"]["reference_ids"].append(citation)
                            if case == "empty_sre_hash":
                                d["sre_references"] = []
                            if case in ("empty_sre_hash", "missing_sre_hash"):
                                evidence[0]["payload_hash"] = "0"*64
                            if case in ("absent", "abstain"):
                                del d["sre_references"][0]["model_reviews"]["CRITIC"]
                                d["critic"] = None if case == "absent" else dict(
                                    candidate_id=None, verdict="ABSTAIN", evidence_ids=[], reference_ids=[])
                            if case == "hash":
                                evidence[0]["payload_hash"] = "0"*64
                            if case == "incident":
                                evidence[0]["incident_id"] = evidence[-1]["incident_id"]
                            if case == "run_swap":
                                left, right = evidence[0], evidence[-1]
                                left["run_id"], right["run_id"] = right["run_id"], left["run_id"]
                                evidence.sort(key=lambda e: (e["run_id"], e["evidence_id"]))
                            if case == "hash_swap":
                                left, right = evidence[:2]
                                self.assertEqual(left["run_id"], right["run_id"])
                                self.assertNotEqual(left["payload_hash"], right["payload_hash"])
                                left["payload_hash"], right["payload_hash"] = right["payload_hash"], left["payload_hash"]
                            if case == "omit_both":
                                missing = evidence.pop(0)["evidence_id"]
                                for role in ("analyst", "critic"):
                                    d[role]["evidence_ids"].remove(missing)
                            if case.startswith("no_sre_") or case in (
                                    "opaque_bad_hash", "empty_sre_no_citation_hash"):
                                d.pop("sre_references", None)
                                for role in ("analyst", "critic"):
                                    d[role]["reference_ids"] = []
                                if case == "opaque_bad_hash":
                                    d["analyst"]["reference_ids"] = ["REF-" + "a"*64]
                                if case == "empty_sre_no_citation_hash":
                                    d["sre_references"] = []
                                if case in ("no_sre_hash", "opaque_bad_hash",
                                            "empty_sre_no_citation_hash"):
                                    evidence[0]["payload_hash"] = "0"*64
                                if case == "no_sre_incident":
                                    evidence[0]["incident_id"] = evidence[-1]["incident_id"]
                                if case == "no_sre_run_swap":
                                    left, right = evidence[0], evidence[-1]
                                    left["run_id"], right["run_id"] = right["run_id"], left["run_id"]
                                    evidence.sort(key=lambda e: (e["run_id"], e["evidence_id"]))
                                if case == "no_sre_omit":
                                    missing = evidence.pop(0)["evidence_id"]
                                    for role in ("analyst", "critic"):
                                        d[role]["evidence_ids"].remove(missing)
                                if case == "no_sre_hash_swap":
                                    left, right = evidence[:2]
                                    self.assertEqual(left["run_id"], right["run_id"])
                                    self.assertNotEqual(left["payload_hash"], right["payload_hash"])
                                    left["payload_hash"], right["payload_hash"] = right["payload_hash"], left["payload_hash"]
                            if case == "candidate": d["critic"]["candidate_id"] = "HC-" + "f"*24
                            if case == "evidence": d["critic"]["evidence_ids"].pop()
                            if case == "duplicate": d["analyst"]["reference_ids"] *= 2
                            if case == "swap": bind(d, ids[1])
                            if case == "owner_missing": db.execute("DELETE FROM scenarios")
                            db.execute("UPDATE ai_decision_handoffs SET payload=?,payload_hash=? WHERE review_id=?",
                                       (json.dumps(d),digest(d),review))
                            db.commit()
                            before = db.execute("PRAGMA data_version").fetchone()
                            if case in ("valid", "opaque_legacy", "no_sre_valid"):
                                self.assertEqual(ledger.read_decision(review)["decision"], d)
                                with urlopen(req, timeout=5) as response:
                                    out = json.load(response)
                                self.assertEqual(out["decision"], d)
                                self.assertFalse(out["action_authorized"])
                                self.assertFalse(out["inference_performed"])
                                self.assertEqual(out["operational_decision"], "DENY")
                            else:
                                with self.assertRaises(HTTPError) as error: urlopen(req, timeout=5)
                                self.assertEqual(error.exception.code, 503)
                                with self.assertRaises(ValueError): ledger.read_decision(review)
                            self.assertEqual(db.execute("PRAGMA data_version").fetchone(), before)
                finally:
                    http.shutdown()
                    thread.join(5)


def seed_scope(clock, *, order="overlap"):
    """Publish deterministic modeled K8s receipts through the production clock.

    The publisher is a synthetic Core/Evidence transport fixture. All four
    normalized signals are retained; no measured telemetry or causal claim.
    """
    from enterprise_context import Graph, P
    from enterprise_catalog_v2 import ASSETS, EDGES
    from enterprise_historical_correlation import historical_preview
    from ingestion_demo import ingest
    from test_enterprise_context import graph

    published = {}

    def publish(rows):
        signals = [ingest([row])["incidents"][0]["evidence"][0] for row in rows]
        key = digest(rows)
        prefix = "A" if rows[0]["resource"] == P+"K8S-PAR" else "B"
        run = dict(mode="DEMO", run_id="RUN-" + prefix + key[:15].upper(),
                   incident_id="INC-CI-INGEST-" + key[16:48])
        refs = [dict(evidence_id="EV-" + digest(row)[:24], payload_hash=digest(signal))
                for row, signal in zip(rows, signals, strict=True)]
        published[run["run_id"]] = ({"run": run}, dict(
            run_id=run["run_id"], root=rows[0]["resource"],
            classification="SYNTHETIC_LAB_CONTEXT", production_authorized=False,
            evidence=refs, verified_signals=[dict(ref, signal=signal)
                for ref, signal in zip(refs, signals, strict=True)]))
        return dict(production_authorized=False, core={"run": run}, stored_evidence=refs)

    captures = []
    if order not in ("overlap", "dependency_first", "dependent_first"):
        raise ValueError("invalid fixture ordering")
    for expected in range(1, 2 if order == "overlap" else 3):
        tick = clock.advance(expected, publish)
        if tick["publication"] is None:
            raise AssertionError("fixture tick not committed")
        capture = clock.capture_scenarios(expected, publish, campaign="SRE_K8S")
        if capture["state"] != "PUBLISHED" or len(capture["incidents"]) != 2:
            raise AssertionError("fixture campaign not published")
        captures.append(capture)
    # Use the exact catalogue relationships and existing seed topology.
    base = graph()
    nodes = list(base.nodes.values()) + [
        dict(node_id=P+ident, type=kind, name=name, site=site)
        for ident, kind, name, site in ASSETS if P+ident not in base.nodes]
    edges = set(base.edges) | {(P+a, P+b, r) for a, b, r in EDGES}
    topology = Graph(dict(nodes=nodes, edges=[
        dict(source_id=a, target_id=b, relation_type=r) for a, b, r in sorted(edges)]))
    # Two committed ticks preserve both precedence and reverse-order witnesses
    # without editing timestamps, evidence, or the real campaign definition.
    dep, pod = (captures[-1], captures[0]) if order == "dependent_first" else (captures[0], captures[-1])
    ids = [dep["incidents"][0]["run_id"], pod["incidents"][1]["run_id"]]
    history = historical_preview(ids, 120, topology, published.__getitem__)
    if history["run_ids"] != ids or history["verified_evidence_count"] != 8:
        raise AssertionError("fixture Run/Evidence binding mismatch")
    from historical_analyst_critic import analyze
    hypotheses = analyze(history)["hypotheses"]
    temporal = {"overlap": "OVERLAPPING_OR_SIMULTANEOUS",
                "dependency_first": "DEPENDENCY_OBSERVED_FIRST",
                "dependent_first": "DEPENDENT_OBSERVED_FIRST"}
    if len(hypotheses) != 1 or hypotheses[0]["temporal_order"] != temporal[order]:
        raise AssertionError("fixture temporal ordering mismatch")
    return history


def scenario_fixture(ledger, *, disputed=False):
    """Historical handoff with no owner at write time, before campaign restore."""
    from tempfile import TemporaryDirectory
    from enterprise_clock import EnterpriseClock
    from test_dual_model_advisory import provider
    with TemporaryDirectory() as root:
        history = seed_scope(EnterpriseClock(root), order="dependent_first" if disputed else "dependency_first")
    with provider("fixture-a", "ANALYST") as (a, _), provider(
            "fixture-c", "CRITIC", lambda p, r: p.pop("usage")) as (c, _):
        result = ledger.execute(history, a, c)
    expected = "DISPUTED" if disputed else "CANDIDATE_ONLY"
    if ledger.read_decision(result["review_id"])["decision"]["state"] != expected:
        raise AssertionError("fixture decision state mismatch")
    return history["run_ids"], result["review_id"]
