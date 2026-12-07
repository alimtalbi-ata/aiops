#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
campaign="${V3_GLPI_MEASURED_CAMPAIGN:-0}"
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
root="$RUNNER_TEMP/glpi-proof"
install -m 0700 -d "$root"
historical="${V3_GLPI_MEASURED_ARCHIVE:-}"
if [[ "$campaign" == 1 ]]; then
  test -z "$historical"
  test "${V3_SHARED_BASE:-0}" = 0
  test "${V3_SHARED_DYNAMIC_BINDING:-0}" = 0
  test -z "${V3_GLPI_E12_MANIFEST:-}"
  python3 v3-spike/kit/multiconsole/measured-campaign-dossiers.py "$root/historical-dossiers.json"
  export AIOPS_GLPI_MEASURED_DOSSIERS="$(cat "$root/historical-dossiers.json")"
  export AIOPS_GLPI_MEASURED_CAMPAIGN_SHA="$GITHUB_SHA"
  historical=verified-current-campaign
elif [[ -n "$historical" ]]; then
  test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
  test "${V3_SHARED_BASE:-0}" = 0
  test "${V3_SHARED_DYNAMIC_BINDING:-0}" = 0
  test -z "${V3_GLPI_E12_MANIFEST:-}"
  test "$historical" = "$RUNNER_TEMP/enterprise-historical.zip"
  test -f "$historical" && test -O "$historical" && test ! -L "$historical"
  python3 v3-spike/kit/multiconsole/measured-demo-dossiers.py "$historical" b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5 "$root/historical-dossiers.json"
  export AIOPS_GLPI_MEASURED_DOSSIERS="$(cat "$root/historical-dossiers.json")"
else
  source v3-spike/kit/multiconsole/shared-base.sh
  v3_install_or_reuse
fi
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
base=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml)
port() {
  local bind
  bind=$("${base[@]}" port "$1" "$2")
  [[ "$bind" =~ ^127\.0\.0\.1:[0-9]+$ ]]
  case "${bind##*:}" in 7770|7777|7790) exit 1 ;; esac
  printf '%s\n' "${bind##*:}"
}
if [[ -z "$historical" ]]; then
export V3_GLPI_CORE_PORT="$(port core 810)"
export V3_GLPI_TWIN_PORT="$(port twin 811)"
export V3_GLPI_EVIDENCE_PORT="$(port evidence 812)"
export V3_GLPI_CORE_READ_TOKEN="$(sed -n 's/^V3_LAB_TOKEN=//p' "$V3_ROOT/poc.env")"
echo "::add-mask::$V3_GLPI_CORE_READ_TOKEN"
fi
export GLPI_LAB_IMAGE=glpi/glpi:12.0.2
export GLPI_LAB_DB_PASSWORD="$(openssl rand -hex 24)"
export GLPI_LAB_ROOT_PASSWORD="$(openssl rand -hex 24)"
export AIOPS_GLPI_APP_TOKEN="$(openssl rand -hex 24)"
export AIOPS_GLPI_USER_TOKEN="$(openssl rand -hex 24)"
for k in GLPI_LAB_DB_PASSWORD GLPI_LAB_ROOT_PASSWORD AIOPS_GLPI_APP_TOKEN AIOPS_GLPI_USER_TOKEN; do echo "::add-mask::${!k}"; done
export GLPI_LAB_PORT="$(python3 - <<'PY'
import socket
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    print(s.getsockname()[1])
PY
)"
[[ "$GLPI_LAB_PORT" =~ ^[0-9]+$ ]]
case "$GLPI_LAB_PORT" in 7770|7777|7790) exit 1 ;; esac
g=(docker compose --project-name v3-glpi-ci -f v3-spike/kit/glpi-native.compose.yml)
# Fresh project only. Never attach GLPI to the V3 backend or mount existing GLPI data.
test -z "$(docker ps -aq --filter label=com.docker.compose.project=v3-glpi-ci)"
cleanup() { local status=$?; if [[ "${V3_SHARED_BASE:-0}" != 1 || "$status" != 0 ]]; then "${g[@]}" stop glpi db >/dev/null 2>&1 || true; fi; }
trap cleanup EXIT
"${g[@]}" config --quiet
"${g[@]}" pull
"${g[@]}" up -d
test "$(docker network inspect --format '{{.Internal}}' v3-glpi-ci_backend)" = true
for svc in glpi db; do
  cid=$("${g[@]}" ps -q "$svc")
  docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin); n=set(c["NetworkSettings"]["Networks"]); assert n==({"v3-glpi-ci_backend","v3-glpi-ci_edge"} if sys.argv[1]=="glpi" else {"v3-glpi-ci_backend"}); assert not c["HostConfig"]["Privileged"]; assert all(p["HostIp"]=="127.0.0.1" for v in (c["HostConfig"]["PortBindings"] or {}).values() for p in v); assert not any(m["Destination"]=="/var/run/docker.sock" for m in c["Mounts"])' "$svc"
  docker image inspect --format '{{json .RepoDigests}}' "$(docker inspect --format '{{.Image}}' "$cid")" > "$root/$svc-digests.json"
