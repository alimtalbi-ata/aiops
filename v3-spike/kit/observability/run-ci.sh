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
root="$RUNNER_TEMP/v3-observability"
install -m 0700 -d "$root"
base=v3-spike/kit/compose.poc-source.yml
overlay=v3-spike/kit/observability/compose.yml
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
# Reuse the guarded source-kit installer and its canonical synthetic seed.
python3 v3-spike/kit/pocctl.py install
compose=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base" --profile orchestration)
"$(which docker)" info >/dev/null
"${compose[@]}" up --build --wait --wait-timeout 300 worker
# Reuse repository GA tags; bind the actual pulled identities for this run.
for tag in prom/prometheus:v3.14.0 grafana/grafana:13.2.2; do
  timeout 300s docker pull --platform linux/amd64 "$tag"
done
export V3_PROMETHEUS_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/prometheus:v3.14.0)"
export V3_GRAFANA_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' grafana/grafana:13.2.2)"
[[ "$V3_PROMETHEUS_IMAGE" =~ ^(docker.io/)?prom/prometheus@sha256:[a-f0-9]{64}$ ]]
[[ "$V3_GRAFANA_IMAGE" =~ ^(docker.io/)?grafana/grafana@sha256:[a-f0-9]{64}$ ]]
export V3_GRAFANA_PASSWORD="$(openssl rand -hex 32)"
echo "::add-mask::$V3_GRAFANA_PASSWORD"
obs=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f "$base" -f "$overlay" --profile orchestration --profile observability)
alert_services=()
prom_config=v3-spike/kit/observability/prometheus.yml
prom_rule_mount=()
if [[ "${V3_OBSERVABILITY_E12:-0}" == 1 ]]; then
  timeout 300s docker pull --platform linux/amd64 prom/alertmanager:v0.34.1
  export V3_ALERTMANAGER_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' prom/alertmanager:v0.34.1)"
  [[ "$V3_ALERTMANAGER_IMAGE" =~ ^(docker.io/)?prom/alertmanager@sha256:[a-f0-9]{64}$ ]]
  obs=("${obs[@]}" -f v3-spike/kit/multiconsole/alerting.compose.yml)
  alert_services=(alertmanager)
  prom_config=v3-spike/kit/multiconsole/alert-prometheus.yml
  prom_rule_mount=(--mount "type=bind,source=$PWD/v3-spike/kit/multiconsole/alert-rules.yml,target=/etc/prometheus/v3-alert-rules.yml,readonly")
  docker run --rm --network none --pull never --cap-drop ALL --entrypoint /bin/amtool \
    --mount "type=bind,source=$PWD/v3-spike/kit/multiconsole/alertmanager.yml,target=/etc/alertmanager/alertmanager.yml,readonly" \
    "$V3_ALERTMANAGER_IMAGE" check-config /etc/alertmanager/alertmanager.yml
fi
cleanup() {
  if [[ -n "${gamma_pid:-}" ]]; then kill "$gamma_pid" 2>/dev/null || true; fi
  if [[ "${worker_paused:-0}" == 1 ]]; then "${compose[@]}" start worker >/dev/null 2>&1 || true; fi
  "${obs[@]}" stop prometheus grafana "${alert_services[@]}" >/dev/null 2>&1 || true
}
trap cleanup EXIT
"${obs[@]}" config --quiet
docker run --rm --network none --pull never --cap-drop ALL --security-opt no-new-privileges --entrypoint /bin/promtool \
  --mount "type=bind,source=$PWD/$prom_config,target=/etc/prometheus/prometheus.yml,readonly" "${prom_rule_mount[@]}" \
  "$V3_PROMETHEUS_IMAGE" check config /etc/prometheus/prometheus.yml
# No dependencies or product rebuild on console startup.
for service in "${alert_services[@]}" prometheus grafana; do
  bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" "$service" --recreate "${obs[@]}"
done
for service in "${alert_services[@]}" prometheus grafana; do
  cid=$("${obs[@]}" ps -q "$service")
  docker inspect "$cid" | python3 -c 'import json,sys; c,=json.load(sys.stdin); s=sys.argv[1]; p=sys.argv[2]; n=set(c["NetworkSettings"]["Networks"]); assert n==({p+"_observability",p+"_observability_edge",p+"_backend"} if s=="prometheus" else {p+"_observability",p+"_observability_edge"}); assert not c["HostConfig"]["Privileged"]; assert all(x["HostIp"]=="127.0.0.1" and x["HostPort"] not in ("7770","7777","7790") for a in c["HostConfig"]["PortBindings"].values() for x in a); assert not any(m["Destination"]=="/var/run/docker.sock" for m in c["Mounts"])' "$service" "$project"
