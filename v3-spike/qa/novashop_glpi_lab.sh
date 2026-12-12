#!/usr/bin/env bash
# Reuse the qualified disposable native GLPI fixture and loopback REST.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "$#" = 1
out="$1"
test -f "$out/twin-readback.json"
export GLPI_LAB_IMAGE=glpi/glpi:12.0.2
export GLPI_LAB_PORT=18080
export COMPOSE_PROJECT_NAME=v3-glpi-ci
export GLPI_LAB_DB_PASSWORD="$(openssl rand -hex 24)"
export GLPI_LAB_ROOT_PASSWORD="$(openssl rand -hex 24)"
export AIOPS_GLPI_DISPOSABLE=v3-glpi-ci
export AIOPS_GLPI_APP_TOKEN="$(openssl rand -hex 24)"
export AIOPS_GLPI_USER_TOKEN="$(openssl rand -hex 24)"
for token in "$GLPI_LAB_DB_PASSWORD" "$GLPI_LAB_ROOT_PASSWORD" "$AIOPS_GLPI_APP_TOKEN" "$AIOPS_GLPI_USER_TOKEN"; do echo "::add-mask::$token"; done
compose() { docker compose -f v3-spike/kit/glpi-native.compose.yml "$@"; }
# Do not operate on a pre-existing project.
test -z "$(compose ps -aq)"
trap 'compose down -v --remove-orphans' EXIT
compose config --quiet
compose pull
compose up -d
ready=false
for i in $(seq 1 120); do
  if compose exec -T glpi test -f /var/glpi/config/config_db.php && curl -fsSL --max-time 5 "http://127.0.0.1:$GLPI_LAB_PORT/" -o "$RUNNER_TEMP/novashop-glpi-ready.html" && grep -qi GLPI "$RUNNER_TEMP/novashop-glpi-ready.html"; then ready=true; break; fi
  sleep 3
done
test "$ready" = true
compose exec -T -u www-data -e AIOPS_GLPI_DISPOSABLE -e AIOPS_GLPI_APP_TOKEN -e AIOPS_GLPI_USER_TOKEN glpi php < v3-spike/kit/glpi-native-fixture.php > "$out/glpi-fixture.json"
compose restart glpi
ready=false
for i in $(seq 1 60); do
  if curl -fsSL --max-time 5 "http://127.0.0.1:$GLPI_LAB_PORT/" -o /dev/null; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
# Core uses its original default Compose project. Do not apply the GLPI project
# name to readback's docker compose port calls.
args=(--campaign "$out/s3.json" --latency-campaign "$out/s3-latency.json" --receipt "$out/twin-readback.json")
python3 v3-spike/qa/novashop_glpi_campaign.py publish "${args[@]}" > "$out/glpi-publish.json"
compose restart glpi
ready=false
for i in $(seq 1 60); do
  if curl -fsSL --max-time 5 "http://127.0.0.1:$GLPI_LAB_PORT/" -o /dev/null; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
python3 v3-spike/qa/novashop_glpi_campaign.py readback "${args[@]}" > "$out/glpi-readback.json"
cmp "$out/glpi-publish.json" "$out/glpi-readback.json"

# Reference only: n8n receives the verified immutable handoff, not GLPI credentials.
python3 v3-spike/qa/novashop_n8n_campaign.py "$out" --diagnostic "$out/n8n-failure.json" > "$out/n8n-reference.json"
python3 v3-spike/qa/novashop_glpi_campaign.py readback "${args[@]}" > "$out/glpi-after-n8n.json"
cmp "$out/glpi-readback.json" "$out/glpi-after-n8n.json"
