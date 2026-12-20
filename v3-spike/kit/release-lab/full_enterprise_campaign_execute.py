"""Explicit disposable Full Enterprise campaign entry point.
Requires independently admitted cold receiver and an empty application daemon.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from oci_transport import require
from full_enterprise_campaign_preflight import prepare

# Keep the cold receiver independent of application imports.
REVIEW_REJECTIONS = (
    "TRANSPORT_OR_ENVELOPE_INVALID", "SCHEMA_FIELDS_INVALID",
    "CANDIDATE_OR_CITATION_TYPE_INVALID", "CITATION_SET_MISMATCH",
    "ANALYST_VERDICT_INVALID", "CRITIC_SELECTION_OR_VERDICT_INVALID",
    "ABSTAIN_WITH_SELECTION",
)


def model_diagnostics(case):
    review = case.get("review")
    assessment = review.get("assessment") if isinstance(review, dict) else None
    if not isinstance(assessment, dict):
        return {}
    result = {}
    if assessment.get("state") in ("OBSERVATION_SUPPORTED", "DISPUTED", "UNKNOWN"):
        result["assessment_state"] = assessment["state"]
    for role, allowed in (("analyst", ("SELECT_CANDIDATE", "ABSTAIN")),
                          ("critic", ("AGREE_CANDIDATE", "CHALLENGE_CANDIDATE", "ABSTAIN"))):
        answer = assessment.get(role)
        if isinstance(answer, dict) and answer.get("verdict") in allowed:
            result[role + "_verdict"] = answer["verdict"]
    calls = assessment.get("invocations")
    if isinstance(calls, list) and len(calls) <= 2:
        for role, call in zip(("analyst", "critic"), calls):
            if not isinstance(call, dict) or call.get("role") != role.upper():
                continue
            status = call.get("status")
            if status in ("VALIDATED", "REJECTED", "UNAVAILABLE_OR_INVALID"):
                result[role + "_status"] = status
                code = call.get("rejection_code")
                if status != "VALIDATED" and code in REVIEW_REJECTIONS:
                    result[role + "_rejection_code"] = code
    return result


def execute(root, *, profile, admission, inventory, receipt):
    root = Path(root)
    require(profile in ("historical-six", "unified-two"), "explicit campaign profile")
    require(os.getenv("V3_FULL_CAMPAIGN_EXECUTE") == "1", "explicit campaign opt-in")
    bundle = root/"receiver-inbox/bundle"
    body = prepare(root, admission, inventory, receipt, bundle)
    state = root/"full-enterprise-appliance-campaign"
    workspace = root/"full-enterprise-empty-workspace"
    require(not state.exists() and not workspace.exists(), "fresh campaign paths")
    state.mkdir(mode=0o700)
    workspace.mkdir(mode=0o700)
    (state/"base-bom.json").write_text(json.dumps(inventory, sort_keys=True)+"\n")
    receipt_path = root/"full-receiver-proof/receipt.json"
    env = {k:v for k,v in os.environ.items() if not k.startswith(("V3_", "COMPOSE_", "PYTHON"))}
    env.update(V3_ROOT=str(root), V3_PRODUCT_SOURCE_SHA=inventory["source_sha"],
               V3_ENTERPRISE_CAMPAIGN_PROFILE=profile,
               V3_EXPECTED_EPISODES="6" if profile=="historical-six" else "2",
               EXPECTED_BOM_SHA=inventory["bom_sha256"],
               V3_FULL_RECEIPT_SHA="sha256:"+hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
               V3_FULL_ARCHIVE_SHA=receipt["archive_sha256"],
               V3_FULL_RECEIVER_DAEMON=inventory["receiver_daemon"],
               RUNNER_TEMP=str(state), FULL_CAMPAIGN_STATE=str(state),
               FULL_CAMPAIGN_BUNDLE=str(bundle), FULL_CAMPAIGN_WORKSPACE=str(workspace))
    preamble = """set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
