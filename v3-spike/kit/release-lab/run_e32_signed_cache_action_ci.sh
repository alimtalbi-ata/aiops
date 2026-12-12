#!/usr/bin/env bash
# One controlled availability exercise on an authenticated signed LAB bundle.
# Separate from the historical readback receiver; no product checkout or build.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_RUN_ATTEMPT" = 1
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
test "$(id -u)" != 0
test ! -d app
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
# Full Enterprise uses an explicit LAB-only mode and never falls back to legacy admission.
profile=legacy17
# Ignore inherited named-mode settings; only explicit named modes activate them.
export E32_SIGNED_NAMED_RELEASE=0 E32_SIGNED_COMMON_RELEASE=0
case "${1:-}" in
  --common24-blocked-lab)
    test "$#" = 1
    test "$GITHUB_REPOSITORY" = alimtalbi-ata/aiops
    test "$GITHUB_REF_NAME" = archive/v3-oci-common-storage-e32-negative-evidence-20261212
    test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
    test "$E32_SIGNED_EXPECTED_SOURCE_SHA" = d482ff8405a3acca208f6e854a6483528a4c061a
    test "$E32_SIGNED_EXPECTED_PRODUCER_RUN" = 48977570435
    test "$E32_SIGNED_EXPECTED_VERDICT" = NOT_RECOVERED
    export E32_SIGNED_COMMON_RELEASE=1
    profile=full24
    ;;
  --named24-preflight-only|--named24-recovered-lab|--named24-nonrecovered-lab)
    test "$#" = 1
    test "$GITHUB_REPOSITORY" = alimtalbi-ata/aiops
    test "$GITHUB_REF_NAME" = archive/v3-e17-named-signed-receiver-20261209
    test "$E32_SIGNED_EXPECTED_SOURCE_SHA" = b0cc99568df55d2bbeb26403e9010f0700d33540
    test "$E32_SIGNED_EXPECTED_PRODUCER_RUN" = 48410245342
    export E32_SIGNED_NAMED_RELEASE=1
    case "$1" in
      --named24-preflight-only)
        scripts=$(cd "$(dirname "$0")" && pwd)
        exec python3 -O "$scripts/e32_full_launch_context.py" ;;
      --named24-recovered-lab) test "$E32_SIGNED_EXPECTED_VERDICT" = RECOVERED ;;
      --named24-nonrecovered-lab) test "$E32_SIGNED_EXPECTED_VERDICT" = NOT_RECOVERED ;;
    esac
    profile=full24
    ;;
  --full24-preflight-only)
    test "$#" = 1
    test "$GITHUB_REPOSITORY" = alimtalbi-ata/aiops
    test "$GITHUB_REF_NAME" = archive/v3-full-enterprise-retained-receiver-prep-20261208
    scripts=$(cd "$(dirname "$0")" && pwd)
    exec python3 -O "$scripts/e32_full_launch_context.py"
    ;;
  --full24-recovered-lab|--full24-nonrecovered-lab)
    test "$#" = 1
    test "$GITHUB_REPOSITORY" = alimtalbi-ata/aiops
    test "$GITHUB_REF_NAME" = archive/v3-full-enterprise-retained-receiver-prep-20261208
    case "$1" in
      --full24-recovered-lab) test "$E32_SIGNED_EXPECTED_VERDICT" = RECOVERED ;;
      --full24-nonrecovered-lab) test "$E32_SIGNED_EXPECTED_VERDICT" = NOT_RECOVERED ;;
    esac
    profile=full24
    ;;
  "") test "$#" = 0 ;;
  *) exit 2 ;;
esac
[[ "$E32_SIGNED_EXPECTED_SOURCE_SHA" =~ ^[a-f0-9]{40}$ ]]
[[ "$E32_SIGNED_EXPECTED_PRODUCER_RUN" =~ ^[1-9][0-9]{0,15}$ ]]
case "$E32_SIGNED_EXPECTED_VERDICT" in
  RECOVERED) recipe=--cache-policy-owner-only ;;
  NOT_RECOVERED) recipe=--cache-policy-owner-not-recovered ;;
  *) exit 1 ;;
