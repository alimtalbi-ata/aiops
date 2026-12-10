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
test "$GITHUB_REF_NAME" = archive/v3-e17-oci-delivery-20261210
test "${V3_CAPTURE_CONSOLES:-0}" = 1
root="$RUNNER_TEMP/n8n-private"
install -m 0700 -d "$root" "$RUNNER_TEMP/n8n-proof"
base=v3-spike/kit/compose.poc-source.yml
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
python3 v3-spike/kit/pocctl.py install
compose=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base")
# Use the repository's existing n8n tag and Python base; resolve actual digests.
timeout 300s docker pull --platform linux/amd64 n8nio/n8n:2.40.6
timeout 300s docker pull --platform linux/amd64 python:3.13-slim
export V3_N8N_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' n8nio/n8n:2.40.6)"
export V3_N8N_GATEWAY_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.13-slim)"
[[ "$V3_N8N_IMAGE" =~ ^(docker.io/)?n8nio/n8n@sha256:[a-f0-9]{64}$ ]]
[[ "$V3_N8N_GATEWAY_IMAGE" =~ ^(docker.io/)?(library/)?python@sha256:[a-f0-9]{64}$ ]]
export V3_N8N_ENCRYPTION_KEY="$(openssl rand -hex 32)"
export V3_N8N_INTAKE_TOKEN="$(openssl rand -hex 32)"
echo "::add-mask::$V3_N8N_ENCRYPTION_KEY"
echo "::add-mask::$V3_N8N_INTAKE_TOKEN"
core_token=$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")
[[ "$core_token" =~ ^[a-f0-9]{64}$ ]]
echo "::add-mask::$core_token"
test "$core_token" != "$V3_N8N_INTAKE_TOKEN"
unset core_token
n8=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base" -f v3-spike/kit/n8n/compose.yml --profile n8n-lab)
cleanup() {
  "${n8[@]}" stop n8n-intake >/dev/null 2>&1 || true
  rm -f "$root/capture-owner-secret" "$root/credentials.json" "$root/"*.log "$root/"*.json
}
trap cleanup EXIT
"${n8[@]}" config --quiet
"${n8[@]}" up -d --no-deps --no-build --pull never n8n-intake
test "$(docker network inspect --format '{{.Internal}}' "${project}_n8n_integration")" = true
test "$(docker network inspect --format '{{.Internal}}' "${project}_backend")" = true
cid=$("${n8[@]}" ps -q n8n-intake)
docker inspect "$cid" | python3 -c 'import json,sys; c,=json.load(sys.stdin); p=sys.argv[1]; assert set(c["NetworkSettings"]["Networks"])=={p+"_backend",p+"_n8n_integration"}; assert not c["HostConfig"]["PortBindings"] and not c["HostConfig"]["Privileged"]; assert c["HostConfig"]["ReadonlyRootfs"] and c["Config"]["User"]=="1000:1000"' "$project"
# Test actual n8n network namespace and credential separation before importing.
"${n8[@]}" run --rm --no-deps -T --entrypoint node n8n -e 'const dns=require("node:dns").promises; (async()=>{if(process.getuid()!==1000||process.env.V3_LAB_TOKEN||process.env.V3_N8N_INTAKE_TOKEN)throw Error("isolation"); await dns.lookup("n8n-intake"); try{await dns.lookup("core");throw Error("backend reachable")}catch(e){if(!["ENOTFOUND","EAI_AGAIN"].includes(e.code))throw e;} const r=await fetch("http://n8n-intake:8188/health");if(!r.ok)throw Error("gateway");})().catch(e=>{console.error(e.message);process.exit(1)})'
# Bootstrap owner before CLI imports, using the same volume and fixed loopback port.
start_n8n_ui() {
  ui=("${n8[@]}" -f v3-spike/kit/multiconsole/n8n-ui.compose.yml)
  "${ui[@]}" up -d --no-deps --no-build --pull never n8n
  ui_cid=$("${ui[@]}" ps -q n8n)
  trap '"${ui[@]}" stop n8n >/dev/null 2>&1 || true; cleanup' EXIT
  docker inspect "$ui_cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin);p=sys.argv[1];assert set(c["NetworkSettings"]["Networks"])=={p+"_n8n_integration",p+"_n8n_ui_edge"};assert not c["HostConfig"]["Privileged"];assert all(x["HostIp"]=="127.0.0.1" for v in c["HostConfig"]["PortBindings"].values() for x in v);assert not any(x.startswith(("V3_LAB_TOKEN=","V3_N8N_INTAKE_TOKEN=")) for x in c["Config"]["Env"])' "$project"
  bind=$("${ui[@]}" port n8n 5678)
  [[ "$bind" =~ ^127\.0\.0\.1:[0-9]+$ ]]
  export V3_N8N_UI_PORT="${bind##*:}"
  case "$V3_N8N_UI_PORT" in 7770|7777|7790) exit 1 ;; esac
  local stable=0 host="http://$bind"
  for i in $(seq 1 50); do
    if curl --noproxy '*' --silent --fail --max-time 2 "$host/healthz/readiness" >/dev/null &&
       curl --noproxy '*' --silent --fail --max-time 2 "$host/rest/settings" |
         python3 -c 'import json,sys; v=json.load(sys.stdin)["data"]; assert isinstance(v,dict) and bool(v)' 2>/dev/null; then
      stable=$((stable+1))
      if (( stable == 3 )); then
        echo "n8n ready: three consecutive JSON settings reads"; break
      fi
    else
      stable=0
    fi
    sleep 2
  done
  test "$stable" = 3
  export V3_N8N_FIXED_PORT="$V3_N8N_UI_PORT"
}
if [[ "${V3_CAPTURE_CONSOLES:-0}" == 1 ]]; then
  start_n8n_ui
  timeout --kill-after=5s 90s python3 v3-spike/kit/multiconsole/n8n-capture.py setup
  "${ui[@]}" stop n8n