console=1
state="$FULL_CAMPAIGN_STATE"
bundle="$FULL_CAMPAIGN_BUNDLE"
workspace="$FULL_CAMPAIGN_WORKSPACE"
bom="$bundle/full-enterprise-bom.json"
worker_overlay="$bundle/compose.enterprise-proxy-lab.yml"
history_overlay="$bundle/compose.gamma-history-lab.yml"
test -z "$(find "$workspace" -mindepth 1 -maxdepth 1 -print -quit)"
cd "$bundle"
"""
    script = state/"receiver-campaign.sh"
    script.write_text(preamble+body)
    script.chmod(0o600)
    subprocess.run(["bash", "-n", str(script)], check=True, env=env, timeout=30)
    try:
        subprocess.run(["bash", str(script)], check=True, env=env, timeout=7200)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        # The signed recipe already exports the report before its EXIT cleanup.
        # Read that private bounded copy; never recreate a deleted Docker volume.
        failure_dir = root/"full-receiver-proof"/"campaign-failure"
        failure_dir.mkdir(mode=0o700, exist_ok=True)
        try:
            report = state/"enterprise-worker-report.json"
            require(report.is_file() and not report.is_symlink()
                    and report.resolve().is_relative_to(state), "failure report path")
            fd = os.open(report, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as stream:
                raw = stream.read(8388609)
            require(0 < len(raw) <= 8388608, "failure report size")
            doc = json.loads(raw)
            require(doc["source_sha"]==inventory["source_sha"] and doc["production_authorized"] is False,
                    "failure report identity")
            # Export only bounded status and failure types, not raw model prompts or tokens.
            summary = {k:doc.get(k) for k in ("source_sha","campaign_profile","classification","result",
                "completed","runs","evidence","validated_model_calls","worker_receipts","temporal_histories")}
            summary["cases"] = [{k:c.get(k) for k in ("incident_type","phase","result","error_type","http_status")}
                                for c in doc["cases"]]
            for row, case in zip(summary["cases"], doc["cases"]):
                diagnostics = case.get("admission_diagnostics", {})
                if isinstance(diagnostics, dict):
                    row["admission_diagnostics"] = {
                        k: diagnostics[k] for k in ("observation_supported", "expected_model_order", "lease_remaining")
                        if type(diagnostics.get(k)) is bool}
                    row["admission_diagnostics"].update({
                        k: diagnostics[k] for k in ("invocation_count", "validated_count")
                        if type(diagnostics.get(k)) is int and 0 <= diagnostics[k] <= 2})
                    for key, allowed in (("assessment_state", ("OBSERVATION_SUPPORTED", "DISPUTED", "UNKNOWN")),
                                         ("critic_verdict", ("AGREE_CANDIDATE", "CHALLENGE_CANDIDATE", "ABSTAIN"))):
                        value = diagnostics.get(key)
                        if type(value) is str and value in allowed:
                            row["admission_diagnostics"][key] = value
                    row["admission_diagnostics"].update(model_diagnostics(case))
            summary["production_authorized"] = False
            (failure_dir/"summary.json").write_text(json.dumps(summary,sort_keys=True)+"\n")
        except Exception as diagnostic_error:
            print("Failure report collection unavailable:",type(diagnostic_error).__name__,flush=True)
        raise
    status = json.loads((state/"enterprise-cold-runtime-status.json").read_text())
    require(status["classification"]=="V3_FULL_ENTERPRISE_APPLIANCE_LAB"
            and status["result"]=="PASS" and status["production_authorized"] is False
            and status["source_sha"]==inventory["source_sha"]
            and status["bom_sha256"]==inventory["bom_sha256"]
            and status["receiver_daemon"]==inventory["receiver_daemon"]
            and status["campaign_profile"]==profile, "campaign result binding")
    # Copy only the final allowlisted evidence files, verifying their hashes.
    proof_dir = root/"full-receiver-proof"/"appliance-campaign"
    proof_dir.mkdir(mode=0o700)
    allowed = {"enterprise-worker-report.json","enterprise-restart-report.json",
               "enterprise-gamma-captures/receipt.json","enterprise-owner-mounts.json",
               "enterprise-browser-mounts.json","enterprise-gamma-installed-image.json",
               "enterprise-gamma-installed-readback.json","enterprise-gamma-installed-db-hashes.json"}
    require(set(status["proof_sha256"]) == allowed, "campaign proof closure")
    for name in sorted(allowed):
        src = state/name
        require(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(state),
                "campaign proof path")
        require(src.stat().st_size <= 16*1024*1024, "campaign proof size")
        raw = src.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == status["proof_sha256"][name],
                "campaign proof digest")
        dest = proof_dir/name
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        dest.write_bytes(raw)
        dest.chmod(0o600)
    # Keep only bounded PNG captures, never arbitrary browser output.
    captures = state/"enterprise-gamma-captures"
    pngs = sorted(captures.rglob("*.png"))
    expected = 12*(6 if profile=="historical-six" else 2)
    require(len(pngs)==expected, "campaign screenshot count")
    browser = json.loads((proof_dir/"enterprise-gamma-captures/receipt.json").read_bytes())
    declared = {f["file"]:f["sha256"] for case in browser["cases"] for f in case["captures"]}
    require(len(declared)==expected and set(declared)=={p.name for p in pngs}, "browser receipt capture closure")
    capture_index = []
    for src in pngs:
        require(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(captures),
                "campaign screenshot path")
        require(src.stat().st_size <= 8*1024*1024, "campaign screenshot size")
        raw = src.read_bytes()
        require(raw.startswith(b"\x89PNG\r\n\x1a\n"), "campaign screenshot format")
        require(hashlib.sha256(raw).hexdigest()==declared[src.name], "browser receipt screenshot digest")
        rel = src.relative_to(state)
        dest = proof_dir/rel
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        dest.write_bytes(raw)
        dest.chmod(0o600)
        capture_index.append({"path":rel.as_posix(),"sha256":hashlib.sha256(raw).hexdigest(),
                              "size":len(raw)})
    (proof_dir/"capture-index.json").write_text(json.dumps({
        "classification":"LAB_SCREENSHOT_EXPORT_ONLY","source_sha":inventory["source_sha"],
        "campaign_profile":profile,"captures":capture_index,"production_authorized":False
    },sort_keys=True)+"\n")
    return status
