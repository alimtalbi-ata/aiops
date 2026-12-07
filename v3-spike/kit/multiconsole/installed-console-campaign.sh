#!/usr/bin/env bash
# Qualification checkout only: no product build or source mount in the OCI base.
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$RUNNER_TEMP" = "$V3_ROOT/enterprise-console-business"
test "$V3_CONSOLE_BUSINESS" = 1
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
case "$GITHUB_REF_NAME" in
  qa/v3-console-demo-projection-20261206|v3-spike/po-shared-runtime-20261204) ;;
  *) exit 1 ;;
esac
cd "$GITHUB_WORKSPACE"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test -z "$(git status --porcelain --untracked-files=no)"
# Ensure the qualification implementation agrees with the signed product-side
# binding algorithms before any native console is started.
for name in installed-measured-campaign-binding.py same-runtime-measured-binding.py; do
  cmp "v3-spike/kit/multiconsole/$name" "$V3_ROOT/receiver-inbox/bundle/$name"
done
test -z "${V3_LAB_TOKEN:-}"
test -z "${V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN:-}"
test -z "${V3_ENTERPRISE_PROXY_READBACK_TOKEN:-}"
export V3_INSTALLED_MEASURED_CONSOLES=1
export V3_GLPI_MEASURED_CAMPAIGN=1
export V3_MM_MEASURED_HISTORY=1 V3_MM_MEASURED_CAMPAIGN=1 V3_MM_HISTORY_CAPTURE=1
# Reuse the runner's provisioned Chromium. Fail rather than substitute fixtures.
python3 -c 'from playwright.sync_api import sync_playwright'
test ! -e "$RUNNER_TEMP/glpi-proof"
test ! -e "$RUNNER_TEMP/mm-proof"
bash v3-spike/kit/multiconsole/glpi-ci.sh
bash v3-spike/kit/multiconsole/mattermost-ci.sh
python3 - "$RUNNER_TEMP" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1])
def read(name): return json.loads((p/name).read_text())
g=read("glpi-proof/historical-receipt.json")
m=read("mm-proof/historical-receipt.json")
b=read("enterprise-installed-measured-binding.json")
d=read("glpi-proof/historical-dossiers.json")
assert d==read("mm-proof/historical-dossiers.json")==read("glpi-proof/historical-after-dossiers.json")==read("mm-proof/historical-after-dossiers.json")
assert g["result"]==m["result"]=="PASS" and g["same_campaign_runtime_verified"] is m["same_campaign_runtime_verified"] is True
assert g["historical_source_sha"]==m["historical_source_sha"]==b["product_source_sha"]
assert g["source_sha"]==m["source_sha"]==b["qualification_checkout_sha"]
keys=("report_sha256","restart_sha256","binding_sha256","service_ids","installed_binding_sha256","qualification_checkout_sha","receiver_daemon","cold_receiver_receipt_sha256","bom_sha256","archive_sha256","support_manifest_sha256","compose_project")
assert all(g[k]==m[k]==d[k] for k in keys)
def idx(rows): return {r["run_id"]:(r["incident_id"],r["comparison_run_id"],r["verdict"],r["text_sha256"],{e["evidence_id"]:e["payload_hash"] for e in r["evidence"]}) for r in rows}
assert len(idx(g["tickets"]))==2 and idx(g["tickets"])==idx(m["cases"])==idx(d["cases"])
assert m["canonical_tables_unchanged"]==6 and m["execution_submitted"] is False
for app in ("glpi","mm"):
    assert (p/(app+"-proof/canonical-before.txt")).read_bytes()==(p/(app+"-proof/canonical-after.txt")).read_bytes()
assert (p/"glpi-proof/canonical-before.txt").read_bytes()==(p/"mm-proof/canonical-before.txt").read_bytes()
gc=read("glpi-proof/historical-capture/receipt.json")
mc=read("mm-proof/capture/receipt.json")
assert gc["result"]==mc["result"]=="PASS" and gc["business_writes_forwarded"]==0 and mc["native_commands_forwarded"]==0
assert set(mc["run_ids"])==set(idx(m["cases"])) and len(gc["captures"])==len(mc["dossier_captures"])==2
paths=["glpi-proof/historical-dossiers.json","glpi-proof/historical-receipt.json","mm-proof/historical-receipt.json","glpi-proof/historical-capture/receipt.json","mm-proof/capture/receipt.json"]
out={"classification":"V3_INSTALLED_MEASURED_NATIVE_CONSOLE_CONVERGENCE","result":"PASS","product_source_sha":b["product_source_sha"],"qualification_checkout_sha":b["qualification_checkout_sha"],"installed_binding_sha256":d["installed_binding_sha256"],"service_ids":b["binding"]["service_ids"],"run_ids":sorted(idx(m["cases"])),"evidence_count":14,"canonical_tables_unchanged":6,"historical_dossiers_only":True,"production_authorized":False,"proof_sha256":{name:hashlib.sha256((p/name).read_bytes()).hexdigest() for name in paths}}
with (p/"enterprise-installed-native-console-receipt.json").open("x") as f: json.dump(out,f,sort_keys=True,indent=2)
PY
