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
            "recovery_verify", "dependency_ai_review", "dependency_component_archive", "lab_service_dependency_fixtures", "lab_target_fence", "ingestion_demo", "core_read",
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
            "enterprise_catalog_contract",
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
            # Shared GAMMA / ledger imports; no n8n gateway or owner entrypoint.
            "n8n_measured_handoff", "n8n_guarded_evidence", "n8n_gamma_referral")
# Explicit source-owned Policy helpers only; no server or endpoint code.
# Worker contracts remain supplied by the digest-pinned Worker base image.
POLICY = ("lab_admission_journal", "lab_autonomy")


def validate_report(report):
    """Check the build report against the reviewed source allowlist, not a stale count."""
    expected = {"kit/" + name for name in KIT} | {
        "vertical/" + name + ".py" for name in VERTICAL
    } | {"vertical/policy/" + name + ".py" for name in POLICY} | {"Dockerfile"}
    if (len(expected) != len(KIT) + len(VERTICAL) + len(POLICY) + 1
            or type(report) is not dict
            or report.get("classification") != "V3_E17_TARGET_BUILD_CONTEXT"
            or report.get("production_authorized") is not False
            or report.get("runtime") != "NOT_RUN"
            or type(report.get("files")) is not dict
            or set(report["files"]) != expected
            or any(not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha)
                   for sha in report["files"].values())):
        raise ValueError("unverified E17 context inventory")
    return report


def stage(source, out, worker):
    if not re.fullmatch(r"127\.0\.0\.1:15080/aiops-v3/worker@sha256:[a-f0-9]{64}", worker):
        raise ValueError("verified disposable Worker digest reference required")
    if out.exists() or out.is_symlink() or not out.parent.is_dir():
        raise ValueError("fresh build context required")
    paths = [Path("kit") / n for n in KIT] + [Path("vertical") / (n+".py") for n in VERTICAL]
    policy_paths = {Path("vertical/policy") / (name + ".py"): source.parent / "app" / "policy" / (name + ".py") for name in POLICY}
    paths += list(policy_paths)
    available = {p.stem for p in (source/"vertical").glob("*.py")}
    included = {p.stem for p in paths}
    files = {}
    unreviewed = set()
    for rel in paths:
        p = policy_paths.get(rel, source/rel)
        if not p.is_file() or p.resolve() != p.absolute():
            raise ValueError("missing or linked source: "+str(rel))
        raw = p.read_bytes()
        for node in ast.walk(ast.parse(raw, filename=str(rel))):
            names = ([node.module] if isinstance(node, ast.ImportFrom) else
                     [a.name for a in node.names] if isinstance(node, ast.Import) else [])
            for name in names:
                if name and name.split(".")[0] in available - included:
                    unreviewed.add((rel.as_posix(), name))
                if name and name.startswith("policy.") and name.split(".")[1] not in POLICY:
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
    (out/"Dockerfile").write_text(dockerfile)
    files["Dockerfile"] = dockerfile.encode()
    report = {"classification":"V3_E17_TARGET_BUILD_CONTEXT", "worker_base":worker,
              "files":{name:hashlib.sha256(raw).hexdigest() for name,raw in sorted(files.items())},
              "production_authorized":False,"runtime":"NOT_RUN"}
    validate_report(report)
    print(json.dumps(report,sort_keys=True))
    return report

if __name__ == "__main__":
    if len(sys.argv)!=4:
        raise SystemExit("stage-e17-target.py V3_SPIKE NEW_CONTEXT WORKER_DIGEST")
    stage(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
