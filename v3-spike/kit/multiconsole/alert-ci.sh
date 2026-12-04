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
root="$RUNNER_TEMP/alert-proof"
install -m 0700 -d "$root"
base=v3-spike/kit/compose.poc-source.yml
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
python3 v3-spike/kit/pocctl.py install
kit=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base" --profile orchestration)
"${kit[@]}" up --build --wait --wait-timeout 300 worker
for tag in prom/prometheus:v3.14.0 grafana/grafana:13.2.2 prom/alertmanager:v0.34.1; do
  timeout 300s docker pull --platform linux/amd64 "$tag"
done
export V3_PROMETHEUS_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/prometheus:v3.14.0)"
export V3_GRAFANA_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' grafana/grafana:13.2.2)"
export V3_ALERTMANAGER_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/alertmanager:v0.34.1)"
[[ "$V3_ALERTMANAGER_IMAGE" =~ ^(docker.io/)?prom/alertmanager@sha256:[a-f0-9]{64}$ ]]
export V3_GRAFANA_PASSWORD="$(openssl rand -hex 32)"
echo "::add-mask::$V3_GRAFANA_PASSWORD"
obs=("${kit[@]}" -f v3-spike/kit/observability/compose.yml -f v3-spike/kit/multiconsole/alerting.compose.yml --profile observability)
cleanup() { "${kit[@]}" start worker >/dev/null 2>&1 || true; "${obs[@]}" stop prometheus alertmanager >/dev/null 2>&1 || true; }
trap cleanup EXIT
"${obs[@]}" config --quiet
docker run --rm --network none --pull never --cap-drop ALL --entrypoint /bin/promtool \
  --mount "type=bind,source=$PWD/v3-spike/kit/multiconsole/alert-prometheus.yml,target=/etc/prometheus/prometheus.yml,readonly" \
  --mount "type=bind,source=$PWD/v3-spike/kit/multiconsole/alert-rules.yml,target=/etc/prometheus/v3-alert-rules.yml,readonly" \
  "$V3_PROMETHEUS_IMAGE" check config /etc/prometheus/prometheus.yml
docker run --rm --network none --pull never --cap-drop ALL --entrypoint /bin/amtool \
  --mount "type=bind,source=$PWD/v3-spike/kit/multiconsole/alertmanager.yml,target=/etc/alertmanager/alertmanager.yml,readonly" \
  "$V3_ALERTMANAGER_IMAGE" check-config /etc/alertmanager/alertmanager.yml
for svc in alertmanager prometheus; do
  bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" "$svc" --recreate "${obs[@]}"
  cid=$("${obs[@]}" ps -q "$svc")
  docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin);p=sys.argv[1];s=sys.argv[2];n={p+"_observability",p+"_observability_edge"};assert set(c["NetworkSettings"]["Networks"])==(n|{p+"_backend"} if s=="prometheus" else n);assert not c["HostConfig"]["Privileged"];assert all(x["HostIp"]=="127.0.0.1" and x["HostPort"] not in ("7770","7777","7790") for a in c["HostConfig"]["PortBindings"].values() for x in a);assert not any(m["Destination"]=="/var/run/docker.sock" for m in c["Mounts"])' "$project" "$svc"
  docker image inspect --format '{{json .RepoDigests}}' "$(docker inspect --format '{{.Image}}' "$cid")" > "$root/$svc-digests.json"
done
test "$(docker network inspect --format '{{.Internal}}' "${project}_observability")" = true
prom=$("${obs[@]}" port prometheus 9090)
am=$("${obs[@]}" port alertmanager 9093)
snapshot() {
  for table in runs run_events evidence gates command_receipts execution_receipts; do
    "${kit[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
  done
}
snapshot > "$root/sql-before.txt"
probe=v3-spike/kit/multiconsole/alert-probe.py
python3 "$probe" "http://$prom" "http://$am" baseline "$root/baseline.json"
# One controlled availability fault, only the freshly created isolated Worker.
worker=$("${kit[@]}" ps -q worker)
test -n "$worker"
"${kit[@]}" stop worker
status=0
python3 "$probe" "http://$prom" "http://$am" firing "$root/firing.json" || status=$?
"${kit[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 worker
test "$worker" = "$("${kit[@]}" ps -q worker)"
python3 "$probe" "http://$prom" "http://$am" recovered "$root/recovered.json"
snapshot > "$root/sql-after.txt"
cmp "$root/sql-before.txt" "$root/sql-after.txt"
test "$status" = 0
python3 - "$root" <<'PY'
import json,pathlib,os,sys,hashlib
p=pathlib.Path(sys.argv[1])
rows={k:json.loads((p/(k+".json")).read_text()) for k in ("baseline","firing","recovered")}
assert rows["firing"]["capture_sha256"]==hashlib.sha256((p/"alertmanager-active.png").read_bytes()).hexdigest()
r={"classification":"V3_NATIVE_ALERTMANAGER_CONTROLLED_SCRAPE_LAB","result":"PASS","source_sha":os.environ["GITHUB_SHA"],"phases":rows,"canonical_tables_unchanged":6,"worker_container_reused":True,"production_authorized":False,"enterprise_runtime_qualified":False,"incident_ingestion_qualified":False,"notification_delivery_qualified":False}
(p/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print(json.dumps(r,sort_keys=True))
PY