done
test "$(docker network inspect --format '{{.Internal}}' "${project}_backend")" = true
test "$(docker network inspect --format '{{.Internal}}' "${project}_observability")" = true
prom=$("${obs[@]}" port prometheus 9090)
graf=$("${obs[@]}" port grafana 3000)
# Only the convergence branch runs the richer existing modeled E12 campaign.
# Keep the historical baseline workflow unchanged.
if [[ "${V3_OBSERVABILITY_E12:-0}" == 1 ]]; then
  python3 v3-spike/kit/poc-gamma.py > "$root/gamma.log" 2>&1 &
  gamma_pid=$!
  gamma_url=""
  for i in $(seq 1 30); do
    gamma_url=$(sed -n 's/^POC GAMMA: //p' "$root/gamma.log")
    [[ -z "$gamma_url" ]] || break
    kill -0 "$gamma_pid"
    sleep 1
  done
  if [[ ! "$gamma_url" =~ ^http://127[.]0[.]0[.]1:[0-9]+$ ]]; then
    echo "E12 GAMMA launcher: missing or invalid dedicated loopback endpoint" >&2
    exit 1
  fi
  case "${gamma_url##*:}" in 7770|7777|7790) exit 1 ;; esac
  echo "E12 GAMMA dedicated loopback endpoint validated"
  echo "E12 materializing existing modeled incident campaign"
  # Native n8n triggers the existing one-shot E12 publisher; no duplicate seed.
  export V3_SHARED_ROOT="$RUNNER_TEMP/v3-shared-proof"
  install -m 0700 -d "$V3_SHARED_ROOT"
  printf '%s\n' "$GITHUB_SHA" > "$V3_SHARED_ROOT/source-sha"
  for svc in postgres core twin evidence policy; do
    "${compose[@]}" ps -q "$svc" > "$V3_SHARED_ROOT/$svc.id"
  done
  export V3_LAB_TOKEN="$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")"
  echo "::add-mask::$V3_LAB_TOKEN"
  V3_SHARED_BASE=1 V3_N8N_BOUND_E12=1 V3_N8N_E12_GAMMA="$gamma_url" V3_N8N_E12_PROM="http://$prom" \
    bash v3-spike/kit/multiconsole/n8n-bound-run.sh
  test -s "$root/e12-cases.json" && test -s "$root/e12-n8n.json"
  install -m 0700 -d "$root/episode-proof"
  echo "E12 persisted episode browser capture starting"
  python3 v3-spike/kit/observability/capture-persisted-episodes.py "$gamma_url" "$root/episode-proof"
fi
# All comparisons use read-only SQL on the canonical synthetic store.
snapshot() {
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select json_build_object('aiops_runs_total',count(*),'aiops_runs_running',count(*) filter(where status='RUNNING'),'aiops_runs_blocked',count(*) filter(where status='BLOCKED'),'aiops_runs_resolved',count(*) filter(where status='RESOLVED')) from aiops.runs"
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select json_build_object('aiops_twin_nodes',count(*),'aiops_twin_degraded',count(*) filter(where state='DEGRADED'),'aiops_twin_failed',count(*) filter(where state='FAILED')) from aiops.twin_nodes"
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select json_build_object('aiops_evidence_total',count(*)) from aiops.evidence"
}
snapshot > "$root/expected-before.jsonl"
python3 - "$root" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
a,b,c=[json.loads(x) for x in (p/"expected-before.jsonl").read_text().splitlines()]
out={k:{"job":"v3-"+job,"value":v} for job,d in (("core",a),("twin",b),("evidence",c),("policy",{"aiops_policy_up":1}),("worker",{"aiops_worker_up":1})) for k,v in d.items()}
(p/"expected.json").write_text(json.dumps(out))
PY
install -m 0700 -d "$root/proof"
probe_status=0
python3 v3-spike/kit/observability/probe.py "http://$prom" "http://$graf" "$root/expected.json" "$root/proof" || probe_status=$?
snapshot > "$root/expected-after.jsonl"
cmp "$root/expected-before.jsonl" "$root/expected-after.jsonl"
if [[ -f "$root/proof/receipt.json" ]]; then
python3 - "$root/proof" <<'PY'
import json,os,pathlib,sys
p=pathlib.Path(sys.argv[1])/"receipt.json"
r=json.loads(p.read_text())
r["canonical_counts_unchanged"]=True
r["modeled_episode_campaign_executed"]=os.environ.get("V3_OBSERVABILITY_E12")=="1"
# Business execution and modeled ingestion remain distinct qualification scopes.
if r["modeled_episode_campaign_executed"]:
    e=json.loads((p.parent.parent/"episode-proof"/"receipt.json").read_text())
    assert e["result"]=="PASS" and e["source_sha"]==r["source_sha"]
    r["persisted_episode_capture_sha256"]=__import__("hashlib").sha256((p.parent.parent/"episode-proof"/"receipt.json").read_bytes()).hexdigest()
    r["canonical_related_run_count"]=len(e["canonical_related_runs"])