fi
python3 v3-spike/kit/n8n/prepare-audit.py prepare "$root"
# Pipe the ephemeral credential into the disposable n8n container, not its logs.
"${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:credentials --input="$f"' < "$root/credentials.json" > "$root/credential-import.log" 2>&1 || { echo "Credential import failed (private logs suppressed)"; exit 1; }
rm "$root/credentials.json"
python3 - "$root/workflows.json" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]); first, *unused = json.loads(p.read_text())
assert first["id"] == "V3N8NWORKFLOW001" and len(unused) == 2
p.write_text(json.dumps([first]))
PY
"${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:workflow --input="$f"' < "$root/workflows.json" > "$root/workflow-import.log" 2>&1 || { echo "Workflow import failed (private logs suppressed)"; exit 1; }
echo "Actual n8n credential and workflow import PASS"
read_rows() {
"${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -At <<'SQL'
select coalesce(json_agg(row_to_json(q)), '[]'::json) from (
 select r.run_id,r.incident_id,r.mode,r.status,r.scenario_id,i.synthetic,i.payload->>'tenant' as tenant,
 (select count(*) from aiops.execution_receipts e where e.run_id=r.run_id) as execution_receipts,
 (select count(*) from aiops.run_stage_state s where s.run_id=r.run_id and s.state<>'PENDING') as nonpending_stages,
 (select count(*) from aiops.gates g where g.run_id=r.run_id) as gates
 from aiops.runs r join aiops.incidents i on i.incident_id=r.incident_id
 where r.scenario_id='N8N-SYNTHETIC-INTAKE' order by r.run_id
) q;
SQL
}
docker logs "$cid" > "$root/gateway-0.log" 2> "$root/gateway-0.stderr.log"
test ! -s "$root/gateway-0.log"
test "$(read_rows)" = '[]'

