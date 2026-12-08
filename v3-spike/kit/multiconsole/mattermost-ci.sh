#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
campaign="${V3_MM_MEASURED_CAMPAIGN:-0}"
if [[ "$campaign" == 1 ]]; then
  test "$V3_ROOT" = /tmp/aiops-v3-ci
  test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
else
  test "$campaign" = 0
  test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
fi
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
export MM_LAB_BACKEND_MODE=real
export MM_LAB_IMAGE=mattermost/mattermost-team-edition:12.1.0
export MM_LAB_COMMAND_URL=http://callback:8080/api/v1/mattermost/command
export MM_DB_PASSWORD="$(openssl rand -hex 24)"
echo "::add-mask::$MM_DB_PASSWORD"
export MM_LAB_BINDING_DIR="$(mktemp -d "$RUNNER_TEMP/mm-binding.XXXXXX")"
export MM_LAB_BINDING_FILE="$MM_LAB_BINDING_DIR/binding.json"
root="$RUNNER_TEMP/mm-proof"
install -m 0700 -d "$root"
export MM_LAB_PROOF_FILE="$MM_LAB_BINDING_DIR/receipt.json"
export MM_LAB_BROWSER_LOGIN_FILE="$RUNNER_TEMP/mm-browser-login.json"
export MM_LAB_PORT="$(python3 - <<'PY'
import socket
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    print(s.getsockname()[1])
PY
)"
case "$MM_LAB_PORT" in 7770|7777|7790) exit 1 ;; esac
historical="${V3_MM_MEASURED_HISTORY:-0}"
if [[ "$historical" == 1 ]]; then
  [[ "$GITHUB_REF_NAME" == v3-spike/po-shared-runtime-20261204 || "$GITHUB_REF_NAME" == qa/v3-convergence-e32-receipt-20261207 || "$GITHUB_REF_NAME" == archive/v3-e32-central-negative-mattermost-20261208 ]]
  test "${V3_SHARED_BASE:-0}" = 0
  test "${V3_SHARED_DYNAMIC_BINDING:-0}" = 0
  test "${V3_MM_E12:-0}" = 0
  test -z "${V3_LAB_TOKEN:-}"
  if [[ "$campaign" == 1 ]]; then
    python3 v3-spike/kit/multiconsole/measured-campaign-dossiers.py "$root/historical-dossiers.json"
    cmp "$root/historical-dossiers.json" "$RUNNER_TEMP/glpi-proof/historical-dossiers.json"
    campaign_pg="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["service_ids"]["postgres"])' "$root/historical-dossiers.json")"
    [[ "$campaign_pg" =~ ^[a-f0-9]{64}$ ]]
  else
    archive="$RUNNER_TEMP/enterprise-historical.zip"
    test -f "$archive" && test -O "$archive" && test ! -L "$archive"
    if [[ "$GITHUB_REF_NAME" == qa/v3-convergence-e32-receipt-20261207 || "$GITHUB_REF_NAME" == archive/v3-e32-central-negative-mattermost-20261208 ]]; then
      test "$GITHUB_REF_NAME" = "archive/v3-e32-central-negative-mattermost-20261208"
      python3 v3-spike/kit/multiconsole/e32-negative-console-export.py "$archive" "$root/e32-export" --expected-zip-sha256 "sha256:470436d25d0ae351f9f8c5c845b956b2f0854e56d84f03f28a3e8fb6c01fc536"
      python3 - "$root" <<'PY'
import json,sys,pathlib
root=pathlib.Path(sys.argv[1])
p=json.loads((root/'e32-export/gamma-case.json').read_text())
d=json.loads((root/'e32-export/console-dossier.json').read_text())
c=p['case']
assert (c['run_id'],c['incident_id'],c['temporal_run_id'],c['core_status'],c['component_verdict'])==('RUN-DA1D95B8378918DE','INC-CI-INGEST-bde0b81656fbfc00eb36fb25996e3640','01a25629-0442-72f8-b3b2-67780835bf6e','BLOCKED','NOT_RECOVERED')
d.update(classification='V3_E32_NATIVE_NEGATIVE_SIGNED_HISTORICAL_CONSOLE_DOSSIERS',recorded_core_status=c['core_status'],recorded_core_version=c['core_version'],cases=[{
    'run_id':c['run_id'],'incident_id':c['incident_id'],'incident_type':c['incident_type'],
    'verdict':c['component_verdict'],'evidence':list(c['original_signals'].values()),
    'glpi':d['glpi'],'mattermost':d['mattermost'],'text_sha256':d['text_sha256']}])
(root/'historical-dossiers.json').write_text(json.dumps(d,sort_keys=True))
PY
    else
      python3 v3-spike/kit/multiconsole/measured-demo-dossiers.py "$archive" b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5 "$root/historical-dossiers.json"
    fi
  fi
