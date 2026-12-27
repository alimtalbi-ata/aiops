"""Stage a minimal build context for the existing disposable E17 target.
Build phase only; the eventual installer must consume a verified OCI digest.
No Docker invocation, credentials, checkout mount, or production operation.
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

KIT = ("poc-e17-product-worker-smoke.py", "poc-temporal-e17-smoke.py",
       "poc_temporal_e17_workflow.py", "poc-multiasset-observed.py",
       "e17_application_probe.py")
VERTICAL = ("core_ingest", "enterprise_clock", "hitl_demo", "lab_context",
            "recovery_verify", "nas_cli_archive", "nas_wire_verify", "dependency_ai_review", "dependency_component_archive", "lab_service_dependency_fixtures", "lab_target_fence", "ingestion_demo", "core_read",
            "ingestion_store", "enterprise_context", "enterprise_activity",
            "enterprise_corpus", "enterprise_knowledge", "enterprise_hybrid",
            "enterprise_case_knowledge", "enterprise_episodes", "enterprise_triage",
            "enterprise_parametric", "enterprise_scenarios", "evidence_retrieval",
            "policy_demo", "rca_preview", "measured_rca", "correlation_demo",
            "vertical_demo", "bounded_http_transport",
            "authority_guard_operations_candidate",
            "authority_guard_preflight_candidate",
            "authority_restore_guard_candidate",
            "collector_admission_archive",
            "collector_admission_fence",
            "collector_admission_service",
            "collector_archived_rearm",
            "collector_lab_config",
            "collector_persisted_receipt",
            "collector_rearm_verify",
            "collector_receipt",
            "guarded_collector_rearm",
            "incident_admission",
            "e17_readback", "continuous_collector",
            "ai_invocation_ledger", "dependency_preaction", "dependency_preaction_review",
            "dependency_preaction_review_binding", "dependency_preaction_evidence", "dependency_guarded_publication",
            "dependency_admission_journal", "dependency_policy_preflight", "learned_decision_projection", "historical_analyst_critic",
            "dual_model_advisory", "rag_model_advisory", "learned_rag_references",
            "dgx_fallback_router", "dgx_circuit_breaker", "dgx_deadline",
            "sre_catalog_activation", "sre_skill_candidate",
            "enterprise_correlation", "enterprise_observation_correlation", "enterprise_legacy_observation_review", "historical_rag_context",
            "autonomous_dispatch",
            "autonomous_resolution_memory",
            "dns_ai_review",
            "dns_incident_adapter",
            "incident_adapter_contract",
            "dns_diagnostic",
            "dns_measurement",
            "http_demo",
            "e32_archive_portal",
            "incident_preaction_review",
            "lab_dns_fixture",
            "e17_scoped_submission",
            "e17_submission_journal",
            "enterprise_historical_correlation",
            "periodic_incident_detector",
            "enterprise_catalog_v2",
            "enterprise_datacenter_scenarios",
            "model_attestation",
            "copilot_context",
            "mattermost_demo",
            "glpi_demo",
            "e17_operator_http",
            "collector_http_boundary",
            "gamma_ai_telemetry",
            "enterprise_catalog_contract", "novashop_lab", "novashop_ai_review", "novashop_context",
            "novashop_redis_review", "novashop_admission_contract",
            "enterprise_scenario_crosswalk",
            "ai_runtime",
            "incident_resolution_plan",
            "e17_worker_submission",
            "analyst_critic",
            "document_retrieval",
            "enterprise_incident_portfolio",
            "storage_vendor_catalog",
            "incident_portfolio",
            "datacenter_incident_catalog",
            # Reviewed historical / measured proxy closure. Owner HTTP and
            # campaign entrypoints are deliberately excluded from E17.
            "lab_enterprise_component_proxies",
            "enterprise_proxy_archive", "enterprise_proxy_ai_review",
            "enterprise_proxy_preaction", "enterprise_proxy_preaction_review",
            "enterprise_proxy_preaction_binding", "enterprise_proxy_guarded_publication",
            "enterprise_proxy_policy_preflight", "enterprise_proxy_admission_journal",
            "enterprise_proxy_verify_evidence", "enterprise_proxy_gamma_history",
            "enterprise_proxy_resolution_memory",
            # Existing imports of GAMMA and its guarded n8n demo handoffs.
            "enterprise_status_portal", "n8n_guarded_evidence",
            "n8n_measured_handoff", "n8n_gamma_referral")
# Explicit source-owned Policy helpers only; no server or endpoint code.
# Worker contracts remain supplied by the digest-pinned Worker base image.
POLICY = ("lab_admission_journal", "lab_autonomy")
# Explicit private owner closure. No old Portal application, UI, secrets or
# credentials. Shared and Worker modules come from the digest-bound base.
NAMED_KIT = ("release-lab/e17_native_temporal_probe.py",)
PRIVATE = (
    "portal/oidc_identity.py", "portal/oidc_session.py",
    "portal/e17_identity_binding.py", "portal/e17_decision_permission.py",
    "portal/e17_read_permission.py", "portal/e17_core_read_source.py",
    # Explicit owner-bound read closure; named profile only.
    "portal/e17_owner_resolver.py", "portal/e17_run_ownership_store.py",
    "portal/e17_read_scope.py",
    "portal/e17_named_decision.py", "portal/e17_core_permission_source.py",
    "portal/e17_named_owner.py", "portal/e17_owned_ingestion.py",
    "portal/e17_named_operator_app.py", "portal/e17_measured_episode.py", "portal/e17_named_runtime.py",
    "portal/e17_live_reconcile.py", "core/v3_e17_reconcile.py",
    "portal/requirements-oidc-ci.txt",
    "core/v3_e17_lab_ownership.py", "core/main.py",
    "core/v3_e32_select.py", "core/v3_e32_reconcile.py", "core/v3_n8n_admission.py",
    "core/v3_e33_verify_receipt.py",
)
PRIVATE_MODULES = {p[:-3].replace("/", ".") for p in PRIVATE if p.endswith(".py")}
LEGACY = "V3_E17_TARGET_BUILD_CONTEXT"
NAMED = "V3_E17_NAMED_TARGET_BUILD_CONTEXT"
WHEEL_VERSIONS = {"cryptography":"46.0.4","cffi":"2.0.0","pycparser":"2.23"}


def wheel_names(names):
    found = {}
    for name in names:
        match = re.fullmatch(r"([a-z]+)-([0-9.]+)-[A-Za-z0-9_.-]+\.whl", name)
        if not match or WHEEL_VERSIONS.get(match[1]) != match[2] or match[1] in found:
            raise ValueError("unexpected named owner wheel")
        found[match[1]] = name
    if set(found) != set(WHEEL_VERSIONS):
        raise ValueError("incomplete named owner wheelhouse")
    return found


def wheel_payload(root):
    if root is None or not root.is_dir() or root.resolve()!=root.absolute():
        raise ValueError("explicit wheelhouse required")
    found=wheel_names([p.name for p in root.iterdir()])
    files={}
    lock=[]
    for name,filename in sorted(found.items()):
        path=root/filename
        if not path.is_file() or path.resolve()!=path.absolute() or not 0<path.stat().st_size<=20*1024*1024:
            raise ValueError("invalid wheel file")
        raw=path.read_bytes()
        files["wheels/"+filename]=raw
        lock.append(name+"=="+WHEEL_VERSIONS[name]+" --hash=sha256:"+hashlib.sha256(raw).hexdigest())
    files["wheels/requirements.lock"]=("\n".join(lock)+"\n").encode()
    return files


def validate_report(report, *, named_owner=False):
    if type(named_owner) is not bool:
        raise ValueError("explicit owner profile required")
    """Check the build report against the reviewed source allowlist, not a stale count."""
    expected = {"kit/" + name for name in KIT} | {
        "vertical/" + name + ".py" for name in VERTICAL
    } | {"vertical/policy/" + name + ".py" for name in POLICY} | {"Dockerfile"}
    if named_owner:
        expected |= {"vertical/" + name for name in PRIVATE} | {"kit/" + name for name in NAMED_KIT}
        if type(report) is not dict or type(report.get("files")) is not dict:
            raise ValueError("missing named wheel inventory")
        found=wheel_names([name.removeprefix("wheels/") for name in report["files"]
                           if name.startswith("wheels/") and name!="wheels/requirements.lock"])
        expected |= {"wheels/"+name for name in found.values()} | {"wheels/requirements.lock"}
    if (len(expected) != len(KIT) + len(VERTICAL) + len(POLICY) + 1 + (len(PRIVATE)+len(NAMED_KIT)+len(WHEEL_VERSIONS)+1 if named_owner else 0)
            or type(report) is not dict
            or report.get("classification") != (NAMED if named_owner else LEGACY)
            or report.get("production_authorized") is not False
            or report.get("runtime") != "NOT_RUN"
            or type(report.get("files")) is not dict
            or set(report["files"]) != expected
            or any(not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha)
                   for sha in report["files"].values())):
        raise ValueError("unverified E17 context inventory")
    return report


def collect_sources(source, *, named_owner=False):
    if type(named_owner) is not bool:
        raise ValueError("explicit owner profile required")
    paths = [Path("kit") / n for n in KIT] + [Path("vertical") / (n+".py") for n in VERTICAL]
    policy_paths = {Path("vertical/policy") / (name + ".py"): source.parent / "app" / "policy" / (name + ".py") for name in POLICY}
    paths += list(policy_paths)
    private_paths = {Path("vertical") / name: source.parent / "app" / name
                     for name in PRIVATE} if named_owner else {}
    paths += list(private_paths)
    if named_owner:
        paths += [Path("kit") / name for name in NAMED_KIT]
    available = {p.stem for p in (source/"vertical").glob("*.py")}
    included = {p.stem for p in paths}
    files = {}
    unreviewed = set()
    for rel in paths:
        p = private_paths.get(rel, policy_paths.get(rel, source/rel))
        if not p.is_file() or p.resolve() != p.absolute():
            raise ValueError("missing or linked source: "+str(rel))
        raw = p.read_bytes()
        if rel.suffix != ".py":
            if raw != b"# Explicit Portal-only RSA/JWKS test dependency. Shared quality.yml is architect-owned.\ncryptography==46.0.4\n":
                raise ValueError("unreviewed OIDC dependency pin")
            files[rel.as_posix()] = raw
            continue
        for node in ast.walk(ast.parse(raw, filename=str(rel))):
            names = ([node.module] if isinstance(node, ast.ImportFrom) else
                     [a.name for a in node.names] if isinstance(node, ast.Import) else [])
            for name in names:
                if name and name.split(".")[0] in available - included:
                    unreviewed.add((rel.as_posix(), name))
                if name and name.startswith("policy.") and name.split(".")[1] not in POLICY:
                    unreviewed.add((rel.as_posix(), name))
                if name and name.split(".")[0] in ("core", "portal"):
                    if not named_owner or name not in PRIVATE_MODULES:
                        unreviewed.add((rel.as_posix(), name))
                if name == "policy":
                    for alias in node.names:
                        if alias.name not in POLICY:
                            unreviewed.add((rel.as_posix(), "policy." + alias.name))
                if rel in policy_paths and isinstance(node, ast.ImportFrom) and node.level:
                    if node.level != 1 or node.module not in POLICY:
                        unreviewed.add((rel.as_posix(), "." * node.level + (node.module or "")))
        files[rel.as_posix()] = raw
    if unreviewed:
        raise ValueError("unreviewed local dependencies: " + "; ".join(
            f"{source_file} -> {name}" for source_file, name in sorted(unreviewed)))
    return files


def stage(source, out, worker, *, named_owner=False, wheelhouse=None):
    if type(named_owner) is not bool:
        raise ValueError("explicit owner profile required")
    if not re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/worker@sha256:[a-f0-9]{64}", worker):
        raise ValueError("verified disposable Worker digest reference required")
    if out.exists() or out.is_symlink() or not out.parent.is_dir():
        raise ValueError("fresh build context required")
    files = collect_sources(source, named_owner=named_owner)
    if named_owner:
        files.update(wheel_payload(wheelhouse))
    elif wheelhouse is not None:
        raise ValueError("legacy context cannot accept wheelhouse")
    out.mkdir(mode=0o700)
    for name, raw in files.items():
        dest = out/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    dockerfile = ("FROM "+worker+"\n"
                  "COPY --chown=1000:1000 kit/ /lab/kit/\n"
                  "COPY --chown=1000:1000 vertical/ /lab/vertical/\n"
                  "ENV PYTHONDONTWRITEBYTECODE=1\n"
                  "USER 1000:1000\n"
                  'ENTRYPOINT ["python", "/lab/kit/poc-e17-product-worker-smoke.py"]\n')
    if named_owner:
        # Named runtime is separate and requires the explicit disposable profile.
        # The legacy entrypoint is never used for the named image.
        dockerfile = ("FROM "+worker+"\n"
                      "USER 0:0\n"
                      "COPY --chown=1000:1000 kit/ /lab/kit/\n"
                      "COPY --chown=1000:1000 vertical/ /lab/vertical/\n"
                      "COPY --chown=1000:1000 wheels/ /opt/e17-wheels/\n"
                      "RUN python -m pip install --no-cache-dir --no-index --find-links=/opt/e17-wheels --require-hashes --no-deps -r /opt/e17-wheels/requirements.lock && python -m pip check\n"
                      "ENV PYTHONPATH=/lab/vertical:/app PYTHONDONTWRITEBYTECODE=1\n"
                      "USER 1000:1000\n"
                      'ENTRYPOINT ["python"]\n'
                      'CMD ["-m", "portal.e17_named_runtime"]\n')
    (out/"Dockerfile").write_text(dockerfile)
    files["Dockerfile"] = dockerfile.encode()
    report = {"classification":NAMED if named_owner else LEGACY, "worker_base":worker,
              "files":{name:hashlib.sha256(raw).hexdigest() for name,raw in sorted(files.items())},
              "production_authorized":False,"runtime":"NOT_RUN"}
    validate_report(report, named_owner=named_owner)
    print(json.dumps(report,sort_keys=True))
    return report

if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--check-source":
        if len(sys.argv) == 4 and sys.argv[3] != "--named-owner":
            raise SystemExit("unknown source check option")
        named = len(sys.argv) == 4
        files = collect_sources(Path(sys.argv[2]), named_owner=named)
        print(json.dumps({"result":"SOURCE_CLOSURE_PASS", "named_owner":named,
                          "source_files":len(files), "runtime":"NOT_RUN"}))
    elif len(sys.argv)==4:
        stage(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
    elif len(sys.argv)==6 and sys.argv[4]=="--named-owner":
        stage(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],
              named_owner=True,wheelhouse=Path(sys.argv[5]))
    else:
        raise SystemExit("stage-e17-target.py V3_SPIKE NEW_CONTEXT WORKER_DIGEST [--named-owner WHEELHOUSE] or --check-source V3_SPIKE [--named-owner]")
