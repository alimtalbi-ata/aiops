#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
[[ "$GITHUB_REF_NAME" == v3-spike/po-shared-runtime-20261204 || "$GITHUB_REF_NAME" == qa/v3-convergence-e32-receipt-20261207 || "$GITHUB_REF_NAME" == archive/v3-e32-central-negative-observability-20261208 || "$GITHUB_REF_NAME" == archive/v3-e32-negative-grafana-rich-20261208 ]]
test "$(id -u)" != 0
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
root="$RUNNER_TEMP/history-export"
config="$RUNNER_TEMP/history-config"
blocks="$RUNNER_TEMP/history-grafana-blocks"
python3 v3-spike/kit/multiconsole/history-grafana.py prepare "$root" "$config"
cp -a "$RUNNER_TEMP/history-blocks" "$blocks"
prom=prom/prometheus@sha256:5ce7540c3c00ef4ab0c9d2c995c6a5b9c421f44b4a115d97a2c7af3b1c21cbb0
docker pull --platform linux/amd64 grafana/grafana:13.2.2
grafana="$(docker image inspect --format '{{index .RepoDigests 0}}' grafana/grafana:13.2.2)"
[[ "$grafana" =~ ^(docker.io/)?grafana/grafana@sha256:[a-f0-9]{64}$ ]]
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$grafana")" = linux/amd64
test -z "$(docker ps -aq --filter name='^/history-prometheus$')"
test -z "$(docker ps -aq --filter name='^/history-grafana$')"
net="v3-history-${GITHUB_RUN_ID}"
edge="$net-edge"
prom_edge="$net-prom-ui"
cleanup() {
  docker rm -f -v history-grafana history-prometheus >/dev/null 2>&1 || true
  docker network rm "$net" "$edge" "$prom_edge" >/dev/null 2>&1 || true
}
docker network create --internal "$net"
trap cleanup EXIT
docker network create "$edge"
docker network create "$prom_edge"
export HISTORY_GRAFANA_PASSWORD="$(openssl rand -hex 24)"
echo "::add-mask::$HISTORY_GRAFANA_PASSWORD"
docker run -d --name history-prometheus --network "$prom_edge" --pull never --read-only --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1::9090 \
  --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
  -v "$blocks:/prometheus:rw" -v "$config/prometheus.yml:/etc/prometheus/prometheus.yml:ro" "$prom" \
  --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=3650d
docker network connect --alias history-prometheus "$net" history-prometheus
docker run -d --name history-grafana --network "$edge" --pull never --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1::3000 -e GF_SECURITY_ADMIN_USER=admin -e "GF_SECURITY_ADMIN_PASSWORD=$HISTORY_GRAFANA_PASSWORD" \
  -e GF_AUTH_ANONYMOUS_ENABLED=false -e GF_USERS_ALLOW_SIGN_UP=false -e GF_ANALYTICS_REPORTING_ENABLED=false \
  -e GF_ANALYTICS_CHECK_FOR_UPDATES=false -e GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES=false \
  -v "$config:/etc/aiops-history:ro" -v "$config/datasource.yml:/etc/grafana/provisioning/datasources/history.yml:ro" \
  -v "$config/provider.yml:/etc/grafana/provisioning/dashboards/history.yml:ro" "$grafana"
docker network connect "$net" history-grafana
test "$(docker network inspect --format '{{.Internal}}' "$net")" = true
docker inspect history-prometheus | python3 -c 'import json,sys;r,=json.load(sys.stdin);ports=r["HostConfig"]["PortBindings"];assert set(r["NetworkSettings"]["Networks"])==set(sys.argv[1:]) and set(ports)=={"9090/tcp"} and len(ports["9090/tcp"])==1 and ports["9090/tcp"][0]["HostIp"]=="127.0.0.1" and r["HostConfig"]["ReadonlyRootfs"] and not r["HostConfig"]["Privileged"] and not any(m["Destination"]=="/var/run/docker.sock" for m in r["Mounts"]);assert not any("enable-admin-api" in x or "enable-lifecycle" in x or "enable-remote-write-receiver" in x for x in r["Config"]["Cmd"])' "$net" "$prom_edge"
binding=$(docker port history-grafana 3000/tcp)
[[ "$binding" =~ ^127[.]0[.]0[.]1:[0-9]+$ ]]
case "${binding##*:}" in 7770|7777|7790) exit 1 ;; esac
prom_binding=$(docker port history-prometheus 9090/tcp)
[[ "$prom_binding" =~ ^127[.]0[.]0[.]1:[0-9]+$ ]]
case "${prom_binding##*:}" in 7770|7777|7790) exit 1 ;; esac
python3 v3-spike/kit/multiconsole/history-grafana.py verify "$root" "http://$binding" "http://$prom_binding"
python3 v3-spike/kit/multiconsole/history-prometheus-capture.py "$root" "http://$prom_binding"