else
  source v3-spike/kit/multiconsole/shared-base.sh
  v3_install_or_reuse
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
kit=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml)
for pair in core:810 twin:811 evidence:812 policy:813; do
  endpoint=$("${kit[@]}" port "${pair%:*}" "${pair#*:}")
  [[ "$endpoint" =~ ^127\.0\.0\.1:[0-9]+$ ]]
  case "${endpoint##*:}" in 7770|7777|7790) exit 1 ;; esac
  name="${pair%:*}"
  export "${name^^}_PORT=${endpoint##*:}"
done
export V3_LAB_TOKEN="$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")"
echo "::add-mask::$V3_LAB_TOKEN"
fi
mm=(docker compose --project-name v3-mm-ci -f v3-spike/kit/mattermost-native.compose.yml)
test -z "$(docker ps -aq --filter label=com.docker.compose.project=v3-mm-ci)"
relay_pid=""
cleanup() {
  local status=$?
  if [[ "${V3_SHARED_BASE:-0}" == 1 && "$status" == 0 && -n "$relay_pid" ]]; then
    printf "%s\n" "$relay_pid" > "$V3_SHARED_ROOT/mattermost-relay.pid"
    printf "%s\n" "$MM_LAB_BINDING_DIR" > "$V3_SHARED_ROOT/mattermost-binding.path"
    rm -f "$MM_LAB_BROWSER_LOGIN_FILE" "$MM_LAB_PROOF_FILE"
    return
  fi
  if [[ -n "$relay_pid" ]]; then kill "$relay_pid" 2>/dev/null || true; wait "$relay_pid" 2>/dev/null || true; fi
  "${mm[@]}" stop callback mattermost db >/dev/null 2>&1 || true
  rm -f "$MM_LAB_BINDING_FILE" "$MM_LAB_BINDING_DIR/expected.json" "$MM_LAB_BINDING_DIR/gamma.sock" "$MM_LAB_PROOF_FILE" "$MM_LAB_BROWSER_LOGIN_FILE"
}
trap cleanup EXIT
"${mm[@]}" config --quiet
"${mm[@]}" pull
"${mm[@]}" up -d
test "$(docker network inspect --format '{{.Internal}}' v3-mm-ci_backend)" = true
for svc in db mattermost callback; do
  cid=$("${mm[@]}" ps -q "$svc")
  docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin); expected={"db":{"v3-mm-ci_backend"},"mattermost":{"v3-mm-ci_backend","v3-mm-ci_edge"},"callback":{"v3-mm-ci_edge"}}; assert set(c["NetworkSettings"]["Networks"])==expected[sys.argv[1]];assert not c["HostConfig"]["Privileged"];assert all(p["HostIp"]=="127.0.0.1" for v in (c["HostConfig"]["PortBindings"] or {}).values() for p in v);assert not any(m["Destination"]=="/var/run/docker.sock" for m in c["Mounts"])' "$svc"
  docker image inspect --format '{{json .RepoDigests}}' "$(docker inspect --format '{{.Image}}' "$cid")" > "$root/$svc-digests.json"
done
ready=false
for i in $(seq 1 120); do
  if curl -fsS --max-time 5 "http://127.0.0.1:$MM_LAB_PORT/api/v4/system/ping" >/dev/null; then ready=true; break; fi
  sleep 3
done
test "$ready" = true
python3 v3-spike/kit/mattermost-native-smoke.py
python3 v3-spike/kit/mattermost-native-relay.py &
relay_pid=$!
for i in $(seq 1 30); do
  [[ -S "$MM_LAB_BINDING_DIR/gamma.sock" ]] && break
  kill -0 "$relay_pid"
  sleep 1
done
test -S "$MM_LAB_BINDING_DIR/gamma.sock"
snapshot() {
  for table in runs run_events evidence gates command_receipts execution_receipts; do
    if [[ "$campaign" == 1 ]]; then
      docker exec "$campaign_pg" psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
    else
      "${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
    fi
  done
}
if [[ "$historical" == 1 ]]; then
  if [[ "$campaign" == 1 ]]; then snapshot > "$root/canonical-before.txt"; fi
  MM_LAB_EXECUTE=1 python3 v3-spike/kit/mattermost-native-smoke.py
  if [[ "${V3_MM_E32_BROWSER:-0}" == 1 ]]; then
    [[ "$GITHUB_REF_NAME" == qa/v3-convergence-e32-receipt-20261207 || "$GITHUB_REF_NAME" == archive/v3-e32-central-negative-mattermost-20261208 ]]
    test "$campaign" = 0
    python3 v3-spike/kit/multiconsole/mattermost-capture.py
    python3 - "$MM_LAB_PROOF_FILE" "$root/capture/receipt.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text());b=json.loads(pathlib.Path(sys.argv[2]).read_text())
