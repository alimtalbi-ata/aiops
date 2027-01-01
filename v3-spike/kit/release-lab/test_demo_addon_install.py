import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import demo_addon as a
import demo_addon_install as i


class InstallTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / "store"
        self.old = self.root / "v1"
        self.new = self.root / "v2"
        rows = a.modules()
        a.build(self.old)
        self.target = "scenario-object-auth-failure"
        rows[self.target]["data"]["messages"]["log"] += " (updated reference)"
        with patch.object(a, "modules", return_value=rows):
            a.build(self.new)

    def first(self):
        return i.install(self.old, self.store, i.NONE, "LAB")

    def test_gamma_granular_update_and_rollback(self):
        import base64
        first = self.first()["active"]
        initial = i.gamma_active(self.store, first)
        self.assertEqual((initial["boards"], initial["asset_count"]), (9, 47))
        self.assertNotIn("resources", initial)
        self.assertFalse(initial["runtime_qualification_attested"])
        url = "/noc/gamma-redis.json"
        module = a.gamma_module(url)
        rows = a.modules()
        data = rows[module]["data"]
        board = json.loads(base64.b64decode(data["base64"]))
        board["title"] += " LAB"
        raw = a.encode(board)
        data.update(base64=base64.b64encode(raw).decode(), sha256=a.digest(raw)[7:])
        layout = self.root / "redis"
        with patch.object(a, "modules", return_value=rows):
            a.build(layout)
        # Rehashed but unauthorized content must not activate on this release.
        with self.assertRaisesRegex(ValueError, "release module mismatch"):
            i.install(layout, self.store, first, "LAB", release_check=True)
        self.assertEqual(i.status(self.store)["active"], first)
        # Model the next trusted checkout using its revised allowlist and catalog.
        pins, host = a.gamma_contract()
        pins[url] = data["sha256"]
        with patch.object(a, "modules", return_value=rows), patch.object(a, "gamma_contract", return_value=(pins, host)):
            update = i.install(layout, self.store, first, "LAB", release_check=True)
            self.assertEqual(update["changed"], [module])
            self.assertEqual(update["requalify"], [module, "gamma-studio"])
            self.assertFalse(update["enterprise_restart"])
            with self.assertRaisesRegex(ValueError, "stale"):
                i.gamma_active(self.store, first)
            current = i.gamma_active(self.store, update["active"], resources=True)
            self.assertEqual(base64.b64decode(current["resources"][url]), raw)
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            i.gamma_active(self.store, update["active"])
        i.rollback(self.store, first, update["active"], "LAB")
        self.assertEqual(i.gamma_active(self.store, first), initial)

    def test_install_granular_update_rollback(self):
        first = self.first()
        campaigns = {"qualification-extended", "qualification-differential", "qualification-uncertainty"}
        self.assertEqual({name for name in first["added"] if name.startswith("qualification-")}, campaigns)
        gamma = {name for name in first["added"] if name.startswith("gamma-")}
        self.assertEqual(len(gamma), 48)
        self.assertEqual(len(first["added"]) - len(campaigns) - len(gamma), 99)
        before = i.status(self.store)["modules"]
        old_objects = {p.name: (p.stat().st_ino, p.stat().st_mtime_ns)
                       for p in (self.store / "objects").iterdir()}
        same = i.install(self.old, self.store, first["active"], "LAB")
        self.assertEqual(same["new_cached_objects"], 0)
        self.assertEqual(same["changed"], [])
        updated = i.install(self.new, self.store, first["active"], "LAB")
        self.assertEqual(updated["changed"], [self.target])
        self.assertEqual(updated["requalify"], [self.target, "storage-guided"])
        self.assertEqual(updated["new_cached_objects"], 2)
        for name, old_stat in old_objects.items():
            p = self.store / "objects" / name
            self.assertEqual((p.stat().st_ino, p.stat().st_mtime_ns), old_stat)
        back = i.rollback(self.store, first["active"], updated["active"], "LAB")
        self.assertEqual(back["new_cached_objects"], 0)
        self.assertEqual(i.status(self.store)["modules"], before)
        self.assertFalse(back["enterprise_restart"])
        self.assertFalse(back["runtime_started"])
        self.assertFalse(back["production_authorized"])
        self.assertEqual(back["l4"], "HOLD")

    def test_release_update_rejects_drift_and_recovers_after_commit(self):
        old = i.install(self.new, self.store, i.NONE, "LAB")["active"]
        initial = i.status(self.store)
        with self.assertRaisesRegex(ValueError, self.target):
            i.install(self.new, self.store, old, "LAB", release_check=True)
        switch = i.switch
        def fail(*args):
            switch(*args)
            self.assertNotEqual(json.loads((self.store / "state.json").read_bytes())["active"], old)
            raise OSError("post-switch fault")
        with patch.object(i, "switch", side_effect=fail), self.assertRaisesRegex(OSError, "post-switch"):
            i.install(self.old, self.store, old, "LAB", release_check=True)
        self.assertEqual(i.status(self.store), initial)
        result = i.install(self.old, self.store, old, "LAB", release_check=True)
        self.assertEqual(result["changed"], [self.target])
        self.assertEqual(result["new_cached_objects"], 0)
        self.assertEqual(result["readback"], "PASS")
        self.assertEqual(result["release_modules_verified"], len(a.modules()))
        self.assertFalse(result["enterprise_restart"])

    def test_datacenter_activation_rejects_drift_and_stale_receipt(self):
        first = self.first()["active"]
        initial = i.datacenter_active(self.store, first)
        self.assertEqual(len(initial["cases"]), 27)
        self.assertEqual(len(initial["seeds"]), 3)
        self.assertEqual(initial["cases"]["OBJECT_AUTH_FAILURE"]["module"], self.target)
        second = i.install(self.new, self.store, first, "LAB")["active"]
        with self.assertRaisesRegex(ValueError, "stale active digest"):
            i.datacenter_active(self.store, first)
        with self.assertRaisesRegex(ValueError, self.target):
            i.datacenter_active(self.store, second)
        i.rollback(self.store, first, second, "LAB")
        self.assertEqual(i.datacenter_active(self.store, first), initial)
        rows = a.modules()
        rows["seed-expanded"]["configuration"].clear()
        layout = self.root / "missing-seed"
        with patch.object(a, "modules", return_value=rows):
            a.build(layout)
        third = i.install(layout, self.store, first, "LAB")["active"]
        with self.assertRaisesRegex(ValueError, "seed-expanded"):
            i.datacenter_active(self.store, third)

    def test_cmdb_replay_campaign(self):
        import subprocess
        import sys
        path = patch.object(sys, "path", [str(a.ROOT/"v3-spike/vertical"), *sys.path])
        path.start()
        self.addCleanup(path.stop)
        import enterprise_catalog_v2 as expanded
        import enterprise_datacenter_scenarios as dc
        from enterprise_context import digest
        from gamma_scenario_guides import GUIDES
        from gamma_rag_score import cmdb_graph
        from ingestion_demo import ingest
        from gamma_collect import cmdb_inputs
        active = self.first()["active"]
        revision, at = "a"*40, "2026-01-01T10:00:00Z"
        archives, paths = [], []
        for profile, name in [(dc, "DATACENTER"), (expanded, "EXPANDED")]:
            graph = cmdb_graph(profile is dc)
            rows = []
            for scenario, spec in profile.BY_ID.items():
                batch = profile.batch(scenario, 1, at)
                incident, = ingest(batch)["incidents"]
                run = "RUN-" + digest(batch)[:16].upper()
                iid = "INC-CI-INGEST-" + digest(incident)[:32]
                refs, verified = [], []
                for signal in incident["evidence"]:
                    sha = digest(dict(run_id=run, incident_id=iid, signal=signal,
                                      correlation_id=incident["id"], resource=incident["resource"]))
                    ref = dict(evidence_id="EVD-"+sha[:16].upper(), payload_hash=sha)
                    refs.append(ref)
                    verified.append(dict(ref, signal=signal))
                context = dict(root=batch[0]["resource"], run_id=run, policy="DENY",
                               production_authorized=False, evidence=refs, verified_signals=verified)
                projection = graph.project(context, dict(run_id=run, incident_id=iid))
                rows.append(dict(scenario_id=scenario, run_id=run, incident_id=iid, evidence=refs,
                    classification="MODEL_GENERATED_PERSISTED", actual_recovery="N/M", signals=4,
                    qualification="PASS_MODELED_PERSISTENCE", action_executed=False, production_authorized=False,
                    unit=spec[4], modeled_baseline=spec[5], modeled_incident=spec[6], asset_id=context["root"],
                    batch_sha256=digest(batch), projection_sha256=digest(projection),
                    binding_sha256=projection["scenario_bindings"][0]["binding_sha256"]))
            archives.append(dict(classification=f"V3_{name}_CMDB_PERSISTENCE", scenarios=rows, result="PASS",
                source_sha=revision, operational_decision="DENY", production_authorized=False, worker_executions=0,
                real_ai="NOT_RUN", independent_verify="NOT_RUN", campaign_at=at, idempotent_replays=len(rows),
                catalog_sha256=profile.describe(graph)["catalog_sha256"], distinct_runs=len(rows), distinct_evidence=4*len(rows)))
            paths.append(self.root/name)
            paths[-1].write_bytes(a.encode(archives[-1]))
        cases = cmdb_inputs(archives)
        answers = {}
        for key, case in cases.items():
            answer = (dict(root_cause="UNKNOWN", signals=sorted(case["required"]), choice=case["target"])
                      if case["target"] else dict(abstain=True))
            answers[key] = dict(ANALYST=answer, CRITIC=answer)
        baseline, current = self.root/"baseline", self.root/"answers"
        baseline.write_bytes(a.encode(answers))
        key = next(k for k, c in cases.items() if c["target"])
        answers[key]["ANALYST"] = {"root_cause": "unverified"}
        current.write_bytes(a.encode(answers))
        out = self.root/"results"
        subprocess.run([sys.executable, "-E", "-s", str(Path(__file__).with_name("demo_addon_qualify.py")),
                        self.store, self.root, out, "--expected", active, "--cmdb", *paths,
                        "--cmdb-answers", current, "--cmdb-baseline", baseline],
                       check=True, env={"GITHUB_SHA": revision})
        result = json.loads((out/"cmdb-campaign.json").read_bytes())
        self.assertEqual(len(result["runs"]), 43)
        for row in result["runs"]:
            self.assertEqual(row["sre_check"], GUIDES[row["scenario_id"]])
        self.assertEqual(result["replay_queue"], [cases[key]["run_id"]])
        self.assertEqual(result["runs"][0]["priority"], "REGRESSION")
        self.assertEqual(sum(f["paired"] for f in result["families"].values()), 172)
        self.assertEqual(result, json.loads((out/"dashboard.json").read_bytes())["cmdb_replay"]["campaign"])
        blind = json.loads((out/"cmdb-retry-blind.json").read_bytes())
        self.assertEqual(set(blind["cases"]), {k for k, c in cases.items() if c["run_id"]==cases[key]["run_id"]})
        self.assertNotIn(cases[key]["run_id"], json.dumps(blind))
        self.assertNotIn("sre_check", json.dumps(blind))

        selection = self.root/"saved.json"
        selection.write_bytes(a.encode(dict(**a.FENCES, schema="gamma.saved-campaign.v1",
            inference_performed=False, root_cause="UNKNOWN", runs=[dict(result["runs"][0], priority="CONFORMANT")])))
        subset = self.root/"subset"
        subprocess.run([sys.executable, "-E", "-s", str(Path(__file__).with_name("demo_addon_qualify.py")),
                        self.store, self.root, subset, "--expected", active, "--cmdb", *paths,
                        "--cmdb-answers", current, "--saved-campaign", selection],
                       check=True, env={"GITHUB_SHA": revision})
        restricted = json.loads((subset/"cmdb-campaign.json").read_bytes())
        self.assertEqual(len(restricted["runs"]), 1)
        self.assertEqual(restricted["runs"][0]["priority"], "UNSUPPORTED")
        self.assertFalse(restricted["baseline_supplied"])

        import demo_addon_qualify as q
        selected_keys = set(blind["cases"])
        expected = json.loads(baseline.read_bytes())
        old = q.cmdb_batch(answers, {key: {"ANALYST": [
            dict(role="ANALYST", status="RECEIVED", model="old:1", endpoint="private")]}})
        self.assertNotIn("private", json.dumps(old))
        self.assertEqual(q.unpack_cmdb(answers), (answers, {}))
        with self.assertRaises(ValueError):
            q.unpack_cmdb(dict(old, models={}))
        current.write_bytes(a.encode(old))
        saved = json.loads(selection.read_bytes())
        saved["source_answers_digest"] = result["answers_digest"]
        selection.write_bytes(a.encode(saved))

        class Router:
            def __init__(self):
                self.calls = []

            def invoke(self, role, transport, fallback_timeout):
                case_id, = [k for k in selected_keys if cases[k]["wire"] == transport.keywords["wire"]]
                self.calls.append((case_id, role))
                final = dict(role=role, model="new:2", status="RECEIVED")
                return expected[case_id][role], final, [dict(final, model="unused", status="REJECTED"), final]

        router = Router()
        live = self.root/"targeted"
        argv = ["qualify", str(self.store), str(self.root), str(live), "--expected", active,
                "--cmdb", *map(str, paths), "--saved-campaign", str(selection), "--cmdb-baseline", str(current)]
        with patch.dict("os.environ", {"GITHUB_SHA": revision}), patch.object(q, "cmdb_router", return_value=router), \
                patch("sys.argv", argv + ["--live-lab"]):
            self.assertEqual(q.main(), 0)
        self.assertCountEqual(router.calls, [(k, r) for k in selected_keys for r in ("ANALYST", "CRITIC")])
        self.assertEqual(set(json.loads((live/"cmdb-blind.json").read_bytes())["cases"]), selected_keys)
        batch = live/"cmdb-batch.json"
        campaign = json.loads((live/"cmdb-campaign.json").read_bytes())
        self.assertEqual(campaign["replay_queue"], [])
        self.assertEqual(campaign["collection"]["responses"], 4)
        changes = campaign["runs"][0]["changes"]
        fixed, = [x for x in changes if x["change"] == "FIXED"]
        self.assertEqual((fixed["before_model"], fixed["after_model"]), ("old:1", "new:2"))
        self.assertTrue(all(x["after_model"] == "new:2" for x in changes))
        imported = self.root/"imported"
        argv[3] = str(imported)
        subprocess.run([sys.executable, "-E", "-s", str(Path(__file__).with_name("demo_addon_qualify.py")),
                        *argv[1:], "--cmdb-answers", batch], check=True, env={"GITHUB_SHA": revision})
        replay = json.loads((imported/"cmdb-campaign.json").read_bytes())
        self.assertEqual(replay["runs"], campaign["runs"])
        self.assertEqual(replay["collection"]["mode"], "REPLAY")
        argv[3] = str(self.root/"wrong")
        argv[-1] = str(baseline)
        with patch.dict("os.environ", {"GITHUB_SHA": revision}), patch.object(q, "cmdb_router") as connect, \
                patch("sys.argv", argv + ["--live-lab"]):
            with self.assertRaisesRegex(ValueError, "baseline mismatch"):
                q.main()
            connect.assert_not_called()

    def test_operator_install_receipts(self):
        import demo_addon_qualify as q
        revision = "a" * 40
        for slot in (1, 2, 3):
            folder = self.root / f"install-{slot}"
            folder.mkdir()
            project = "v3-lab-install-" + str(slot)
            row = dict(classification="V3_PREPARED_CLEAN_LAB_INSTALL", slot=slot, project=project,
                       source_sha=revision, manifest_sha256="b"*64, result="PASS",
                       production_authorized=False, elapsed_seconds=90, db_delta=[1, 2, 2, 1],
                       restart=dict(same_containers=True, db_counts_unchanged=True, gamma_replay="PASS"),
                       container_ids={name: f"{slot*10+n:064x}" for n, name in enumerate(a.BASE_SERVICES)},
                       volumes=[project+"_"+v for v in ("postgres-data", "temporal-data", "gamma-audit")],
                       boundary=dict(result="PASS", production_authorized=False, core_status="BLOCKED",
                                     business_stages_passed=0, run_id=f"RUN-{slot:016X}"),
                       gamma=dict(result="PASS", production_authorized=False, run_id=f"RUN-{slot+3:016X}",
                                  decisions=[dict(decision="SIMULATE_ONLY"), dict(decision="DENY")],
                                  evidence=[{}, {}]))
            path = folder / "install-report.json"
            path.write_bytes(a.encode(row))
        result = q.installation_evidence(self.root, revision)
        self.assertEqual(result["containers"], 27)
        self.assertNotIn("cold_install", result)
        proof = self.root / "cold-install.json"
        cold = dict(classification="V3_EMPTY_DOCKER_DATA_ROOT", slot=2, source_sha=revision,
                    install_sha256=result["receipts"][1][7:], manifest_sha256="b"*64,
                    initial_images=0, initial_containers=0, initial_volumes=0, services=9,
                    registry_required=True, offline=False, fresh_host=False, production_authorized=False)
        proof.write_bytes(a.encode(cold))
        self.assertEqual(q.installation_evidence(self.root, revision)["cold_install"], cold)
        for override in (dict(initial_images=1), dict(initial_volumes=1), dict(initial_containers=1),
                         dict(install_sha256=result["receipts"][0][7:]), dict(fresh_host=True),
                         dict(offline=True), dict(registry_required=False), dict(production_authorized=0)):
            proof.write_bytes(a.encode(dict(cold, **override)))
            with self.assertRaisesRegex(ValueError, "invalid cold installation evidence"):
                q.installation_evidence(self.root, revision)
        proof.unlink()
        entries = {"postgres-data": 20, "temporal-data": 15, "gamma-audit": 2}
        restore = dict(project=project+"-restore", verified_entries=entries, result="PASS",
                       gamma_run=row["gamma"]["run_id"], temporal_run=row["boundary"]["run_id"],
                       production_authorized=False)
        path.write_bytes(a.encode(dict(row, restore=restore)))
        self.assertEqual(q.installation_evidence(self.root, revision)["restore"], restore)
        prefix = "127.0.0.1:15080/aiops-v3/gamma"
        update = dict(service="gamma", previous=prefix+"@sha256:"+"a"*64,
                      candidate=prefix+"-update@sha256:"+"b"*64, unchanged_services=8,
                      forward="PASS", rollback="PASS", metadata_only=True, production_authorized=False,
                      gamma_run=restore["gamma_run"], temporal_run=restore["temporal_run"])
        path.write_bytes(a.encode(dict(row, restore=restore, update=update)))
        self.assertEqual(q.installation_evidence(self.root, revision)["update"], update)
        for override in (dict(rollback="FAIL"), dict(unchanged_services=7), dict(gamma_run=""),
                         dict(candidate=prefix+"-update@sha256:"+"a"*64), dict(metadata_only=False)):
            path.write_bytes(a.encode(dict(row, restore=restore, update=dict(update, **override))))
            with self.assertRaisesRegex(ValueError, "invalid LAB update"):
                q.installation_evidence(self.root, revision)
        for override in (dict(gamma_run=restore["temporal_run"]), dict(temporal_run=""),
                         dict(verified_entries={"postgres-data": 20}), dict(project=project),
                         dict(verified_entries={**entries, "gamma-audit": True}),
                         dict(production_authorized=True), dict(result="FAIL")):
            path.write_bytes(a.encode(dict(row, restore=dict(restore, **override))))
            with self.assertRaisesRegex(ValueError, "invalid LAB restore"):
                q.installation_evidence(self.root, revision)
        for override in (dict(source_sha="f"*40), dict(production_authorized=True),
                         dict(manifest_sha256="c"*64), dict(restart=dict(row["restart"], gamma_replay="FAIL")),
                         dict(gamma=dict(row["gamma"], run_id="RUN-0000000000000001")),
                         dict(boundary=dict(row["boundary"], core_status="ALLOWED"))):
            with self.subTest(fields=list(override)), self.assertRaises(ValueError):
                path.write_bytes(a.encode(dict(row, **override)))
                q.installation_evidence(self.root, revision)
        with patch("sys.argv", ["qualify", str(self.store), str(self.root), str(self.root/"out"),
                                "--expected", "NONE", "--lab-receipts", str(self.root)]), \
                patch.dict("os.environ", {"GITHUB_SHA": revision}), \
                patch.object(q.subprocess, "run") as invoke:
            with self.assertRaises(ValueError):
                q.main()
            invoke.assert_not_called()
            report = json.loads((self.root/"out/operator.json").read_bytes())
            self.assertEqual((report["status"], report["stage"]), ("BLOCKED", "INSTALL_RECEIPTS"))

    def test_sre_scope_update_drift_and_rollback(self):
        first = self.first()["active"]
        initial = i.sre_active(self.store, first, a.ROOT)
        self.assertEqual(initial["twin_edge"], ["POD-PAY", "K8S-PAR", "requires"])
        self.assertEqual(len(initial["modules"]), 4)
        self.assertFalse(initial["execution_authorized"])
        self.assertFalse(initial["runtime_qualification_attested"])
        second = i.install(self.new, self.store, first, "LAB")["active"]
        with self.assertRaisesRegex(ValueError, "stale active digest"):
            i.sre_active(self.store, first, a.ROOT)
        self.assertEqual(i.sre_active(self.store, second, a.ROOT)["modules"], initial["modules"])
        rows = a.modules()
        target = "scenario-pod-crash-loop"
        rows[target]["data"]["submission"] = "/wrong"
        layout = self.root / "drift"
        with patch.object(a, "modules", return_value=rows):
            a.build(layout)
        third = i.install(layout, self.store, second, "LAB")["active"]
        with self.assertRaisesRegex(ValueError, "incompatible Kubernetes module"):
            i.sre_active(self.store, third, a.ROOT)
        self.assertEqual(i.status(self.store)["active"], third)
        back = i.rollback(self.store, first, third, "LAB")
        self.assertFalse(back["enterprise_restart"])
        self.assertEqual(i.sre_active(self.store, first, a.ROOT), initial)
        with patch.object(a, "read_text", return_value="different") as read:
            read.side_effect = ["local", "different"]
            with self.assertRaisesRegex(ValueError, "Enterprise source mismatch"):
                i.sre_active(self.store, first, a.ROOT)

    def test_reject_stale_unknown_or_production(self):
        with self.assertRaisesRegex(ValueError, "LAB only"):
            i.install(self.old, self.store, i.NONE, "PROD")
        self.assertFalse(self.store.exists())
        first = self.first()
        with self.assertRaisesRegex(ValueError, "stale"):
            i.install(self.new, self.store, i.NONE, "LAB")
        with self.assertRaisesRegex(ValueError, "never activated"):
            i.rollback(self.store, "sha256:" + "a"*64, first["active"], "LAB")
        self.assertEqual(i.status(self.store)["active"], first["active"])

    def test_failed_activation_preserves_previous_state(self):
        first = self.first()
        old_state = (self.store / "state.json").read_bytes()
        original_write = i.atomic_write
        def fail(path, raw):
            if path.name == "state.json":
                raise OSError("interrupted before activation")
            original_write(path, raw)
        with patch.object(i, "atomic_write", side_effect=fail):
            with self.assertRaisesRegex(OSError, "interrupted"):
                i.install(self.new, self.store, first["active"], "LAB")
        self.assertEqual((self.store / "state.json").read_bytes(), old_state)
        self.assertEqual(i.status(self.store)["active"], first["active"])
        updated = i.install(self.new, self.store, first["active"], "LAB")
        self.assertEqual(updated["changed"], [self.target])

    def test_detect_tampered_cached_and_source_objects(self):
        first = self.first()
        index = json.loads((self.new / "index.json").read_bytes())
        blob = self.new / "blobs/sha256" / index["manifests"][0]["digest"][7:]
        blob.write_bytes(blob.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            i.install(self.new, self.store, first["active"], "LAB")
        self.assertEqual(i.status(self.store)["active"], first["active"])
        active = json.loads((self.store / "indexes" / first["active"][7:]).read_bytes())
        obj = self.store / "objects" / active["manifests"][0]["digest"][7:]
        obj.write_bytes(obj.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "integrity"):
            i.status(self.store)

    def test_render_active_external_references_no_deployment(self):
        first = self.first()
        lock = {key: image.rsplit(":",1)[0] + "@sha256:" + "b"*64
                for key, image in a.NOVA_IMAGES.items()}
        out = self.root / "render"
        report = i.render_active(self.store, lock, out, first["active"])
        self.assertEqual(report["active"], first["active"])
        self.assertFalse(report["deployment_authorized"])
        self.assertTrue((out / "stack.yml").is_file())
        self.assertNotIn("@IMAGE_", (out / "stack.yml").read_text())
        with self.assertRaisesRegex(ValueError, "stale"):
            i.render_active(self.store, lock, self.root / "stale", i.NONE)


if __name__ == "__main__":
    unittest.main()