# One original CLI execution establishes the expected ID; no other scenario runs.
"${n8[@]}" run --rm --no-deps -T n8n execute --id=V3N8NWORKFLOW001 --rawOutput > "$root/seed.json" 2> "$root/seed.log"
wait_receipts() {
  local expected=$1 dest=$2 observed
  for i in 1 2 3 4 5; do
    docker logs "$cid" > "$dest" 2> "$root/gateway.stderr.log"
    observed=$(grep -c '^V3_N8N_GATEWAY_RECEIPT ' "$dest" || true)
    if [[ "$observed" = "$expected" ]]; then return 0; fi
    if (( observed > expected )); then break; fi
    sleep 1
  done
  echo "Unexpected gateway receipt count"; return 1
}
wait_receipts 1 "$root/gateway-seed.log"
read_rows > "$root/core-rows.json"
python3 - "$root" "$RUNNER_TEMP/n8n-proof" <<'PY'
import json, os, re, sys
from pathlib import Path
p,out=map(Path,sys.argv[1:])
raw=(p/"gateway-seed.log").read_text()
assert len(raw)<8000 and raw.count("\n")==1 and raw.startswith("V3_N8N_GATEWAY_RECEIPT ")
g=json.loads(raw.split(" ",1)[1])
row,=json.loads((p/"core-rows.json").read_text())
rid=g["run_id"]; iid="INC-N8N-LAB-VCENTER_API_DOWN-DEMO1"
assert re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
assert g["classification"]=="V3_N8N_SYNTHETIC_INTAKE_ONLY" and (g["run_id"],g["incident_id"],g["core_status"])==(rid,iid,"CREATED")
assert g["execution_submitted"] is g["action_authorized"] is g["production_authorized"] is False
assert row["run_id"]==rid and row["incident_id"]==iid and row["mode"]=="DEMO" and row["status"]=="CREATED"
assert row["synthetic"] is True and row["tenant"]=="synthetic-demo" and row["scenario_id"]=="N8N-SYNTHETIC-INTAKE"
assert (row["execution_receipts"],row["nonpending_stages"],row["gates"])==(0,0,0)
(out/"receipt.json").write_text(json.dumps({"classification":"V3_N8N_SINGLE_SYNTHETIC_SOURCE_SEED",
 "result":"PASS","source_sha":os.environ["GITHUB_SHA"],"cases":[{"run_id":rid,"incident_id":iid}],
 "production_authorized":False},sort_keys=True)+"\n")
PY

start_n8n_ui
status=0
timeout --kill-after=5s 170s python3 v3-spike/kit/multiconsole/n8n-capture.py || status=$?
if (( status == 0 )); then
  wait_receipts 2 "$root/gateway-ui.log"
else
  docker logs "$cid" > "$root/gateway-ui.log" 2> "$root/gateway-ui.stderr.log"
fi
read_rows > "$root/core-after-ui.json"
python3 - "$root" "$RUNNER_TEMP/n8n-proof" "$status" <<'PY'
import json,os,sys
from pathlib import Path
p,out=map(Path,sys.argv[1:3])
status=int(sys.argv[3])
before=(p/"gateway-seed.log").read_text().splitlines()
after=(p/"gateway-ui.log").read_text().splitlines()
assert len(before)==1 and len(after) in (1,2) and all(line==before[0] for line in after)
assert json.loads((p/"core-rows.json").read_text())==json.loads((p/"core-after-ui.json").read_text())
r=out/"capture"/"receipt.json"
post={"classification":"V3_N8N_SINGLE_NATIVE_UI_POSTCHECK","source_sha":os.environ["GITHUB_SHA"],
      "gateway_receipts_before":1,"gateway_receipts_after":len(after),"canonical_rows_unchanged":True,
      "browser_result_qualified":False,"production_authorized":False}
if status==0:
    data=json.loads(r.read_text())
    assert len(after)==2 and data["run_id"]==json.loads(after[-1].split(" ",1)[1])["run_id"]
    assert data["execution_requests_forwarded"]==1
    data.update(gateway_replay_verified=True,canonical_rows_unchanged=True,source_lab_only=True)
    r.write_text(json.dumps(data,sort_keys=True)+"\n")
    post["browser_result_qualified"]=True
(out/"ui-postcheck.json").write_text(json.dumps(post,sort_keys=True)+"\n")
PY
exit "$status"
