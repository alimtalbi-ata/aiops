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
PYTHONPATH=v3-spike/vertical:v3-spike/kit/multiconsole python3 - <<'PY'
import os,json,pathlib
from importlib import import_module
from core_ingest import create_and_persist
from lab_context import dynamic_context
api=import_module("incident-binding")
# Synthetic fixture values, NOT physical measurements or causal proof.
records=[dict(id="bound-demo-"+phase,kind="metric",source="synthetic-bound-demo",resource="NODE-CI-ROOT",
              severity="critical",tenant="synthetic-demo",synthetic=True,
              observation={"metric":"latency_ms","phase":phase,"value":value})
         for phase,value in (("baseline",40),("incident",160))]
port=int(os.environ["CORE_PORT"]); token=os.environ["V3_LAB_TOKEN"]
r=create_and_persist(records,port,token,int(os.environ["EVIDENCE_PORT"]))
run=r["core"]["run"]
binding=api.validate({"classification":"V3_BOUND_INGESTION_DEMO","source_sha":os.environ["GITHUB_SHA"],
    "run_id":run["run_id"],"incident_id":run["incident_id"],"root":"NODE-CI-ROOT","evidence":r["stored_evidence"],
    "production_authorized":False},os.environ["GITHUB_SHA"])
core,details=dynamic_context(port,token,run["run_id"],int(os.environ["TWIN_PORT"]),int(os.environ["EVIDENCE_PORT"]),binding["root"])
api.verify_context(binding,core,details)
p=pathlib.Path(os.environ["V3_SHARED_ROOT"])/"incident-binding.json"
with p.open("x") as f: json.dump(binding,f,sort_keys=True)
PY
snapshot() {
  for table in runs run_events evidence gates command_receipts execution_receipts; do
    "${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
  done
}
snapshot > "$RUNNER_TEMP/bound-before.txt"
V3_CAPTURE_CONSOLES=0 bash v3-spike/kit/multiconsole/glpi-ci.sh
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
for name in ("glpi","mattermost"):
    r=json.loads((p/(name+".json")).read_text())
    assert r["source_sha"]==b["source_sha"] and r["result"]=="PASS" and r["run_id"]==b["run_id"] and r["incident_id"]==b["incident_id"]
    assert r["dynamic_ingestion_bound"] is True and index_references(r["evidence_refs"])==index_references(b["evidence"])
    assert r["production_authorized"] is False
assert actual["copilot"]["run_id"]==b["run_id"] and actual["copilot"]["operational_decision"]=="DENY"
assert index_references(actual["copilot"]["sources"])==index_references(b["evidence"])
(p/"gamma.json").write_text(json.dumps({"run_id":b["run_id"],"incident_id":b["incident_id"],"evidence":b["evidence"],"policy":"DENY"},sort_keys=True)+"\n")
PY
snapshot > "$RUNNER_TEMP/bound-after.txt"
cmp "$RUNNER_TEMP/bound-before.txt" "$RUNNER_TEMP/bound-after.txt"
v3_install_or_reuse
kill -0 "$(cat "$V3_SHARED_ROOT/mattermost-relay.pid")"
python3 - "$V3_SHARED_ROOT" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);b=json.loads((p/"incident-binding.json").read_text())
r={"classification":"V3_DYNAMIC_INGESTION_SHARED_ITSM_CHATOPS_READBACK","result":"PASS","source_sha":b["source_sha"],"run_id":b["run_id"],"incident_id":b["incident_id"],"evidence_count":len(b["evidence"]),"same_run_across":["GAMMA","GLPI","Mattermost"],"canonical_tables_unchanged":6,"synthetic_fixture_values":True,"n8n_bound":False,"temporal_bound":False,"model_inference_qualified":False,"execution_submitted":False,"production_authorized":False}
(p/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(json.dumps(r,sort_keys=True))
PY
