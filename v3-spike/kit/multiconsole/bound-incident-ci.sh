#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
export V3_SHARED_ROOT="$RUNNER_TEMP/v3-shared-proof"
install -m 0700 -d "$V3_SHARED_ROOT"
python3 v3-spike/kit/pocctl.py install
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
kit=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml)
printf '%s\n' "$GITHUB_SHA" > "$V3_SHARED_ROOT/source-sha"
for svc in postgres core twin evidence policy; do
  "${kit[@]}" ps -q "$svc" > "$V3_SHARED_ROOT/$svc.id"
done
export V3_SHARED_BASE=1 V3_SHARED_DYNAMIC_BINDING=1
source v3-spike/kit/multiconsole/shared-base.sh
v3_install_or_reuse
gamma_pid=""
cleanup() {
  if [[ -n "$gamma_pid" ]]; then kill "$gamma_pid" 2>/dev/null || true; fi
  if [[ -f "$V3_SHARED_ROOT/mattermost-relay.pid" ]]; then kill "$(cat "$V3_SHARED_ROOT/mattermost-relay.pid")" 2>/dev/null || true; fi
  for p in v3-glpi-ci v3-mm-ci "$project"; do
    mapfile -t ids < <(docker ps -q --filter "label=com.docker.compose.project=$p")
    if (( ${#ids[@]} )); then docker stop "${ids[@]}" >/dev/null 2>&1 || true; fi
  done
}
trap cleanup EXIT
for pair in core:810 twin:811 evidence:812 policy:813; do
  endpoint=$("${kit[@]}" port "${pair%:*}" "${pair#*:}")
  [[ "$endpoint" =~ ^127\.0\.0\.1:[0-9]+$ ]]
  case "${endpoint##*:}" in 7770|7777|7790) exit 1 ;; esac
  name="${pair%:*}"
  export "${name^^}_PORT=${endpoint##*:}"
done
export V3_LAB_TOKEN="$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")"
echo "::add-mask::$V3_LAB_TOKEN"
bash v3-spike/kit/multiconsole/n8n-bound-run.sh
snapshot() {
  for table in runs run_events evidence gates command_receipts execution_receipts; do
    "${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
  done
}
snapshot > "$RUNNER_TEMP/bound-before.txt"
V3_CAPTURE_CONSOLES=1 bash v3-spike/kit/multiconsole/glpi-ci.sh
bash v3-spike/kit/multiconsole/mattermost-ci.sh
python3 v3-spike/kit/poc-gamma.py > "$RUNNER_TEMP/bound-gamma.log" 2>&1 &
gamma_pid=$!
for i in $(seq 1 30); do
  if grep -Eq '^POC GAMMA: http://127\.0\.0\.1:[0-9]+$' "$RUNNER_TEMP/bound-gamma.log"; then break; fi
  kill -0 "$gamma_pid"
  sleep 1
done
gamma=$(sed -n 's/^POC GAMMA: //p' "$RUNNER_TEMP/bound-gamma.log")
[[ "$gamma" =~ ^http://127\.0\.0\.1:[0-9]+$ ]]
case "${gamma##*:}" in 7770|7777|7790) exit 1 ;; esac
cp "$RUNNER_TEMP/glpi-proof/receipt.json" "$V3_SHARED_ROOT/glpi.json"
cp "$RUNNER_TEMP/glpi-proof/capture/receipt.json" "$V3_SHARED_ROOT/glpi-capture.json"
cp "$RUNNER_TEMP/mm-proof/receipt.json" "$V3_SHARED_ROOT/mattermost.json"
PYTHONPATH=v3-spike/vertical:v3-spike/kit/multiconsole python3 - "$gamma" <<'PY'
import json,os,pathlib,sys
from urllib.request import urlopen
from importlib import import_module
from evidence_retrieval import index_references
api=import_module("incident-binding");b=api.load();p=pathlib.Path(os.environ["V3_SHARED_ROOT"])
with urlopen(sys.argv[1]+"/api/v1/incident-context/dynamic?run_id="+b["run_id"],timeout=10) as response:
    raw=response.read(65537)
    assert response.status==200 and len(raw)<=65536
    actual=json.loads(raw)
api.verify_context(b,actual["core"],actual["context"])
n=json.loads((p/"n8n-bound.json").read_text())
assert n["source_sha"]==b["source_sha"] and n["run_id"]==b["run_id"] and n["incident_id"]==b["incident_id"]
assert index_references(n["evidence"])==index_references(b["evidence"]) and n["native_cli_exit_success"] is True
assert n["replay_denied"] is True and n["execution_submitted"] is False and n["production_authorized"] is False
for name in ("glpi","mattermost"):
    r=json.loads((p/(name+".json")).read_text())
    assert r["source_sha"]==b["source_sha"] and r["result"]=="PASS" and r["run_id"]==b["run_id"] and r["incident_id"]==b["incident_id"]
    assert r["dynamic_ingestion_bound"] is True and index_references(r["evidence_refs"])==index_references(b["evidence"])
    assert r["production_authorized"] is False
assert actual["copilot"]["run_id"]==b["run_id"] and actual["copilot"]["operational_decision"]=="DENY"
assert index_references(actual["copilot"]["sources"])==index_references(b["evidence"])
(p/"gamma.json").write_text(json.dumps({"run_id":b["run_id"],"incident_id":b["incident_id"],"evidence":b["evidence"],"policy":"DENY"},sort_keys=True)+"\n")
PY
# Preserve independent four-console proof if the new audit fails.
python3 - "$V3_SHARED_ROOT" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);b=json.loads((p/"incident-binding.json").read_text())
(p/"four-app-checkpoint.json").write_text(json.dumps({"classification":"V3_FOUR_APP_IDENTITY_CHECKPOINT","source_sha":b["source_sha"],"run_id":b["run_id"],"incident_id":b["incident_id"],"evidence_count":2,"production_authorized":False},sort_keys=True)+"\n")
PY
bash v3-spike/kit/multiconsole/bound-temporal-ci.sh
snapshot > "$RUNNER_TEMP/bound-after.txt"
cmp "$RUNNER_TEMP/bound-before.txt" "$RUNNER_TEMP/bound-after.txt"
v3_install_or_reuse
kill -0 "$(cat "$V3_SHARED_ROOT/mattermost-relay.pid")"
python3 - "$V3_SHARED_ROOT" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);b=json.loads((p/"incident-binding.json").read_text())
r={"classification":"V3_N8N_DYNAMIC_INGESTION_SHARED_ITSM_CHATOPS_TEMPORAL_READBACK","result":"PASS","source_sha":b["source_sha"],"run_id":b["run_id"],"incident_id":b["incident_id"],"evidence_count":len(b["evidence"]),"same_run_across":["n8n","GAMMA","GLPI","Mattermost","Temporal readback"],"canonical_tables_unchanged":6,"synthetic_fixture_values":True,"n8n_bound":True,"temporal_bound":True,"temporal_business_execution":False,"model_inference_qualified":False,"execution_submitted":False,"production_authorized":False}
(p/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(json.dumps(r,sort_keys=True))
PY
