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
root="$RUNNER_TEMP/n8n-bootstrap-private"
proof="$RUNNER_TEMP/n8n-bootstrap-proof"
mkdir -m 0700 "$root" "$proof"
image=n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c
timeout 300s docker pull --platform linux/amd64 "$image"
printf '{"image":"%s"}\n' "$image" > "$proof/image.json"
name="v3-n8n-bootstrap-$GITHUB_RUN_ID"
volume="$name-data"
network="$name-edge"
docker volume create "$volume" >/dev/null
docker network create "$network" >/dev/null
cleanup() {
  timeout 20s docker rm -f "$name" >/dev/null 2>&1 || true
  timeout 20s docker network rm "$network" >/dev/null 2>&1 || true
  timeout 20s docker volume rm "$volume" >/dev/null 2>&1 || true
  rm -f "$root/browser-state.json" "$root/env" "$root/workflow.json" "$root/import.log"
}
trap cleanup EXIT
key="$(openssl rand -hex 32)"
echo "::add-mask::$key"
printf 'N8N_ENCRYPTION_KEY=%s\nN8N_SECURE_COOKIE=false\nN8N_DIAGNOSTICS_ENABLED=false\nN8N_VERSION_NOTIFICATIONS_ENABLED=false\nN8N_TEMPLATES_ENABLED=false\nN8N_BLOCK_ENV_ACCESS_IN_NODE=true\nN8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true\nN8N_LOG_LEVEL=error\n' "$key" > "$root/env"
unset key
common=(--user 1000:1000 --cap-drop ALL --security-opt no-new-privileges:true --env-file "$root/env" -v "$volume:/home/node/.n8n")
# No Core, callback, or product data exists in this runner.
start() {
  docker run -d --name "$name" --network "$network" -p "127.0.0.1:${V3_N8N_FIXED_PORT:-}:5678" "${common[@]}" "$image" >/dev/null
  docker inspect "$name" | python3 -c 'import json,sys;c,=json.load(sys.stdin);assert set(c["NetworkSettings"]["Networks"])=={sys.argv[1]};assert not c["HostConfig"]["Privileged"] and c["Config"]["User"]=="1000:1000";assert all(p["HostIp"]=="127.0.0.1" and p["HostPort"] not in ("7770","7777","7790") for a in c["HostConfig"]["PortBindings"].values() for p in a);assert not any(x.startswith(("V3_LAB_TOKEN=","V3_N8N_INTAKE_TOKEN=")) for x in c["Config"]["Env"])' "$network"
  bind=$(docker port "$name" 5678/tcp)
  [[ "$bind" =~ ^127\.0\.0\.1:[0-9]+$ ]]
  export V3_N8N_PREFLIGHT_ORIGIN="http://$bind"
  export V3_N8N_FIXED_PORT="${bind##*:}"
  for i in $(seq 1 60); do
    if curl -fsS --max-time 3 "$V3_N8N_PREFLIGHT_ORIGIN/rest/settings" >/dev/null; then return; fi
    sleep 2
  done
  return 1
}
start
echo "First native n8n server ready"
timeout --kill-after=5s 90s python3 -u v3-spike/kit/multiconsole/ui-bootstrap-capture.py setup
echo "Native owner setup process completed"
timeout 30s docker rm -f "$name" >/dev/null
# Native import of the existing workflow, unchanged except its explicit demo identity.
# No credential is imported, and no workflow invocation is made.
python3 - "$root/workflow.json" <<'PY'
import json,pathlib,sys
w=json.loads(pathlib.Path("integration/n8n/v3/incident-to-run.json").read_text())
assert w["active"] is False and len(w["nodes"])==2
w["id"]="V3N8NBOOTSTRAP01"
pathlib.Path(sys.argv[1]).write_text(json.dumps([w]))
PY
timeout --kill-after=5s 90s docker run --rm -i --network none "${common[@]}" --entrypoint sh "$image" -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n import:workflow --input="$f"' < "$root/workflow.json" > "$root/import.log" 2>&1 || { echo "Native import failed (private logs suppressed)"; exit 1; }
echo "Native inactive workflow import completed"
start
echo "Second native n8n server ready"
timeout --kill-after=5s 100s python3 -u v3-spike/kit/multiconsole/ui-bootstrap-capture.py canvas