r["images"]={"prometheus":os.environ["V3_PROMETHEUS_IMAGE"],"grafana":os.environ["V3_GRAFANA_IMAGE"]}
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
cat "$root/proof/receipt.json"
fi
if [[ "$probe_status" == 0 && "${V3_OBSERVABILITY_E12:-0}" == 1 ]]; then
  export V3_SHARED_ROOT="$RUNNER_TEMP/v3-shared-proof"
  install -m 0700 -d "$V3_SHARED_ROOT"
  printf '%s\n' "$GITHUB_SHA" > "$V3_SHARED_ROOT/source-sha"
  for svc in postgres core twin evidence policy; do
    "${compose[@]}" ps -q "$svc" > "$V3_SHARED_ROOT/$svc.id"
  done
  V3_SHARED_BASE=1 V3_GLPI_E12_MANIFEST="$root/e12-cases.json" V3_CAPTURE_CONSOLES=0 bash v3-spike/kit/multiconsole/glpi-ci.sh
  snapshot > "$root/expected-after-glpi.jsonl"
  cmp "$root/expected-before.jsonl" "$root/expected-after-glpi.jsonl"
  # Reuse the already running Worker and Temporal; dedicated audit queue only.
  e12_binding="$(cat "$root/e12-cases.json")"
  "${compose[@]}" exec -T -e AIOPS_V3_BOUND_READBACK_CI=1 -e AIOPS_V3_E12_READBACK_CI=1 \
    -e "V3_BOUND_SOURCE_SHA=$GITHUB_SHA" -e "V3_BOUND_BINDING_JSON=$e12_binding" worker python - \
    < v3-spike/kit/multiconsole/bound-temporal-readback.py > "$root/e12-temporal.json"
  python3 - "$root" "$RUNNER_TEMP/glpi-proof/e12-receipt.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
m=json.loads((p/"e12-cases.json").read_text())
g=json.loads(pathlib.Path(sys.argv[2]).read_text())
t=json.loads((p/"e12-temporal.json").read_text())
assert m["source_sha"]==g["source_sha"]==t["source_sha"] and t["result"]=="PASS" and t["workflow_count"]==16
assert t["business_execution"] is False and t["production_authorized"] is False
def index(rows):
    return {r["run_id"]:(r["incident_id"],r["scenario_id"],{e["evidence_id"]:e["payload_hash"] for e in r["evidence"]}) for r in rows}
assert len(index(m["cases"]))==16 and index(m["cases"])==index(g["tickets"])==index(t["workflows"])
assert all(r["activity_completions"]==1 and r["operational_decision"]=="DENY" and r["execution_submitted"] is False
           and r["workflow_id"]=="V3-E12-READBACK-"+r["run_id"] for r in t["workflows"])
print("E12 same-LAB GLPI / Temporal / Core / Evidence 16-case readback PASS")
PY
  snapshot > "$root/expected-after-temporal.jsonl"
  cmp "$root/expected-before.jsonl" "$root/expected-after-temporal.jsonl"
  # Native UI on the existing orchestration namespace, no workflow submission.
  bash .github/scripts/retry-rootless-compose-port.sh "$V3_ROOT" temporal-ui "${compose[@]}"
  ui=$("${compose[@]}" port temporal-ui 8080)
  [[ "$ui" =~ ^127[.]0[.]0[.]1:[0-9]+$ ]]
  case "${ui##*:}" in 7770|7777|7790) exit 1 ;; esac
  test "$("${compose[@]}" exec -T temporal-ui printenv TEMPORAL_DISABLE_WRITE_ACTIONS)" = true
  install -m 0700 -d "$root/temporal-captures"
  python3 - "$root/e12-cases.json" "$root/e12-temporal.json" > "$root/temporal-capture-selection.txt" <<'PY'
import json,sys
m=json.load(open(sys.argv[1]));t=json.load(open(sys.argv[2]))
by_run={r["run_id"]:r for r in t["workflows"]};selected={}
for case in m["cases"]:
    selected.setdefault(case["family"],by_run[case["run_id"]]["workflow_id"])
assert len(selected)==7
for family,wid in sorted(selected.items()): print(family,wid)
PY
  while read -r family wid; do
    [[ "$family" =~ ^[a-z]+$ && "$wid" =~ ^V3-E12-READBACK-RUN-[A-F0-9]{16}$ ]]
    install -m 0700 -d "$root/temporal-captures/$family"
    python3 v3-spike/kit/poc-temporal-ui-capture.py "http://$ui" "$root/e12-temporal.json" "$root/temporal-captures/$family" --e12 "$wid"
  done < "$root/temporal-capture-selection.txt"
  python3 - "$root/temporal-captures" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1]);receipts=[]