done
ready=false
for i in $(seq 1 120); do
  if "${g[@]}" exec -T glpi test -f /var/glpi/config/config_db.php && curl -fsSL --max-time 5 "http://127.0.0.1:$GLPI_LAB_PORT/" -o "$RUNNER_TEMP/glpi-ready.html" && grep -qi GLPI "$RUNNER_TEMP/glpi-ready.html"; then ready=true; break; fi
  sleep 3
done
test "$ready" = true
export AIOPS_GLPI_DISPOSABLE=v3-glpi-ci
if [[ -n "$historical" ]]; then
  unset AIOPS_GLPI_BOUND_RUN AIOPS_GLPI_BOUND_INCIDENT
else
  export AIOPS_GLPI_BOUND_RUN=RUN-CI-CONTEXT
fi
if [[ "${V3_SHARED_DYNAMIC_BINDING:-0}" == 1 ]]; then
  binding=$(PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/incident-binding.py)
  read -r AIOPS_GLPI_BOUND_RUN AIOPS_GLPI_BOUND_INCIDENT <<< "$binding"
  export AIOPS_GLPI_BOUND_RUN AIOPS_GLPI_BOUND_INCIDENT
fi
if [[ -n "${V3_GLPI_E12_MANIFEST:-}" ]]; then
  test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
  test "${V3_SHARED_BASE:-0}" = 1
  test "$V3_GLPI_E12_MANIFEST" = "$RUNNER_TEMP/v3-observability/e12-cases.json"
  test -f "$V3_GLPI_E12_MANIFEST" && test -O "$V3_GLPI_E12_MANIFEST" && test ! -L "$V3_GLPI_E12_MANIFEST"
  export AIOPS_GLPI_E12_CASES="$(cat "$V3_GLPI_E12_MANIFEST")"
  export AIOPS_GLPI_E12_SHA="$GITHUB_SHA"
fi
export AIOPS_GLPI_FIXTURE="$("${g[@]}" exec -T -u www-data -e AIOPS_GLPI_MEASURED_CAMPAIGN_SHA -e AIOPS_GLPI_MEASURED_DOSSIERS -e AIOPS_GLPI_E12_CASES -e AIOPS_GLPI_E12_SHA -e AIOPS_GLPI_DISPOSABLE -e AIOPS_GLPI_BOUND_RUN -e AIOPS_GLPI_BOUND_INCIDENT -e AIOPS_GLPI_APP_TOKEN -e AIOPS_GLPI_USER_TOKEN glpi php < v3-spike/kit/glpi-native-fixture.php)"
"${g[@]}" restart glpi
ready=false
for i in $(seq 1 60); do
  if curl -fsSL --max-time 5 "http://127.0.0.1:$GLPI_LAB_PORT/" -o /dev/null; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
if [[ -n "$historical" ]]; then
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-measured-readback.py "$root/historical-dossiers.json" "$root/historical-receipt.json"
  python3 v3-spike/kit/multiconsole/glpi-capture.py --historical
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-measured-readback.py "$root/historical-dossiers.json" "$root/historical-after.json"
  cmp "$root/historical-receipt.json" "$root/historical-after.json"
  if [[ "$campaign" == 1 ]]; then
    python3 v3-spike/kit/multiconsole/measured-campaign-dossiers.py "$root/historical-after-dossiers.json"
    cmp "$root/historical-dossiers.json" "$root/historical-after-dossiers.json"
  fi
  python3 - "$root/historical-capture/receipt.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
