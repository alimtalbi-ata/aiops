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
root="$RUNNER_TEMP/n8n-private"
install -m 0700 -d "$root" "$RUNNER_TEMP/n8n-proof"
overlay=v3-spike/kit/n8n/compose.yml
if [[ "${V3_N8N_INSTALLED:-0}" == 1 ]]; then
  test "$GITHUB_REF_NAME" = qa/v3-console-demo-projection-20261206
  base="$V3_ROOT/receiver-inbox/bundle/compose.yml"
  project=v3-console-cold-ci
  test -f "$base"
  test -f "$V3_ROOT/receiver-proof/receipt.json"
  python3 - "$V3_ROOT/receiver-proof/receipt.json" "$RUNNER_TEMP/n8n-cold-proof/receipt.json" <<'PY'
import json,sys,subprocess
r,n=(json.load(open(p)) for p in sys.argv[1:])
assert r["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER" and r["result"]=="PASS" and (r["source_sha"],r["bom_sha256"]) in {("e582cf2cbce253e34354cd3adae120fb8d2079fc","sha256:99e4105178ac747149bdbaf6e15523e2f001b9b1518149980dc071eac2717b96"),("62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3","sha256:f00108bf25b4aa0523efb3dfbb661c9966ebb2545043022b51c00cb195aa6c9c")} and r["production_authorized"] is False
assert r["receiver_daemon"]==subprocess.check_output(["docker","info","--format","{{.ID}}"],text=True).strip()
assert n["classification"]=="V3_N8N_COMPANION_COLD_LOAD_ONLY" and n["result"]=="PASS" and n["production_authorized"] is False
for tag,identity in n["images"].items():
    assert subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",tag],text=True).strip()==identity
PY
  export V3_N8N_IMAGE=v3-n8n-native:ci
  export V3_N8N_GATEWAY_IMAGE=v3-n8n-gateway:ci
  overlay=v3-spike/kit/n8n/compose.installed.yml
  test -n "${V3_LAB_TOKEN:-}"
  compose=(docker compose --project-name "$project" -f "$base" -f "$V3_ROOT/receiver-inbox/bundle/compose.consoles.yml")
  test "$("${compose[@]}" ps --status running -q core | wc -l)" = 1
else
  test "${V3_N8N_INSTALLED:-0}" = 0
  base=v3-spike/kit/compose.poc-source.yml
  project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
  python3 v3-spike/kit/pocctl.py install
  compose=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base")
  # Reuse exact native images observed in historical intake run 47398472638.
  export V3_N8N_IMAGE=n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c
  export V3_N8N_GATEWAY_IMAGE=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
  timeout 300s docker pull --platform linux/amd64 "$V3_N8N_IMAGE"
  timeout 300s docker pull --platform linux/amd64 "$V3_N8N_GATEWAY_IMAGE"
  [[ "$V3_N8N_IMAGE" =~ ^(docker.io/)?n8nio/n8n@sha256:[a-f0-9]{64}$ ]]
  [[ "$V3_N8N_GATEWAY_IMAGE" =~ ^(docker.io/)?(library/)?python@sha256:[a-f0-9]{64}$ ]]
fi
export V3_N8N_ENCRYPTION_KEY="$(openssl rand -hex 32)"
export V3_N8N_INTAKE_TOKEN="$(openssl rand -hex 32)"
echo "::add-mask::$V3_N8N_ENCRYPTION_KEY"
echo "::add-mask::$V3_N8N_INTAKE_TOKEN"
if [[ "${V3_N8N_INSTALLED:-0}" == 1 ]]; then
  core_token="$V3_LAB_TOKEN"
else
  core_token=$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")
fi
[[ "$core_token" =~ ^[a-f0-9]{64}$ ]]
echo "::add-mask::$core_token"
test "$core_token" != "$V3_N8N_INTAKE_TOKEN"
unset core_token
n8=("${compose[@]}" -f "$PWD/$overlay" --profile n8n-lab)
cleanup() {
  "${n8[@]}" stop n8n-intake >/dev/null 2>&1 || true
  rm -f "$root/credentials.json" "$root/"*.log "$root/"*.json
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
  ready=false
  for i in $(seq 1 60); do
    if curl -fsS --max-time 3 "http://$bind/rest/settings" >/dev/null; then ready=true; break; fi
    sleep 2
  done
  test "$ready" = true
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
"${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:workflow --input="$f"' < "$root/workflows.json" > "$root/workflow-import.log" 2>&1 || { echo "Workflow import failed (private logs suppressed)"; exit 1; }
echo "Actual n8n credential and workflow import PASS"
docker logs "$cid" > "$root/gateway-0.log" 2> "$root/gateway-0.stderr.log"
test ! -s "$root/gateway-0.log"
count=0
for name in 1 2 3 1-repeat; do
  "${n8[@]}" run --rm --no-deps -T n8n execute --id="V3N8NWORKFLOW00${name:0:1}" --rawOutput > "$root/$name.json" 2> "$root/$name.log" || { echo "n8n execution $name failed (private logs suppressed)"; exit 1; }
  count=$((count+1))
  # No automatic execution retries: only wait for the already completed response log.
  for attempt in 1 2 3 4 5; do
    docker logs "$cid" > "$root/gateway-$name.log" 2> "$root/gateway-$name.stderr.log"
    observed=$(grep -c '^V3_N8N_GATEWAY_RECEIPT ' "$root/gateway-$name.log" || true)
    if [[ "$observed" = "$count" ]]; then break; fi
    if (( observed > count || attempt == 5 )); then echo "Gateway receipt count mismatch"; exit 1; fi
    sleep 1
  done
  echo "n8n invocation $name returned 0; gateway receipt count $count"
done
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
read_rows > "$root/core-rows.json"
test "$("${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*) from aiops.incidents where external_id like 'N8N-LAB-%'")" = 3
python3 v3-spike/kit/n8n/prepare-audit.py checkpoint "$root" > "$root/checkpoint.json"
mv "$root/checkpoint.json" "$RUNNER_TEMP/n8n-proof/core-checkpoint.json"
cat "$RUNNER_TEMP/n8n-proof/core-checkpoint.json"
python3 v3-spike/kit/n8n/prepare-audit.py audit "$root" > "$root/final.json"
mv "$root/final.json" "$RUNNER_TEMP/n8n-proof/receipt.json"
cat "$RUNNER_TEMP/n8n-proof/receipt.json"

if [[ "${V3_CAPTURE_CONSOLES:-0}" == 1 ]]; then
  start_n8n_ui
  test "$V3_N8N_UI_PORT" = "$V3_N8N_FIXED_PORT"
  status=0
  python3 v3-spike/kit/multiconsole/n8n-capture.py || status=$?
  docker logs "$cid" > "$root/gateway-ui.log" 2> "$root/gateway-ui.stderr.log"
  read_rows > "$root/core-after-ui.json"
  python3 - "$root" "$RUNNER_TEMP/n8n-proof" "$status" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
before=(p/"gateway-1-repeat.log").read_text().splitlines()
after=(p/"gateway-ui.log").read_text().splitlines()
out=pathlib.Path(sys.argv[2])
status=int(sys.argv[3])
assert len(before)==4 and len(after) in (4,5) and after[:4]==before
if len(after)==5:
    assert after[4]==before[0]
assert json.loads((p/"core-rows.json").read_text())==json.loads((p/"core-after-ui.json").read_text())
checkpoint={"classification":"V3_N8N_UI_POSTCHECK","source_sha":__import__("os").environ["GITHUB_SHA"],
            "gateway_receipts_before":4,"gateway_receipts_after":len(after),
            "canonical_rows_unchanged":True,"browser_result_qualified":False,
            "production_authorized":False}
(out/"ui-postcheck.json").write_text(json.dumps(checkpoint,sort_keys=True)+"\n")
if status==0:
    assert len(after)==5
    r=out/"capture"/"receipt.json"; data=json.loads(r.read_text())
    assert data["run_id"]==json.loads(after[4].split(" ",1)[1])["run_id"]
    assert data["execution_requests_forwarded"]==1
    data["gateway_replay_verified"]=True
    data["canonical_rows_unchanged"]=True
    r.write_text(json.dumps(data,sort_keys=True)+"\n")
    checkpoint["browser_result_qualified"]=True
    (out/"ui-postcheck.json").write_text(json.dumps(checkpoint,sort_keys=True)+"\n")
PY
  exit "$status"
fi
