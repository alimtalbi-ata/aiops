# Called only by the already guarded bound-incident-ci.sh after four-app verification.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
test "$(id -u)" != 0
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
source v3-spike/kit/multiconsole/shared-base.sh
v3_install_or_reuse
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
compose=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml --profile orchestration)
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal-postgres
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal
"${compose[@]}" build worker
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 worker
v3_install_or_reuse
binding="$(cat "$V3_SHARED_ROOT/incident-binding.json")"
"${compose[@]}" exec -T -e AIOPS_V3_BOUND_READBACK_CI=1 -e "V3_BOUND_SOURCE_SHA=$GITHUB_SHA" -e "V3_BOUND_BINDING_JSON=$binding" worker python - < v3-spike/kit/multiconsole/bound-temporal-readback.py > "$RUNNER_TEMP/temporal-bound.json"
python3 - "$V3_SHARED_ROOT" "$RUNNER_TEMP/temporal-bound.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);b=json.loads((p/"incident-binding.json").read_text());r=json.loads(pathlib.Path(sys.argv[2]).read_text())
assert r["classification"]=="V3_TEMPORAL_CANONICAL_READBACK_ONLY" and r["result"]=="PASS" and r["source_sha"]==b["source_sha"]
assert r["run_id"]==b["run_id"] and r["incident_id"]==b["incident_id"] and r["workflow_id"]=="V3-READBACK-"+b["run_id"]
assert r["evidence"]==b["evidence"] and r["activity_completions"]==1 and r["operational_decision"]=="DENY"
assert r["core_status"]=="CREATED" and r["policy_gate"]=="SIMULATE" and r["execution_submitted"] is False and r["production_authorized"] is False
(p/"temporal-readback.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
