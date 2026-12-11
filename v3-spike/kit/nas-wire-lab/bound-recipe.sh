#!/usr/bin/env bash
# Run only from the isolated, freshly provisioned GitHub Actions runner.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
umask 077
root="$(pwd -P)"
tmp="$(mktemp -d "$RUNNER_TEMP/nas-bound.XXXXXX")"
wire=(docker compose -p v3-nas-wire-ci --profile probe)
sim=(docker compose -p v3-nas-bound-storage --profile collect -f "$root/../san-sim/compose.yml" -f "$root/../san-sim/compose.mock.yml" -f "$root/../san-sim/compose.observer.yml")
cleanup() {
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
  "${wire[@]}" run --rm --no-deps -T probe nfs > "$tmp/nfs" || nfs_code=$?
  "${wire[@]}" run --rm --no-deps -T probe smb > "$tmp/smb" || smb_code=$?
  node bound-read.mjs "$profile" "$run" "$instance" "$protocol" "$phase" "$tmp/model" "$tmp/nfs" "$tmp/smb" "$nfs_code" "$smb_code"
}
for key in nfs:ontap-nas smb:flashblade smb:powerscale; do
  protocol="${key%%:*}"
  profile="${key#*:}"
  run="RUN-$(openssl rand -hex 8 | tr a-f A-F)"
  instance="$(step baseline)"
  check baseline 1
  "${wire[@]}" stop "$protocol-lab"
  test -z "$("${wire[@]}" ps -q --status running "$protocol-lab")"
  test "$(step fault)" = "$instance"
  check fault 2
  # The mock claims recovery, but the network service is still stopped.
  test "$(step restore)" = "$instance"
  check still_down 3
  "${wire[@]}" start "$protocol-lab"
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
printf '%s\n' '{"result":"NAS_MODEL_WIRE_BOUND_PASS","lab_runs":3,"canonical_verify_written":false,"production_authorized":false}'