esac
export E32_SIGNED_EXPECTED_VERDICT
bundle="$V3_ROOT/receiver-inbox/bundle"
result="$V3_ROOT/e32-action-proof"
scripts=$(cd "$(dirname "$0")" && pwd)
private=$(mktemp -d "$V3_ROOT/e32-action-private.XXXXXX")
cleanup_private(){
  rm -f -- "$private/"{overlay,plan,ready,driver,owner,joined,canonical,reconciled,core-terminal-readback,postgres-terminal-readback,temporal-terminal-readback,temporal-ui-receipt}.json "$private/temporal-history.png"
  rmdir -- "$private" 2>/dev/null || true
}
trap cleanup_private EXIT
if [[ "$profile" = full24 ]]; then
  admitted_daemon=$(python3 -O "$scripts/e32_full_launch_context.py" --claim-lab-recovery "$private")
  [[ "$admitted_daemon" =~ ^[0-9a-f-]{36}$ ]]
  image_bom="$bundle/full-enterprise-bom.json"
else
  image_bom="$bundle/enterprise-console-bom.json"
python3 - "$V3_ROOT" "$bundle" "$scripts" "$private" <<'PY'
import hashlib,json,os,pathlib,subprocess,sys,yaml
r,b,s,d=map(pathlib.Path,sys.argv[1:])
sys.path.insert(0,str(s))
from e32_cache_receiver_overlay import plan
expected=os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"]
producer=int(os.environ["E32_SIGNED_EXPECTED_PRODUCER_RUN"])
def require(ok):
    if not ok: raise ValueError("foreign OCI runtime or sealed metadata")