assert r["result"]=="CAPTURED_PENDING_READBACK" and r["business_writes_forwarded"]==0 and len(r["captures"])==6
r.update(result="PASS",canonical_readback_unchanged=True)
p.write_text(json.dumps(r,sort_keys=True)+"\n")
PY
  exit 0
fi
PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-readback.py > "$RUNNER_TEMP/glpi-receipt.json"
mv "$RUNNER_TEMP/glpi-receipt.json" "$root/receipt.json"
cat "$root/receipt.json"
if [[ -n "${V3_GLPI_E12_MANIFEST:-}" ]]; then
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-e12-readback.py "$V3_GLPI_E12_MANIFEST" "$root/e12-receipt.json"
  python3 v3-spike/kit/multiconsole/glpi-capture.py --e12
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-e12-readback.py "$V3_GLPI_E12_MANIFEST" "$root/e12-after.json"
  cmp "$root/e12-receipt.json" "$root/e12-after.json"
  python3 - "$root/e12-capture/receipt.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
assert r["result"]=="CAPTURED_PENDING_READBACK" and r["business_writes_forwarded"]==0 and len(r["captures"])==8
r.update(result="PASS",canonical_readback_unchanged=True)
p.write_text(json.dumps(r,sort_keys=True)+"\n")
PY
fi

# Preserve REST proof independently, and compare it after the browser readback.
if [[ "${V3_CAPTURE_CONSOLES:-0}" == 1 ]]; then
  python3 v3-spike/kit/multiconsole/glpi-capture.py
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-readback.py > "$RUNNER_TEMP/glpi-after.json"
  cmp "$root/receipt.json" "$RUNNER_TEMP/glpi-after.json"
  python3 - "$root/capture/receipt.json" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads(p.read_text())
assert r["result"]=="CAPTURED_PENDING_READBACK" and r["business_writes_forwarded"]==0
r.update(result="PASS",canonical_readback_unchanged=True)
p.write_text(json.dumps(r,sort_keys=True)+"\n")
PY
fi

# Optional publication only after the original no-write browser/readback proof.
# Shared caller keeps GLPI alive; receipts belong to the same canonical binding.
if [[ "${V3_GLPI_PUBLISH_LAB_FOLLOWUP:-0}" == 1 ]]; then
  test "${V3_SHARED_BASE:-0}" = 1
  test "${V3_SHARED_DYNAMIC_BINDING:-0}" = 1
  test -z "${V3_GLPI_E12_MANIFEST:-}"
  test "${V3_CAPTURE_CONSOLES:-0}" = 1
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-lab-publish.py > "$root/publication.json"
  python3 v3-spike/kit/multiconsole/glpi-capture.py --publication
  PYTHONPATH=v3-spike/vertical python3 v3-spike/kit/multiconsole/glpi-lab-publish.py > "$root/publication-replay.json"
  python3 - "$root" "$V3_SHARED_ROOT" <<'PY'
import json,pathlib,sys
root,out=map(pathlib.Path,sys.argv[1:])
a=json.loads((root/"publication.json").read_text())
b=json.loads((root/"publication-replay.json").read_text())
assert a["created"] is True and b["created"] is False
assert a.pop("created") is True and b.pop("created") is False
assert a==b and a["result"]=="PASS" and a["private"] is True
assert a["core_readback_unchanged"] is True and a["ticket_status_unchanged"] is True
assert a["production_authorized"] is False
a.update(first_publication_created=True,sequential_replay_reused=True)
(out/"glpi-private-publication.json").write_text(json.dumps(a,sort_keys=True,indent=2)+"\n")
p=root/"publication-capture/receipt.json"
r=json.loads(p.read_text())
assert r["classification"]=="V3_NATIVE_GLPI_PRIVATE_FOLLOWUP_CAPTURE" and r["result"]=="CAPTURED_PENDING_READBACK"
assert all(r[k]==a[k] for k in ("source_sha","run_id","incident_id","ticket_id","followup_id","marker"))
assert r["business_writes_forwarded"]==0 and r["production_authorized"] is False
r.update(result="PASS",sequential_replay_reused=True,canonical_readback_unchanged=True)
p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
(out/"glpi-private-publication-capture.json").write_text(p.read_text())
PY
fi
