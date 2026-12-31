"""Run trusted local GAMMA scripts against an active LAB configuration."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import demo_addon as addon
import demo_addon_install as store


def verify(root, expected, names):
    with store.locked(root) as state:
        addon.require(state["active"] == expected != store.NONE, "stale active digest")
        with store.verified_layout(root, expected) as (layout, _):
            payloads = {}
            addon.validate(layout, payloads=payloads)
            for name in names:
                row = payloads.get("qualification-" + name, {})
                addon.require(row.get("kind") == "qualification" and
                              addon.encode(row["data"]) == addon.encode(addon.qualification(name)),
                              "missing or incompatible qualification module: " + name)


ENTERPRISE_CANDIDATE = "69de514c70defa75fc9a68cfa1efd7fb67fcbe08"


def installation_evidence(root, revision):
    """Check three prepared LAB receipts. These are not live service probes."""
    manifests, containers, volumes, runs, hashes = set(), set(), set(), set(), []
    for slot in (1, 2, 3):
        raw = store.read(root / f"install-{slot}" / "install-report.json")
        row = json.loads(raw)
        project = f"v3-lab-install-{slot}"
        gamma, boundary = row["gamma"], row["boundary"]
        addon.require(row["classification"] == "V3_PREPARED_CLEAN_LAB_INSTALL"
                      and row["slot"] == slot and row["project"] == project
                      and row["source_sha"] == revision and 0 < row["elapsed_seconds"] < 1800
                      and re.fullmatch("[a-f0-9]{64}", row["manifest_sha256"])
                      and all(x["result"] == "PASS" and x["production_authorized"] is False
                              for x in (row, gamma, boundary)), f"installation {slot} identity or LAB fence")
        addon.require(row["restart"]["same_containers"] is True
                      and row["restart"]["db_counts_unchanged"] is True
                      and row["restart"]["gamma_replay"] == "PASS"
                      and row["db_delta"] == [1, 2, 2, 1]
                      and boundary["core_status"] == "BLOCKED" and boundary["business_stages_passed"] == 0
                      and [x["decision"] for x in gamma["decisions"]] == ["SIMULATE_ONLY", "DENY"]
                      and len(gamma["evidence"]) == 2, f"installation {slot} replay or policy")
        ids = row["container_ids"]
        addon.require(set(ids) == set(addon.BASE_SERVICES)
                      and all(re.fullmatch("[a-f0-9]{64}", value) for value in ids.values())
                      and sorted(row["volumes"]) == sorted(project + "_" + suffix for suffix in
                          ("postgres-data", "temporal-data", "gamma-audit")), "invalid LAB resources")
        for record in (boundary, gamma):
            addon.require(re.fullmatch("RUN-[0-9A-F]{16}", record["run_id"]), "invalid LAB run")
            runs.add(record["run_id"])
        manifests.add(row["manifest_sha256"])
        containers.update(ids.values())
        volumes.update(row["volumes"])
        addon.require(slot == 3 or not ({"restore", "update"} & row.keys()), "unexpected restore slot")
        hashes.append(addon.digest(raw))
    addon.require(len(manifests) == 1 and len(containers) == 27 and len(volumes) == 9
                  and len(runs) == 6, "inconsistent kit or reused LAB resources")
    result = dict(manifest_sha256=manifests.pop(), receipts=hashes, installations=3,
                  containers=len(containers), volumes=len(volumes), restart_replays=3)
    if "restore" in row:
        recovery = row["restore"]
        entries = recovery["verified_entries"]
        addon.require(set(entries) == {"postgres-data", "temporal-data", "gamma-audit"}
                      and all(type(n) is int and n > 1 for n in entries.values())
                      and recovery["project"] == project + "-restore"
                      and recovery["gamma_run"] == gamma["run_id"]
                      and recovery["temporal_run"] == boundary["run_id"]
                      and recovery["production_authorized"] is False
                      and recovery["result"] == "PASS", "invalid LAB restore")
        result["restore"] = recovery
    if "update" in row:
        update = row["update"]
        prefix = r"127\.0\.0\.1:15080/aiops-v3/gamma"
        digest = r"@sha256:[0-9a-f]{64}"
        addon.require("restore" in result and update["service"] == "gamma"
                      and re.fullmatch(prefix + digest, update["previous"])
                      and re.fullmatch(prefix + "-update" + digest, update["candidate"])
                      and update["previous"].split("@")[1] != update["candidate"].split("@")[1]
                      and update["unchanged_services"] == len(addon.BASE_SERVICES) - 1
                      and update["gamma_run"] == gamma["run_id"]
                      and update["temporal_run"] == boundary["run_id"]
                      and update["forward"] == update["rollback"] == "PASS"
                      and update["metadata_only"] is True and update["production_authorized"] is False,
                      "invalid LAB update")
        result["update"] = update
    proof = root / "cold-install.json"
    if proof.exists() or proof.is_symlink():
        cold = json.loads(store.read(proof))
        expected = dict(classification="V3_EMPTY_DOCKER_DATA_ROOT", slot=2, source_sha=revision,
                        install_sha256=hashes[1].removeprefix("sha256:"),
                        manifest_sha256=result["manifest_sha256"], initial_images=0,
                        initial_containers=0, initial_volumes=0, services=len(addon.BASE_SERVICES),
                        registry_required=True, offline=False, fresh_host=False, production_authorized=False)
        addon.require(addon.encode(cold) == addon.encode(expected), "invalid cold installation evidence")
        result["cold_install"] = expected
    return result


def cmdb_batch(answers, receipts):
    """Keep only the final successful model declaration, never the request or provider."""
    models = {}
    for key, roles in answers.items():
        for role in roles:
            attempts = receipts.get(key, {}).get(role, [])
            last = attempts[-1] if attempts else {}
            model = last.get("model")
            if (last.get("role") == role and last.get("status") == "RECEIVED"
                    and isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9._:/@+-]{1,128}", model)):
                models.setdefault(key, {})[role] = model
    payload = dict(answers=answers, models=models)
    return dict(**addon.FENCES, schema="gamma.cmdb-batch.v1", provider_identity_attested=False,
                digest=addon.digest(addon.encode(payload)), **payload)


def unpack_cmdb(data):
    """Older answer maps carry no model identity."""
    if not isinstance(data, dict) or "schema" not in data:
        return data, {}
    answers, models = data.get("answers"), data.get("models")
    addon.require(data["schema"] == "gamma.cmdb-batch.v1" and data.get("provider_identity_attested") is False
                  and all(type(data.get(k)) is type(v) and data[k] == v for k, v in addon.FENCES.items())
                  and isinstance(answers, dict) and isinstance(models, dict)
                  and data.get("digest") == addon.digest(addon.encode(dict(answers=answers, models=models))),
                  "invalid CMDB batch")
    for key, roles in models.items():
        addon.require(isinstance(answers.get(key), dict) and isinstance(roles, dict) and roles
                      and all(role in answers[key] and role in ("ANALYST", "CRITIC")
                              and isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9._:/@+-]{1,128}", model)
                              for role, model in roles.items()), "unbound CMDB model")
    return answers, models


def cmdb_router(args):
    from gamma_collect import enabled
    addon.require(enabled(os.environ), "explicit shared Qwen LAB profile required")
    candidate = args.candidate.resolve(strict=True)
    git = ["git", "-C", str(candidate)]
    addon.require(candidate.parts[-2:] == ("v3-spike", "vertical") and
                  subprocess.check_output(git + ["rev-parse","HEAD"], text=True).strip() == ENTERPRISE_CANDIDATE
                  and not subprocess.check_output(git + ["status","--porcelain"]), "invalid Enterprise candidate")
    sys.path.insert(0, str(candidate))
    from dgx_fallback_router import DGXFallbackRouter, lab_pair
    return DGXFallbackRouter(*lab_pair("qwen35-9b-shared"))


def qualify_cmdb(args, sha, out):
    """Explicit, independent CMDB replay. Do not start the three standard campaigns."""
    vertical = addon.ROOT / "v3-spike/vertical"
    sys.path.insert(0, str(vertical))
    from gamma_collect import cmdb_inputs, collect_cmdb
    from gamma_scenario_guides import GUIDES
    from gamma_rag_score import cmdb_campaign, cmdb_export, cmdb_report, saved_run_scope, unique
    verify(args.store, args.expected, ["extended"])
    store.datacenter_active(args.store, args.expected)
    def read_json(path):
        return json.loads(store.read(path.absolute()), object_pairs_hook=unique)
    archives = [read_json(path) for path in args.cmdb]
    cases = cmdb_inputs(archives)
    saved = read_json(args.saved_campaign) if args.saved_campaign else None
    selected = (saved_run_scope(cases, saved) if args.saved_campaign
                else {case["run_id"] for case in cases.values()})
    scoped = {key: case for key, case in cases.items() if case["run_id"] in selected}
    baseline, old_models = unpack_cmdb(read_json(args.cmdb_baseline)) if args.cmdb_baseline else (None, {})
    if saved and args.cmdb_baseline and "source_answers_digest" in saved:
        addon.require(saved["source_answers_digest"] == addon.digest(addon.encode(baseline)),
                      "selected campaign baseline mismatch")
    previous = cmdb_report(cases, baseline) if args.cmdb_baseline else None
    live = args.live_lab
    if live:
        router = cmdb_router(args)
    answers, models = unpack_cmdb(read_json(args.cmdb_answers)) if args.cmdb_answers else ({}, {})
    cmdb_report(cases, answers)
    out.mkdir(mode=0o700)
    def write(name, data):
        store.atomic_write(out / name, addon.encode(data))
    write("cmdb-blind.json", cmdb_export(scoped))
    if live:
        def save(replies, receipts):
            write("cmdb-replies.json", replies)
            write("cmdb-receipts.json", receipts)
        answers, receipts = collect_cmdb(scoped, router, save)
        batch = cmdb_batch(answers, receipts)
        write("cmdb-batch.json", batch)
        models = batch["models"]
    score = cmdb_report(cases, answers)
    for key, row in score["results"].items():
        if key in models:
            row["models"] = {role: {"model": model} for role, model in models[key].items()}
        row["condition"] = "FULL" if cases[key]["target"] is not None else "MASKED"
    missing = sum(score["roles"][role]["NOT_RUN"] for role in ("ANALYST","CRITIC"))
    run = dict(**addon.FENCES, revision=sha, active=args.expected, archive_revision=archives[0]["source_sha"],
               live_requested=live, responses=172-missing, provider_identity_attested=False,
               mode="LAB" if live else ("REPLAY" if args.cmdb_answers else "PREPARED"))
    verify(args.store, args.expected, ["extended"])
    dashboard = json.loads(subprocess.check_output([sys.executable, "-E", "-s", str(vertical / "gamma_dashboard.py")]))
    campaign = cmdb_campaign(score, previous, selected, dashboard["scenario_domains"])
    for row in campaign["runs"]:
        row["sre_check"] = GUIDES[row["scenario_id"]]
        for change in row["changes"]:
            key = row["cases"][change["condition"]]
            change["before_model"] = old_models.get(key, {}).get(change["role"])
            change["after_model"] = models.get(key, {}).get(change["role"])
    campaign.update(collection=run, selection="SAVED" if args.saved_campaign else "ALL",
                    answers_digest=addon.digest(addon.encode(answers)),
                    baseline_digest=addon.digest(addon.encode(baseline)) if previous else None)
    retry = {key: cases[key] for row in campaign["runs"] if row["priority"] != "CONFORMANT"
             for key in row["cases"].values()}
    dashboard["cmdb_replay"] = dict(collection=run, score=score, campaign=campaign)
    verify(args.store, args.expected, ["extended"])
    write("cmdb-campaign.json", campaign)
    write("cmdb-retry-blind.json", cmdb_export(retry))
    write("dashboard.json", dashboard)
    return 2 if live and run["responses"] < 2 * len(scoped) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--only", choices=addon.QUALIFICATION)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live-lab", action="store_true")
    mode.add_argument("--check-lab", action="store_true", help="Inspect LAB prerequisites without inference")
    parser.add_argument("--checkpoint-dir", type=Path, help="Reuse a private LAB progress directory with a new output")
    mode.add_argument("--rag-answers", type=Path, help="Local answer JSON for the 24 offline SRE controls")
    parser.add_argument("--lab-receipts", type=Path)
    parser.add_argument("--cmdb", nargs=2, type=Path, metavar=("DATACENTER","EXPANDED"))
    mode.add_argument("--cmdb-answers", type=Path, help="Paired CMDB answers indexed by blind case")
    parser.add_argument("--saved-campaign", type=Path, help="Local GAMMA Run selection for CMDB preparation, replay or explicit LAB collection")
    parser.add_argument("--cmdb-baseline", type=Path, help="Earlier blind answers for the same CMDB cases")
    args = parser.parse_args()
    if (args.saved_campaign or args.cmdb_baseline) and not args.cmdb:
        parser.error("CMDB selection and baseline require --cmdb")
    if args.cmdb_baseline and not (args.cmdb_answers or args.live_lab):
        parser.error("--cmdb-baseline requires --cmdb-answers or --live-lab")
    if args.cmdb_answers and not args.cmdb:
        parser.error("--cmdb-answers requires --cmdb")
    names = [args.only] if args.only else list(addon.QUALIFICATION)
    sha = os.environ.get("GITHUB_SHA", "")
    addon.require(re.fullmatch("[0-9a-f]{40}", sha), "GITHUB_SHA required")
    root = args.store.resolve()
    out = args.output.resolve()
    addon.require(root not in out.parents and out != root, "separate output required")
    if args.cmdb:
        if args.only or args.check_lab or args.rag_answers or args.lab_receipts or args.checkpoint_dir:
            parser.error("--cmdb is an independent qualification mode")
        return qualify_cmdb(args, sha, out)
    if args.checkpoint_dir is not None and not (args.live_lab or args.check_lab):
        parser.error("--checkpoint-dir requires --live-lab or --check-lab")
    if args.live_lab or args.check_lab:
        sys.path.insert(0, str(addon.ROOT / "v3-spike/vertical"))
        from gamma_collect import missing_profile
        checkpoint = args.checkpoint_dir.absolute() if args.checkpoint_dir else out / "checkpoints"
        addon.require(checkpoint.resolve() == checkpoint and root not in checkpoint.parents
                      and checkpoint != root and checkpoint not in root.parents and checkpoint != out
                      and checkpoint not in out.parents and
                      (out not in checkpoint.parents or checkpoint == out / "checkpoints"),
                      "separate checkpoint required")
        args.checkpoint_dir = checkpoint
        if args.check_lab:
            missing = missing_profile(os.environ)
            issues = []
            try:
                verify(args.store, args.expected, names)
            except (OSError, ValueError, KeyError, TypeError):
                issues.append("OCI_ACTIVE")
            candidate = args.candidate.resolve()
            try:
                git = ["git", "-C", str(candidate)]
                revision = subprocess.check_output(git + ["rev-parse","HEAD"], text=True).strip()
                if (revision != ENTERPRISE_CANDIDATE or
                        subprocess.check_output(git + ["status","--porcelain"]) or
                        not all((candidate / f).is_file() for f in ("rag_model_advisory.py","dgx_fallback_router.py"))):
                    issues.append("ENTERPRISE_SOURCE")
            except (OSError, subprocess.CalledProcessError):
                issues.append("ENTERPRISE_SOURCE")
            if checkpoint.exists() and (not checkpoint.is_dir() or checkpoint.stat().st_uid != os.getuid()
                                        or checkpoint.stat().st_mode & 0o077 or not os.access(checkpoint, os.W_OK)):
                issues.append("CHECKPOINT_DIRECTORY")
            elif not checkpoint.exists() and checkpoint.parent != out and not os.access(checkpoint.parent, os.W_OK):
                issues.append("CHECKPOINT_PARENT")
            if args.lab_receipts:
                try:
                    installation_evidence(args.lab_receipts, sha)
                except (OSError, ValueError, KeyError, TypeError):
                    issues.append("INSTALL_RECEIPTS")
            diagnostic = dict(**addon.FENCES, revision=sha, active=args.expected, campaigns=names,
                              missing_profile=missing, issues=issues, inference_performed=False,
                              provider_reachability="NOT_TESTED", status="BLOCKED" if missing or issues else "CONFIGURED")
            out.mkdir(mode=0o700)
            store.atomic_write(out / "preflight.json", addon.encode(diagnostic))
            print(json.dumps(diagnostic, sort_keys=True))
            return 2 if missing or issues else 0
        if missing_profile(os.environ):
            parser.error("missing or incompatible LAB settings: " + ", ".join(missing_profile(os.environ)))
    if args.lab_receipts is None:
        verify(args.store, args.expected, names)
        out.mkdir(mode=0o700)
        return qualify(args, names, sha, out)
    out.mkdir(mode=0o700)
    result = dict(**addon.FENCES, revision=sha, active=args.expected, campaigns=names,
                  live_requested=args.live_lab, status="BLOCKED", provider_identity_attested=False)
    def stage(name):
        result["stage"] = name
        store.atomic_write(out / "operator.json", addon.encode(result))
    stage("INSTALL_RECEIPTS")
    result["kit"] = installation_evidence(args.lab_receipts, sha)
    stage("ENTERPRISE_SOURCE")
    candidate = args.candidate.resolve(strict=True)
    enterprise = candidate.parents[1]
    addon.require(candidate == enterprise / "v3-spike/vertical", "invalid candidate path")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(enterprise), *args], text=True).strip()
    addon.require(git("rev-parse", "HEAD") == ENTERPRISE_CANDIDATE
                  and not git("status", "--porcelain"), "unexpected or modified Enterprise candidate")
    result["candidate_revision"] = ENTERPRISE_CANDIDATE
    stage("OCI_ACTIVE")
    verify(args.store, args.expected, names)
    result["gamma_noc"] = store.gamma_active(args.store, args.expected)
    result["sre"] = store.sre_active(args.store, args.expected, enterprise)
    dc = store.datacenter_active(args.store, args.expected)["cases"]
    result["datacenter_modules"] = len(dc)
    stage("DGX_ROUTING_OFFLINE")
    subprocess.run([sys.executable, "-I", str(addon.ROOT / "v3-spike/vertical/check_gamma_dgx_contract.py"),
                    str(candidate), "Routed"], check=True)
    result["routing"] = "OFFLINE_CONTRACT_PASS"
    if args.live_lab:
        stage("DGX_LAB_PROFILE")
        sys.path.insert(0, str(addon.ROOT / "v3-spike/vertical"))
        from gamma_collect import enabled
        addon.require(enabled(os.environ), "explicit shared Qwen LAB profile required")
    stage("CAMPAIGNS")
    code = qualify(args, names, sha, out)
    stage("DASHBOARD")
    raw = (out / "dashboard.json").read_bytes()
    report = json.loads(raw)
    stage("INCIDENT_CHAINS")
    chains = report["incident_chains"]
    modules = {name: item["digest"] for name, item in dc.items()}
    for name in ("K8S_CAPACITY", "POD_CRASH_LOOP"):
        modules[name] = result["sre"]["modules"]["scenario-" + name.lower().replace("_", "-")]
    addon.require(chains["scope"] == "OFFLINE_MODELED_WINDOWS" and chains["production_authorized"] is False
                  and chains["inference_performed"] is False and chains["operational_decision"] == "DENY"
                  and chains["cases"].keys() == modules.keys() and len(modules) == 29,
                  "inconsistent incident modules")
    result["incident_modules"] = {name: dict(module_sha256=sha256,
        chain_sha256=addon.digest(addon.encode(chains["cases"][name]))) for name, sha256 in modules.items()}
    cascades = report["cascades"]
    addon.require(cascades["root_cause"] == "UNKNOWN" and cascades["causality_established"] is False
                  and cascades["production_authorized"] is False and cascades["operational_decision"] == "DENY"
                  and cascades["version"] == 2 and len(cascades["cases"]) == 11, "invalid cascade evidence")
    result["cascade_reviews"] = {}
    for key, case in cascades["cases"].items():
        sequence = case["timeline"]
        addon.require(all(row["scenario"] in dc for row in sequence), "unbound cascade module")
        result["cascade_reviews"][key] = dict(case_sha256=addon.digest(addon.encode(case)),
            structures=[row["structure"] for row in sequence],
            modules=[dc[row["scenario"]]["digest"] for row in sequence],
            candidate_links=sum(len(row["upstream"]) for row in sequence))
    if "uncertainty" in names:
        result["guide_order"] = report["guide_order"]
    if "rag_comparison" in report:
        result["rag_comparison"] = report["rag_comparison"]
    result.update(hr_evidence=report["hr_evidence"], sre_evidence=report["sre_evidence"], dashboard_sha256=addon.digest(raw), groups=report["campaigns"],
                  incomplete=report["addon"]["incomplete"],
                  status="INCOMPLETE" if code else ("COLLECTED" if args.live_lab else "OFFLINE_ONLY"))
    stage("COMPLETE" if not code else "CAMPAIGNS")
    return code


def qualify(args, names, sha, out):
    vertical = addon.ROOT / "v3-spike/vertical"
    candidate = str(args.candidate.resolve(strict=True))
    dashboard = [sys.executable, "-E", "-s", str(vertical / "gamma_dashboard.py")]
    incomplete = []
    for name in names:
        verify(args.store, args.expected, names)
        folder = out / name
        command = [sys.executable, "-I", str(vertical / "gamma_collect.py"), candidate,
                   str(folder), "--" + name]
        if args.live_lab:
            command.extend(["--live-lab", "--checkpoint-dir", str(args.checkpoint_dir), "--active-oci", args.expected])
        code = subprocess.run(command).returncode
        path = folder / (name + ".json")
        if code == 2 and args.live_lab and path.is_file():
            incomplete.append(name)
        elif code:
            raise SystemExit(code)
        dashboard.extend(["--" + name, str(path)])
    if not args.live_lab:
        for option, script, extra in [
            ("advisory", "gamma_advisory_score.py", []), ("rag", "gamma_rag_score.py", []),
            ("e25", "gamma_rag_bridge.py", [candidate])]:
            if option == "rag" and args.rag_answers is not None:
                dashboard.extend(["--rag-answers", "-"])
                continue
            path = out / (option + ".json")
            path.write_bytes(subprocess.check_output([sys.executable, "-E", "-s", str(vertical / script), *extra]))
            dashboard.extend(["--" + option, str(path)])
    replay = None
    if args.rag_answers is not None:
        replay = store.read(args.rag_answers.absolute())
        addon.require(len(replay) <= 1024 * 1024, "RAG answer file exceeds 1 MiB")
    report = json.loads(subprocess.check_output(dashboard, input=replay))
    verify(args.store, args.expected, names)
    report["addon"] = dict(active=args.expected, campaigns=names, live_requested=args.live_lab,
                           incomplete=incomplete, revision=sha)
    store.atomic_write(out / "dashboard.json", addon.encode(report))
    return 2 if incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