def h(data):return "sha256:"+hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
def docker(*args):return subprocess.check_output(["docker",*args],text=True,timeout=60).strip()
p=r/"receiver-proof"; t=read(p/"receipt.json"); m=read(b/"console-distribution-manifest.json")
a=(b/"enterprise-console-bom.json").read_bytes()
require(t["result"]=="PASS" and t["source_sha"]==m["source_sha"]==expected
        and t["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
        and t["producer_run"]==producer and t["receiver_daemon"]==docker("info","--format","{{.ID}}")
        and h(a)==t["bom_sha256"] and not any(t[k] for k in ("production_authorized","product_build","product_source_checkout","business_campaign_executed")))
files={f.relative_to(b).as_posix():h(f.read_bytes())[7:] for f in b.rglob("*")
       if f.is_file() and f.name!="console-distribution-manifest.json"}
require(files==m["files"])
bom=json.loads(a); inventory=read(p/"cold-images.json"); ids=read(p/"containers.json")
for role,row in bom["images"].items():
    observed,=json.loads(docker("image","inspect",row["reference"]))
    require(observed["Id"]==inventory[role]["engine_image_id"] and row["reference"] in observed["RepoDigests"])
for row in ids.values():
    require(docker("inspect","--format","{{.State.Running}}",row["container_id"])=="false")
p=plan(t,a,yaml.safe_load((b/"compose.yml").read_bytes()),source_sha=expected,producer_run=producer)
(d/"overlay.json").write_text(json.dumps(p["compose_overlay"],sort_keys=True))
(d/"plan.json").write_text(json.dumps(p,sort_keys=True))
# Reserve this verified cold receiver exactly once. An interruption after
# mkdir is terminal for the disposable run; cleanup must not remove the claim.
claim = r/"e32-action-claimed"
claim.mkdir(mode=0o700)
with (claim/"tuple.json").open("x") as f:
    json.dump({"classification":"E32_SIGNED_CACHE_RECIPE_CLAIMED",
               "source_sha":expected,"producer_run":producer,"receiver_daemon":t["receiver_daemon"],
               "expected_verdict":os.environ["E32_SIGNED_EXPECTED_VERDICT"],
               "action_execution_attested":False,"production_authorized":False},f,sort_keys=True)
PY
fi
mkdir -m 0700 "$result"
project=v3-e32-signed-action
net="${project}_backend"
owner_state="$project-owner-state"
policy_state="${project}_e32-policy-state"
for kind in container volume network; do
  ls_args=(ls -q)
  if [[ "$kind" == container ]]; then ls_args+=(-a); fi
  test -z "$(docker "$kind" "${ls_args[@]}" --filter "label=com.docker.compose.project=$project")"
done
for name in dependency-target v3-e32-a v3-e32-c; do ! docker container inspect "$name" >/dev/null 2>&1 || exit 1; done
for volume in "$owner_state" "$policy_state"; do ! docker volume inspect "$volume" >/dev/null 2>&1 || exit 1; done
ref() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"][sys.argv[2]]["reference"])' "$image_bom" "$1"; }
# Keep role lists out of the signed stock and use fresh, private credentials.
for key in V3_DB_PASSWORD V3_LAB_TOKEN V3_DEPENDENCY_ACTIVITY_TOKEN V3_DEPENDENCY_READBACK_TOKEN \
           V3_DEPENDENCY_POLICY_READBACK_TOKEN V3_E32_CACHE_ISSUER_TOKEN \
           V3_E32_CACHE_CONSUMER_TOKEN V3_E32_CACHE_OWNER_READER_TOKEN; do
  printf -v "$key" '%s' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"; export "$key"
  printf '::add-mask::%s\n' "${!key}"
done
export V3_CLIENT_SOURCE_SHA="$E32_SIGNED_EXPECTED_SOURCE_SHA"
compose=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml" -f "$private/overlay.json")
cleanup(){
  docker rm -fv dependency-target v3-e32-a v3-e32-c >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
  docker volume rm "$owner_state" "$policy_state" >/dev/null 2>&1 || true
  cleanup_private
}
trap cleanup EXIT
if [[ "$profile" = full24 ]]; then
  test "$(docker info --format '{{.ID}}')" = "$admitted_daemon"
fi
owner=$(ref enterprise-owner)
docker volume create --label io.aiops.scope=e32-cache-action "$owner_state" >/dev/null
docker volume create --label "com.docker.compose.project=$project" --label com.docker.compose.volume=e32-policy-state "$policy_state" >/dev/null
for volume in "$owner_state" "$policy_state"; do
  docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN \
   --security-opt no-new-privileges --read-only --mount "type=volume,source=$volume,target=/state" \
   --entrypoint python "$owner" -c 'import os; assert not os.listdir("/state"); os.chmod("/state",0o700); os.chown("/state",1000,1000)'
done
docker run --rm --network none --pull never --cap-drop ALL --security-opt no-new-privileges --read-only \
   --entrypoint python "$owner" -B -c 'import pathlib,sys; assert pathlib.Path("/lab/source-sha").read_text().strip()==sys.argv[1]; import dependency_cache_receipt_join, dependency_cache_owner_bootstrap, dependency_cache_native_job' "$E32_SIGNED_EXPECTED_SOURCE_SHA"
mapfile -t selected < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["start_services"]))' "$private/plan.json")
test "${#selected[@]}" = 8
if "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 "${selected[@]}"; then
  :
elif [[ "$profile" = full24 ]]; then
  # The entrypoint can print credential-bearing logs; retain only Docker state.
  {
    for role in "${selected[@]}"; do
      id=$("${compose[@]}" ps -a -q "$role" 2>/dev/null || true)
      if [[ "$id" =~ ^[0-9a-f]{12,64}$ ]]; then
        state=$(docker inspect --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}' "$id" 2>/dev/null || true)
        if [[ "$state" =~ ^(created|running|paused|restarting|removing|exited|dead)\ [0-9]{1,3}\ (true|false)$ ]]; then
          printf '%s %s\n' "$role" "$state"
          continue
        fi
      fi
      printf '%s UNKNOWN\n' "$role"
    done
  } > "$result/startup-states.txt"
  exit 1
else
  exit 1
