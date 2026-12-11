#!/usr/bin/env bash
# Run only from the isolated, freshly provisioned GitHub Actions runner.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
umask 077
out="${NAS_TRACE_OUT:-}"
if [[ -n "$out" ]]; then
  test "$RUNNER_ENVIRONMENT" = github-hosted
  test "$out" = "$RUNNER_TEMP/nas-native-trace"
  mkdir -m 700 -- "$out"
fi
root="$(pwd -P)"
tmp="$(mktemp -d "$RUNNER_TEMP/nas-bound.XXXXXX")"
wire=(docker compose -p v3-nas-wire-ci --profile probe)
sim=(docker compose -p v3-nas-bound-storage --profile collect -f "$root/../san-sim/compose.yml" -f "$root/../san-sim/compose.mock.yml" -f "$root/../san-sim/compose.observer.yml")
cleanup() {
  if [[ -n "$out" && -n "${stalled_service:-}" ]]; then
    "${wire[@]}" unpause "$stalled_service" || true
  fi
  "${sim[@]}" down --remove-orphans || true
  rm -rf -- "$tmp"
  rm -f -- ../san-sim/.secrets/{sim_observer,sim_controller,mock_api_reader}
  rmdir ../san-sim/.secrets
}
mkdir ../san-sim/.secrets
trap cleanup EXIT
for name in sim_observer sim_controller mock_api_reader; do
  openssl rand -hex 32 > "../san-sim/.secrets/$name"
  chmod 0444 "../san-sim/.secrets/$name"
done
"${sim[@]}" build san-sim storage-mock-api storage-observer
"${sim[@]}" up -d --no-build --wait --wait-timeout 60 san-sim storage-mock-api
for network in v3-nas-wire-ci_nas-wire v3-nas-bound-storage_sim v3-nas-bound-storage_collector; do
  test "$(docker network inspect --format '{{.Internal}}' "$network")" = true
done
step() {
  "${sim[@]}" exec -T -e NAS_LAB_PROFILE="$profile" -e NAS_LAB_RUN="$run" -e NAS_LAB_PROTOCOL="$protocol" \
    -e NAS_LAB_STEP="$1" san-sim node --input-type=module < model-step.mjs
}
check() {
  local phase="$1" rev="$2" nfs_code=0 smb_code=0
  "${sim[@]}" run --rm --no-deps -T storage-observer "$profile" "$run" "$instance" "$rev" > "$tmp/model"
  if [[ -z "$out" ]]; then
    "${wire[@]}" run --rm --no-deps -T probe nfs > "$tmp/nfs" || nfs_code=$?
    "${wire[@]}" run --rm --no-deps -T probe smb > "$tmp/smb" || smb_code=$?
    node bound-read.mjs "$profile" "$run" "$instance" "$protocol" "$phase" "$tmp/model" "$tmp/nfs" "$tmp/smb" "$nfs_code" "$smb_code"
  else
    "${wire[@]}" --profile trace run --rm --no-deps -T trace-probe nfs > "$tmp/nfs.json"
    "${wire[@]}" --profile trace run --rm --no-deps -T trace-probe smb > "$tmp/smb.json"
    nfs_code="$(python3 trace-cli.py extract "$tmp/nfs.json" nfs "$tmp/nfs")"
    smb_code="$(python3 trace-cli.py extract "$tmp/smb.json" smb "$tmp/smb")"
    node bound-read.mjs "$profile" "$run" "$instance" "$protocol" "$phase" "$tmp/model" "$tmp/nfs" "$tmp/smb" "$nfs_code" "$smb_code" > "$tmp/binding"
    local service_id status
    service_id="$("${wire[@]}" ps -aq "$protocol-lab")"
    test -n "$service_id"
    status="$(docker inspect --format '{{.State.Status}}' "$service_id")"
    python3 trace-cli.py join "$tmp/binding" "$tmp/nfs.json" "$tmp/smb.json" "$mode" "$status" >> "$out/readings.jsonl"
    "${wire[@]}" logs --timestamps --no-color --tail 8 "$protocol-lab" > "$out/$profile-$phase-service.log"
    cat "$tmp/binding"
  fi
}
for key in nfs:ontap-nas smb:flashblade smb:powerscale; do
  protocol="${key%%:*}"
  profile="${key#*:}"
  run="RUN-$(openssl rand -hex 8 | tr a-f A-F)"
  mode="SERVICE_STOP"
  if [[ -n "$out" && "$profile" == powerscale ]]; then mode="PROCESS_STALL"; fi
  instance="$(step baseline)"
  check baseline 1
  if [[ "$mode" == PROCESS_STALL ]]; then
    stalled_service="$protocol-lab"
    "${wire[@]}" pause "$stalled_service"
  else
    "${wire[@]}" stop "$protocol-lab"
    test -z "$("${wire[@]}" ps -q --status running "$protocol-lab")"
  fi
  test "$(step fault)" = "$instance"
  check fault 2
  # The mock claims recovery, but the network service is still stopped.
  test "$(step restore)" = "$instance"
  check still_down 3
  if [[ "$mode" == PROCESS_STALL ]]; then
    "${wire[@]}" unpause "$stalled_service"
    stalled_service=""
  else
    "${wire[@]}" start "$protocol-lab"
  fi
  ready=0
  for i in {1..8}; do
    if "${wire[@]}" run --rm --no-deps -T probe "$protocol" > "$tmp/ready" && cmp -s fixture.txt "$tmp/ready"; then ready=1; break; fi
    sleep 1
  done
  test "$ready" = 1
  check recovered 3
done
if "${sim[@]}" run --rm --no-deps -T storage-observer "$profile" "$run" "$instance" 2 > "$tmp/stale" 2>"$tmp/stale-err"; then
  exit 1
fi
test ! -s "$tmp/stale"
grep -q 'STORAGE_OBSERVATION_REJECTED: stale_simulation' "$tmp/stale-err"
if [[ -n "$out" ]]; then python3 trace-cli.py project "$out"; fi
printf '%s\n' '{"result":"NAS_MODEL_WIRE_BOUND_PASS","lab_runs":3,"canonical_verify_written":false,"production_authorized":false}'
