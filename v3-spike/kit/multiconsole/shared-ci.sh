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
root="$RUNNER_TEMP/shared-private"
install -m 0700 -d "$root"
base=v3-spike/kit/compose.poc-source.yml
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
python3 v3-spike/kit/pocctl.py install
kit=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base" --profile orchestration)
printf '%s\n' "$GITHUB_SHA" > "$V3_SHARED_ROOT/source-sha"
for svc in postgres core twin evidence policy; do
  "${kit[@]}" ps -q "$svc" > "$V3_SHARED_ROOT/$svc.id"
  test -s "$V3_SHARED_ROOT/$svc.id"
done
export V3_SHARED_BASE=1
source v3-spike/kit/multiconsole/shared-base.sh
v3_install_or_reuse
"${kit[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal-postgres
"${kit[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 temporal
"${kit[@]}" build worker
"${kit[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 worker
bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" temporal-ui "${kit[@]}"
for tag in prom/prometheus:v3.14.0 grafana/grafana:13.2.2 prom/alertmanager:v0.34.1 n8nio/n8n:2.40.6 python:3.13-slim; do
  timeout 300s docker pull --platform linux/amd64 "$tag"
done
export V3_PROMETHEUS_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/prometheus:v3.14.0)"
export V3_GRAFANA_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' grafana/grafana:13.2.2)"
export V3_ALERTMANAGER_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/alertmanager:v0.34.1)"
export V3_N8N_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' n8nio/n8n:2.40.6)"
export V3_N8N_GATEWAY_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.13-slim)"
for key in V3_PROMETHEUS_IMAGE V3_GRAFANA_IMAGE V3_ALERTMANAGER_IMAGE V3_N8N_IMAGE V3_N8N_GATEWAY_IMAGE; do [[ "${!key}" =~ @sha256:[a-f0-9]{64}$ ]]; done
export V3_GRAFANA_PASSWORD="$(openssl rand -hex 32)"
export V3_N8N_ENCRYPTION_KEY="$(openssl rand -hex 32)"
export V3_N8N_INTAKE_TOKEN="$(openssl rand -hex 32)"
for key in V3_GRAFANA_PASSWORD V3_N8N_ENCRYPTION_KEY V3_N8N_INTAKE_TOKEN; do echo "::add-mask::${!key}"; done
n8=("${kit[@]}" -f v3-spike/kit/observability/compose.yml -f v3-spike/kit/multiconsole/alerting.compose.yml -f v3-spike/kit/n8n/compose.yml --profile observability --profile n8n-lab)
all=("${n8[@]}" -f v3-spike/kit/multiconsole/n8n-ui.compose.yml)
gamma_pid=""
cleanup() {
  if [[ -n "$gamma_pid" ]]; then kill "$gamma_pid" 2>/dev/null || true; fi
  if [[ -f "$V3_SHARED_ROOT/mattermost-relay.pid" ]]; then
    kill "$(cat "$V3_SHARED_ROOT/mattermost-relay.pid")" 2>/dev/null || true
  fi
  # Only this disposable runner's exact project containers.
  for p in v3-glpi-ci v3-mm-ci "$project"; do
    mapfile -t ids < <(docker ps -q --filter "label=com.docker.compose.project=$p")
    if (( ${#ids[@]} )); then docker stop "${ids[@]}" >/dev/null 2>&1 || true; fi
  done
  rm -f "$root/credentials.json" "$root/"*.log "$root/workflows.json" "$root/cli.json"
}
trap cleanup EXIT
"${all[@]}" config --quiet
for svc in alertmanager prometheus grafana; do
  bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" "$svc" --recreate "${all[@]}"
done
"${n8[@]}" up -d --no-deps --no-build --pull never n8n-intake
gateway=$("${n8[@]}" ps -q n8n-intake)
"${n8[@]}" run --rm --no-deps -T --entrypoint node n8n -e 'const dns=require("node:dns").promises;(async()=>{if(process.getuid()!==1000||process.env.V3_LAB_TOKEN||process.env.V3_N8N_INTAKE_TOKEN)throw Error("credential fence");await dns.lookup("n8n-intake");try{await dns.lookup("core");throw Error("backend reachable")}catch(e){if(!["ENOTFOUND","EAI_AGAIN"].includes(e.code))throw e;} if(!(await fetch("http://n8n-intake:8188/health")).ok)throw Error("gateway");})().catch(e=>{console.error(e.message);process.exit(1)})'
python3 v3-spike/kit/n8n/prepare-audit.py prepare "$root"
# Pipe the ephemeral credential into the disposable n8n container, not its logs.
"${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:credentials --input="$f"' < "$root/credentials.json" > "$root/credential-import.log" 2>&1 || { echo "Credential import failed (private logs suppressed)"; exit 1; }
rm "$root/credentials.json"
"${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:workflow --input="$f"' < "$root/workflows.json" > "$root/workflow-import.log" 2>&1 || { echo "Workflow import failed (private logs suppressed)"; exit 1; }
echo "Actual n8n credential and workflow import PASS"

# One already-qualified family only: new tuple and cross-service proof, no full business replay.
"${n8[@]}" run --rm --no-deps -T n8n execute --id=V3N8NWORKFLOW001 --rawOutput > "$root/cli.json" 2> "$root/cli.log"
for i in 1 2 3 4 5; do
  docker logs "$gateway" > "$root/gateway.log" 2> "$root/gateway.stderr.log"
  [[ "$(grep -c '^V3_N8N_GATEWAY_RECEIPT ' "$root/gateway.log" || true)" == 1 ]] && break
  sleep 1
done
"${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select coalesce(json_agg(row_to_json(q)),'[]'::json) from (select r.run_id,r.incident_id,r.status,r.mode,i.synthetic,i.payload->>'tenant' as tenant,(select count(*) from aiops.execution_receipts e where e.run_id=r.run_id) as execution_receipts from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id where r.scenario_id='N8N-SYNTHETIC-INTAKE') q" > "$root/intake-sql.json"
python3 - "$root" "$V3_SHARED_ROOT" <<'PY'
import json,pathlib,re,sys
p=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
line,=(p/"gateway.log").read_text().splitlines()
assert line.startswith("V3_N8N_GATEWAY_RECEIPT ")
g=json.loads(line.split(" ",1)[1]);r,=json.loads((p/"intake-sql.json").read_text())
assert re.fullmatch("RUN-[A-F0-9]{16}",r["run_id"]) and r["run_id"]==g["run_id"]
assert r["incident_id"]==g["incident_id"]=="INC-N8N-LAB-VCENTER_API_DOWN-DEMO1"
assert r["status"]==g["core_status"]=="CREATED" and r["mode"]=="DEMO" and r["synthetic"] is True and r["tenant"]=="synthetic-demo" and r["execution_receipts"]==0
assert g["execution_submitted"] is False and g["action_authorized"] is False and g["production_authorized"] is False
(out/"intake.json").write_text(json.dumps(r,sort_keys=True)+"\n")
PY
"${all[@]}" up -d --no-deps --no-build --pull never n8n
"${kit[@]}" exec -T worker python - < v3-spike/kit/poc-temporal-boundary-smoke.py > "$V3_SHARED_ROOT/temporal-boundary.json"
ui=$("${kit[@]}" port temporal-ui 8080)
[[ "$ui" =~ ^127\.0\.0\.1:[0-9]+$ ]]
python3 v3-spike/kit/poc-temporal-ui-smoke.py "http://$ui" "$V3_SHARED_ROOT/temporal-boundary.json" > "$V3_SHARED_ROOT/temporal-ui.json"
# GLPI and Mattermost use the same seeded run and stores; leave them alive for final simultaneous checks.
V3_CAPTURE_CONSOLES=0 bash v3-spike/kit/multiconsole/glpi-ci.sh
bash v3-spike/kit/multiconsole/mattermost-ci.sh
python3 v3-spike/kit/poc-gamma.py > "$root/gamma.log" 2>&1 &
gamma_pid=$!
for i in $(seq 1 30); do
  if grep -Eq '^POC GAMMA: http://127\.0\.0\.1:[0-9]+$' "$root/gamma.log"; then break; fi
  kill -0 "$gamma_pid"
  sleep 1
done
gamma=$(sed -n 's/^POC GAMMA: //p' "$root/gamma.log")
[[ "$gamma" =~ ^http://127\.0\.0\.1:[0-9]+$ ]]
prom=$("${all[@]}" port prometheus 9090)
graf=$("${all[@]}" port grafana 3000)
am=$("${all[@]}" port alertmanager 9093)
n8url=$("${all[@]}" port n8n 5678)
v3_install_or_reuse
for svc in postgres core twin evidence policy temporal-postgres temporal worker temporal-ui prometheus grafana alertmanager n8n-intake n8n; do
  cid=$("${all[@]}" ps -q "$svc")
  test -n "$cid"
  docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin);assert c["State"]["Running"] and not c["HostConfig"]["Privileged"];assert all(p["HostIp"]=="127.0.0.1" and p["HostPort"] not in ("7770","7777","7790") for a in (c["HostConfig"]["PortBindings"] or {}).values() for p in a);assert not any(m["Destination"]=="/var/run/docker.sock" for m in c["Mounts"]);print(json.dumps({"service":sys.argv[1],"container_id":c["Id"],"image_id":c["Image"],"networks":sorted(c["NetworkSettings"]["Networks"])},sort_keys=True))' "$svc" >> "$V3_SHARED_ROOT/services.jsonl"
done
for p in v3-glpi-ci v3-mm-ci; do
  mapfile -t ids < <(docker ps -q --filter "label=com.docker.compose.project=$p")
  expected=2
  [[ "$p" == v3-mm-ci ]] && expected=3
  test "${#ids[@]}" = "$expected"
  for cid in "${ids[@]}"; do
    docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin);assert c["State"]["Running"] and not c["HostConfig"]["Privileged"];print(json.dumps({"service":sys.argv[1]+"/"+c["Config"]["Labels"]["com.docker.compose.service"],"container_id":c["Id"],"image_id":c["Image"],"networks":sorted(c["NetworkSettings"]["Networks"])},sort_keys=True))' "$p" >> "$V3_SHARED_ROOT/services.jsonl"
  done
done
kill -0 "$(cat "$V3_SHARED_ROOT/mattermost-relay.pid")"
"${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select json_build_object('aiops_runs_total',count(*),'aiops_runs_running',count(*) filter(where status='RUNNING'),'aiops_runs_blocked',count(*) filter(where status='BLOCKED'),'aiops_runs_resolved',count(*) filter(where status='RESOLVED')) from aiops.runs" > "$V3_SHARED_ROOT/core-counts.json"
cp "$RUNNER_TEMP/glpi-proof/receipt.json" "$V3_SHARED_ROOT/glpi.json"
cp "$RUNNER_TEMP/mm-proof/receipt.json" "$V3_SHARED_ROOT/mattermost.json"
python3 v3-spike/kit/multiconsole/shared-probe.py "$gamma" "http://$prom" "http://$graf" "http://$am" "http://$n8url" "$V3_SHARED_ROOT"