for f in sorted(p.glob("*/receipt.json")):
    r=json.loads(f.read_text());assert r["result"]=="PASS" and r["business_execution"] is False
    assert hashlib.sha256((f.parent/"temporal-history.png").read_bytes()).hexdigest()==r["capture_sha256"]
    receipts.append(r)
assert len(receipts)==len({r["workflow_id"] for r in receipts})==len({r["capture_sha256"] for r in receipts})==7
(p/"receipt.json").write_text(json.dumps({"classification":"V3_E12_TEMPORAL_NATIVE_CAPTURE_SET","result":"PASS",
    "source_sha":receipts[0]["source_sha"],"captures":receipts,"production_authorized":False},sort_keys=True)+"\n")
PY
  snapshot > "$root/expected-after-temporal-ui.jsonl"
  cmp "$root/expected-before.jsonl" "$root/expected-after-temporal-ui.jsonl"
  # Read-only ChatOps against the same live GAMMA instance; no duplicate ingestion.
  V3_SHARED_BASE=1 V3_MM_E12=1 V3_MM_E12_GAMMA="$gamma_url" bash v3-spike/kit/multiconsole/mattermost-ci.sh
  python3 - "$root/e12-cases.json" "$RUNNER_TEMP/mm-proof/receipt.json" "$root/e12-mattermost.json" <<'PY'
import json,pathlib,sys
m=json.load(open(sys.argv[1]));r=json.load(open(sys.argv[2]))
assert m["source_sha"]==r["source_sha"] and r["result"]=="PASS" and r["classification"]=="V3_E12_NATIVE_MATTERMOST_READBACK"
def index(rows):
    return {c["run_id"]:(c["incident_id"],c["scenario_id"],{e["evidence_id"]:e["payload_hash"] for e in c["evidence"]}) for c in rows}
assert len(index(m["cases"]))==16 and index(m["cases"])==index(r["cases"])
assert r["canonical_tables_unchanged"]==6 and r["production_authorized"] is False
pathlib.Path(sys.argv[3]).write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
  python3 v3-spike/kit/observability/demo-capture-index.py "$root" "$RUNNER_TEMP/glpi-proof" "$root/demo-capture-index.json"
  # Separate physical LAB availability event: not an E12 business incident.
  # Reuse the qualified real scrape alert on the same Prometheus time series.
  install -m 0700 -d "$root/alert-proof"
  am=$("${obs[@]}" port alertmanager 9093)
  probe=v3-spike/kit/multiconsole/alert-probe.py
  alert_snapshot() {
    for table in runs run_events evidence gates command_receipts execution_receipts; do
      "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops -Atc "select count(*), md5(coalesce(string_agg(to_jsonb(t)::text, '|' order by to_jsonb(t)::text), '')) from aiops.$table t"
    done
  }
  alert_snapshot > "$root/alert-before.txt"
  python3 "$probe" "http://$prom" "http://$am" baseline "$root/alert-proof/baseline.json"
  worker=$("${compose[@]}" ps -q worker)
  test -n "$worker"
  worker_paused=1
  "${compose[@]}" stop worker
  alert_status=0
  python3 "$probe" "http://$prom" "http://$am" firing "$root/alert-proof/firing.json" || alert_status=$?
  "${compose[@]}" up --no-deps --no-recreate --wait --wait-timeout 300 worker
  worker_paused=0
  test "$worker" = "$("${compose[@]}" ps -q worker)"
  python3 "$probe" "http://$prom" "http://$am" recovered "$root/alert-proof/recovered.json"
  alert_snapshot > "$root/alert-after.txt"
  cmp "$root/alert-before.txt" "$root/alert-after.txt"
  test "$alert_status" = 0
  python3 - "$root/alert-proof" <<'PY'
import hashlib,json,os,pathlib,sys
p=pathlib.Path(sys.argv[1])
rows={k:json.loads((p/(k+".json")).read_text()) for k in ("baseline","firing","recovered")}
assert all(r["result"]=="PASS" and r["source_sha"]==os.environ["GITHUB_SHA"] for r in rows.values())
assert rows["firing"]["capture_sha256"]==hashlib.sha256((p/"alertmanager-active.png").read_bytes()).hexdigest()
r={"classification":"V3_E12_SHARED_LAB_CONTROLLED_WORKER_AVAILABILITY_ALERT","result":"PASS",
   "source_sha":os.environ["GITHUB_SHA"],"phases":rows,"canonical_tables_unchanged":6,
   "worker_container_reused":True,"same_prometheus_runtime":True,"business_incident_binding":False,
   "notification_delivery_qualified":False,"production_authorized":False}
(p/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("Same-LAB actual Worker scrape alert and recovery PASS")
PY
fi
exit "$probe_status"