fi
test "$(docker network inspect --format '{{.Internal}}' "$net")" = true
for role in "${selected[@]}"; do
  id=$("${compose[@]}" ps -q "$role")
  test -n "$id"
  docker inspect "$id" | python3 -c 'import json,sys; p,=json.load(sys.stdin); assert set(p["NetworkSettings"]["Networks"])=={sys.argv[1]} and not p["HostConfig"]["PortBindings"] and not p["HostConfig"]["Privileged"]' "$net"
done
for seed in poc-seed.sql poc-seed-expanded.sql; do
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$bundle/sql/$seed" >/dev/null
done
# Pull the two external models with the same pinned engine and model attestation used by E32.
export OLLAMA_IMAGE=ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99
timeout 420s docker pull --platform linux/amd64 "$OLLAMA_IMAGE" >/dev/null
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$OLLAMA_IMAGE")" = linux/amd64
docker image inspect --format '{{json .RepoDigests}}' "$OLLAMA_IMAGE" | python3 -c 'import json,os,sys; assert os.environ["OLLAMA_IMAGE"] in json.load(sys.stdin)'
for role in a c; do
  name="v3-e32-$role"
  if [[ "$role" == a ]]; then model=qwen2.5:0.5b-instruct; else model=qwen2.5:7b-instruct; fi
  docker run -d --name "$name" --network bridge --pull never --cap-drop ALL --security-opt no-new-privileges -e OLLAMA_NUM_PARALLEL=1 -e OLLAMA_MAX_LOADED_MODELS=1 -e OLLAMA_CONTEXT_LENGTH=4096 -e OLLAMA_KEEP_ALIVE=10m "$OLLAMA_IMAGE" >/dev/null
  ready=0
  for i in $(seq 1 60); do
    if docker exec "$name" ollama list >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
  done
  test "$ready" = 1
  timeout 420s docker exec "$name" ollama pull "$model" >/dev/null
  timeout 120s docker exec "$name" ollama run "$model" 'Reply with OK only.' >/dev/null
  docker network connect --alias "$name" "$net" "$name"
  docker network disconnect bridge "$name"
  docker inspect "$name" | python3 -c 'import json,sys; r,=json.load(sys.stdin); assert set(r["NetworkSettings"]["Networks"])=={sys.argv[1]} and not r["HostConfig"]["PortBindings"] and not r["HostConfig"]["Privileged"]' "$net"
done
role_env() {
  python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))[sys.argv[2]]; print("\n".join(k if v.startswith("${") else k+"="+v for k,v in sorted(e.items())))' "$private/plan.json" "$1"
}
mapfile -t owner_vars < <(role_env owner_environment)
mapfile -t driver_vars < <(role_env driver_environment)
test "${#owner_vars[@]}" = 9
test "${#driver_vars[@]}" = 6
owner_env=(); for entry in "${owner_vars[@]}"; do owner_env+=(-e "$entry"); done
driver_env=(); for entry in "${driver_vars[@]}"; do driver_env+=(-e "$entry"); done
docker run -d --name dependency-target --hostname dependency-target --network "$net" --network-alias dependency-target --pull never --user 1000:1000 \
  --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:mode=1777 \
  --mount "type=volume,source=$owner_state,target=/state" "${owner_env[@]}" \
  --entrypoint python "$owner" /lab/qa/dependency_product_worker_campaign.py /state/owner.json 18114 18115 "$recipe" >/dev/null
python3 - "$private/ready.json" "$result" "$scripts" <<'PY'
import json,os,re,subprocess,sys,time
from pathlib import Path
dest,result,scripts=map(Path,sys.argv[1:])
sys.path.insert(0,str(scripts))
from e32_owner_failure_diagnostics import summarize,read_report
def preserve(reason,stderr="",stopped=False):
    report=None
    if stopped:
        raw=dest.parent/"owner-failure-private.json"
        try:
            subprocess.run(["docker","cp","dependency-target:/state/owner.json",str(raw)],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=True)
            report=read_report(raw)
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
        finally:
            raw.unlink(missing_ok=True)
    evidence=summarize(report,stderr,reason,os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"],
                       os.environ["E32_SIGNED_EXPECTED_VERDICT"])
    with (result/"owner-readiness-diagnostic.json").open("x") as f:
        json.dump(evidence,f,sort_keys=True)
        f.write("\n")
