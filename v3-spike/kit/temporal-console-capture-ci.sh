#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
root="$RUNNER_TEMP/temporal-console"
install -m 0700 -d "$root" "$root/capture"
python3 v3-spike/kit/pocctl.py install
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
compose=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml --profile orchestration)
core=$("${compose[@]}" ps -q core)
evidence=$("${compose[@]}" ps -q evidence)
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal-postgres
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal
"${compose[@]}" build worker
"${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 worker
test "$core" = "$("${compose[@]}" ps -q core)"
test "$evidence" = "$("${compose[@]}" ps -q evidence)"
bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" temporal-ui "${compose[@]}"
ui=$("${compose[@]}" port temporal-ui 8080)
[[ "$ui" =~ ^127\.0\.0\.1:[0-9]+$ ]]
case "${ui##*:}" in 7770|7777|7790) exit 1 ;; esac
test "$("${compose[@]}" exec -T temporal-ui printenv TEMPORAL_DISABLE_WRITE_ACTIONS)" = true
ui_image=$("${compose[@]}" images -q temporal-ui)
docker image inspect --format '{{json .RepoDigests}}' "$ui_image" > "$root/ui-digests.json"
python3 -c 'import json,sys; assert any(x.startswith("temporalio/ui@sha256:") for x in json.load(open(sys.argv[1])))' "$root/ui-digests.json"
# One fresh boundary-only workflow is required to populate this disposable UI.
# No E17/E32/Enterprise business incident or remediation is executed.
"${compose[@]}" exec -T worker python - < v3-spike/kit/poc-temporal-boundary-smoke.py > "$root/boundary.json"
python3 v3-spike/kit/poc-temporal-ui-smoke.py "http://$ui" "$root/boundary.json" > "$root/ui-before.json"
run=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_id"])' "$root/boundary.json")
[[ "$run" =~ ^RUN-[A-F0-9]{16}$ ]]
snapshot() {
  for table in runs run_events evidence gates command_receipts execution_receipts; do
    "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
  done
}
test "$("${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*) from aiops.execution_receipts where run_id='$run' and workflow_id='$run'")" = 1
snapshot > "$root/sql-before.txt"
status=0
python3 v3-spike/kit/poc-temporal-ui-capture.py "http://$ui" "$root/ui-before.json" "$root/capture" || status=$?
python3 v3-spike/kit/poc-temporal-ui-smoke.py "http://$ui" "$root/boundary.json" > "$root/ui-after.json"
cmp "$root/ui-before.json" "$root/ui-after.json"
snapshot > "$root/sql-after.txt"
cmp "$root/sql-before.txt" "$root/sql-after.txt"
python3 - "$root" "$status" <<'PY'
import hashlib,json,os,pathlib,sys
p=pathlib.Path(sys.argv[1])
r=json.loads((p/"ui-before.json").read_text())
r.update(source_sha=os.environ["GITHUB_SHA"],classification="V3_TEMPORAL_CONSOLE_API_CHECKPOINT",
         browser_qualified=sys.argv[2]=="0",sql_unchanged=True,history_unchanged=True,
         business_campaign_executed=False,ui_digests=json.loads((p/"ui-digests.json").read_text()))
(p/"checkpoint.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(json.dumps(r,sort_keys=True))
PY
exit "$status"