assert b["classification"]=="V3_NATIVE_MATTERMOST_E32_HISTORICAL_CAPTURE" and b["result"]=="PASS" and b["source_sha"]==r["source_sha"]
assert b["run_id"]==r["cases"][0]["run_id"] and b["text_sha256"]==r["cases"][0]["text_sha256"]
assert b["business_requests_forwarded"]==0 and b["native_commands_forwarded"]==1
r["browser_qualified"]=True
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
  fi
  # The existing callback must deny invalid command scopes and unavailable history.
  "${mm[@]}" exec -T callback python - <<'PY'
import json,urllib.parse,urllib.request,urllib.error
b=json.load(open("/binding/binding.json"))
for text in ("history RUN-0000000000000000","incident","remediate"):
    body=urllib.parse.urlencode({"token":b["token"],"channel_id":b["channel_id"],"command":"/aiops","text":text}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/api/v1/mattermost/command",data=body),timeout=10)
    except urllib.error.HTTPError as e:
        assert e.code==403 and json.load(e)["policy"]=="DENY"
    else: raise ValueError("unexpected command accepted")
PY
  kill "$relay_pid"; wait "$relay_pid" || true; relay_pid=""
  "${mm[@]}" exec -T callback python - <<'PY'
import json,urllib.parse,urllib.request,urllib.error
b=json.load(open("/binding/binding.json"));m=json.load(open("/binding/expected.json"))
body=urllib.parse.urlencode({"token":b["token"],"channel_id":b["channel_id"],"command":"/aiops","text":"history "+m["cases"][0]["run_id"]}).encode()
try:
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/api/v1/mattermost/command",data=body),timeout=10)
except urllib.error.HTTPError as e:
    assert e.code==403 and json.load(e)["policy"]=="DENY"
else: raise ValueError("missing backend accepted")
PY
  if [[ "$campaign" == 1 ]]; then
    snapshot > "$root/canonical-after.txt"
    cmp "$root/canonical-before.txt" "$root/canonical-after.txt"
    python3 v3-spike/kit/multiconsole/measured-campaign-dossiers.py "$root/historical-after-dossiers.json"
    cmp "$root/historical-dossiers.json" "$root/historical-after-dossiers.json"
  fi
  python3 - "$MM_LAB_PROOF_FILE" "$campaign" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
campaign=sys.argv[2]=="1"
r.update(foreign_run_denied=True,action_command_denied=True,backend_unavailable_denied=True,core_runtime_started=False)
if campaign:
    r.update(same_campaign_runtime_verified=True,canonical_tables_unchanged=6,existing_core_runtime=True)
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
  mv "$MM_LAB_PROOF_FILE" "$root/historical-receipt.json"
  exit 0
fi
snapshot > "$RUNNER_TEMP/mm-before.txt"
MM_LAB_EXECUTE=1 python3 v3-spike/kit/mattermost-native-smoke.py
capture_status=0
if [[ "${V3_SHARED_BASE:-0}" != 1 ]]; then
  python3 v3-spike/kit/multiconsole/mattermost-capture.py || capture_status=$?
fi
snapshot > "$RUNNER_TEMP/mm-after.txt"
cmp "$RUNNER_TEMP/mm-before.txt" "$RUNNER_TEMP/mm-after.txt"
if [[ "${V3_SHARED_BASE:-0}" == 1 ]]; then
  python3 - "$MM_LAB_PROOF_FILE" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
r.update(canonical_tables_unchanged=6,backend_unavailable_denied=False,browser_qualified=False,enterprise_runtime_qualified=False,shared_runtime=True)
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
  mv "$MM_LAB_PROOF_FILE" "$root/receipt.json"
  exit 0
fi
kill "$relay_pid"
wait "$relay_pid" || true
relay_pid=""
"${mm[@]}" exec -T callback python - <<'PY'
import json,urllib.parse,urllib.request,urllib.error
binding=json.load(open("/binding/binding.json"))
body=urllib.parse.urlencode({"token":binding["token"],"channel_id":binding["channel_id"],"command":"/aiops","text":"incident"}).encode()
try:
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/api/v1/mattermost/command",data=body),timeout=20)
except urllib.error.HTTPError as exc:
    assert exc.code==403
    assert json.load(exc)["policy"]=="DENY"
else:
    raise RuntimeError("unavailable real backend did not fail closed")
PY
python3 - "$MM_LAB_PROOF_FILE" "$capture_status" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
r.update(canonical_tables_unchanged=6,backend_unavailable_denied=True,browser_qualified=sys.argv[2]=="0",enterprise_runtime_qualified=False)
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(p.read_text())
PY
mv "$MM_LAB_PROOF_FILE" "$root/receipt.json"
exit "$capture_status"