deadline=time.monotonic()+360
while time.monotonic()<deadline:
    p=subprocess.run(["docker","logs","dependency-target"],text=True,capture_output=True,timeout=5,check=True)
    signals=[json.loads(line) for line in p.stdout.splitlines()
             if line.startswith("{") and '"E32_CACHE_POLICY_OWNER_READY_ONLY"' in line]
    if len(signals)==1:
        signal, = signals
        if signal.get("source_sha")!=os.environ["E32_SIGNED_EXPECTED_SOURCE_SHA"]:
            sys.exit("foreign E32 handoff source")
        dest.write_text(json.dumps(signal,sort_keys=True)+"\n"); break
    if len(signals)>1: sys.exit("duplicate E32 handoff")
    running=subprocess.check_output(["docker","inspect","--format","{{.State.Running}}","dependency-target"],text=True,timeout=5).strip()
    if running!="true":
        # No credentials or raw model output exported. Print a fixed status and error class only.
        preserve("OWNER_STOPPED",p.stderr,stopped=True)
        sys.exit("E32 owner stopped before readiness; bounded diagnostic preserved")
    time.sleep(0.35)
else:
    preserve("READINESS_TIMEOUT")
    sys.exit("E32 readiness window was not reached")
PY
if [[ "${E32_SIGNED_COMMON_RELEASE:-0}" == 1 ]]; then
  # The failed receiver was destroyed. This diagnosis may not reuse that Run or incident.
  python3 - "$private/ready.json" <<'PY'
import json,re,sys
from pathlib import Path
with Path(sys.argv[1]).open("rb") as f:
    raw=f.read(16385)
if not 0<len(raw)<=16384:
    raise SystemExit("E32 fresh LAB handoff size rejected")
r=json.loads(raw)
rid, incident=r.get("run_id"),r.get("incident_id")
if not (type(rid) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
        and rid not in ("RUN-A0F7E8C400490629", "RUN-36CEFFB75CB0F5BE", "RUN-DC377086BCF5D013")
        and type(incident) is str and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",incident)
        and incident not in ("INC-CI-INGEST-d32710f48224c3471a7af3068935b1fd",
                             "INC-CI-INGEST-18b08a347565fae023ed11dc42565168",
                             "INC-CI-INGEST-e897116c0a645a9595f413757bbb998f")):
    raise SystemExit("E32 fresh LAB handoff rejected before Policy")
print("E32_COMMON_FRESH_LAB_HANDOFF_CONFIRMED")
PY
fi
# The driver can issue via Policy; it never receives the consume or owner-action token.
timeout 70s docker run --rm -i --network "$net" --pull never --user 1000:1000 --cap-drop ALL \
  --security-opt no-new-privileges --read-only --tmpfs /tmp:mode=1777 "${driver_env[@]}" \
  --entrypoint python "$owner" /lab/qa/dependency_cache_policy_driver.py \
  < "$private/ready.json" > "$private/driver.json"
test "$(timeout 80s docker wait dependency-target)" = 0
docker cp dependency-target:/state/owner.json "$private/owner.json"
# Join inside the exact imported appliance with no network or mounted source.
join_input(){
  python3 - "$private/owner.json" "$private/driver.json" <<'PY'
import json,pathlib,sys
def read(p):
    with pathlib.Path(p).open("rb") as f: raw=f.read(262145)
    if not 0<len(raw)<=262144: raise ValueError("unbounded E32 receipt")
    return json.loads(raw)
print(json.dumps([read(p) for p in sys.argv[1:]]))
PY
}
join_input | docker run --rm -i --network none --pull never --user 1000:1000 --cap-drop ALL \
    --security-opt no-new-privileges --read-only --entrypoint python "$owner" -B -c \
    'import json,sys; from dependency_cache_receipt_join import join; a,b=json.load(sys.stdin); assert a["recipe_expected_verdict"]==sys.argv[2]; joined=join(a,b,sys.argv[1],sys.argv[2]); assert sys.argv[2]!="NOT_RECOVERED" or joined["probe_successes"]=={"baseline":5,"incident":0,"after":0}; print(json.dumps(joined,sort_keys=True))' \
    "$E32_SIGNED_EXPECTED_SOURCE_SHA" "$E32_SIGNED_EXPECTED_VERDICT" > "$private/joined.json"
install -m 0600 "$private/joined.json" "$result/joined-cache-receipt.json"
# Optional presentation receipt, never an action or reconciliation gate.
if ! python3 "$scripts/e32_demo_receipt_projection.py" "$private/owner.json" "$private/joined.json" "$result/e32-demo-measurements.json" 2>/dev/null; then
  printf '%s\n' 'E32_DEMO_PRESENTATION_EXPORT_NOT_AVAILABLE'
  rm -f -- "$result/e32-demo-measurements.json"
fi
# This is a separate, read-only recheck. Keep the joined action/Verify receipt
# even if the Evidence read fails, but never declare the readback successful.
timeout 35s docker run --rm -i --network "$net" --pull never --user 1000:1000 \
    --cap-drop ALL --security-opt no-new-privileges --read-only \
    --mount "type=volume,source=$owner_state,target=/state,readonly" \
    -e AIOPS_V3_E32_CANONICAL_RECEIPT_READER=1 -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN \
    --entrypoint python "$owner" -B /lab/qa/dependency_cache_canonical_readback.py \
    < "$private/joined.json" > "$private/canonical.json"
install -m 0600 "$private/canonical.json" "$result/canonical-cache-receipt.json"
# Reconcile on the same living signed LAB before owner state or services are destroyed.
# Separate job receives Core DB authority; the completed action owner never does.
if [[ "$profile" = full24 ]]; then
  test "$(docker info --format '{{.ID}}')" = "$admitted_daemon"
  python3 "$scripts/e32_native_receiver_reconcile.py" "$V3_ROOT" "$private" --full24 > "$private/reconciled.json"
else
  python3 "$scripts/e32_native_receiver_reconcile.py" "$V3_ROOT" "$private" > "$private/reconciled.json"
fi
install -m 0600 "$private/reconciled.json" "$result/core-reconciliation-receipt.json"
install -m 0600 "$private/core-terminal-readback.json" "$result/core-terminal-readback.json"
install -m 0600 "$private/postgres-terminal-readback.json" "$result/postgres-terminal-readback.json"
install -m 0600 "$private/temporal-terminal-readback.json" "$result/temporal-terminal-readback.json"
if [[ "${E32_SIGNED_CAPTURE_TEMPORAL_UI:-0}" == 1 ]]; then
  install -m 0600 "$private/temporal-ui-receipt.json" "$result/temporal-ui-receipt.json"
  python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); sys.exit(0 if r["result"]=="PASS" else 1)' "$result/temporal-ui-receipt.json"
  install -m 0600 "$private/temporal-history.png" "$result/temporal-history.png"
fi
# Compare all three independent outputs to the immutable launch expectation.
python3 - "$result" "$E32_SIGNED_EXPECTED_VERDICT" <<'PY'
import json,pathlib,sys
root=pathlib.Path(sys.argv[1]); expected=sys.argv[2]
def read(name):return json.loads((root/name).read_bytes())
j=read("joined-cache-receipt.json")
r=read("core-reconciliation-receipt.json")
v=read("core-terminal-readback.json")
status,stage=("BLOCKED","BLOCKED") if expected=="NOT_RECOVERED" else ("RESOLVED","PASS")
assert j["component_verdict"]==r["component_verdict"]==v["component_verdict"]==expected
assert r["status"]==v["status"]==status and v["reconcile_stage"]==stage
assert all(j[k]==r[k]==v[k] for k in ("run_id","incident_id","temporal_run_id","source_sha"))
assert all(x["production_authorized"] is False and x["learn_eligible"] is False for x in (j,r,v))
if expected=="NOT_RECOVERED" and j["probe_successes"]!={"baseline":5,"incident":0,"after":0}:
    raise SystemExit("NOT_RECOVERED requires original measured 5/0/0")
PY
