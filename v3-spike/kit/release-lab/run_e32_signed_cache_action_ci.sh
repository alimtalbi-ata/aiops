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
[[ "$E32_SIGNED_EXPECTED_SOURCE_SHA" =~ ^[a-f0-9]{40}$ ]]
[[ "$E32_SIGNED_EXPECTED_PRODUCER_RUN" =~ ^[1-9][0-9]{0,15}$ ]]
bundle="$V3_ROOT/receiver-inbox/bundle"
result="$V3_ROOT/e32-action-proof"
scripts=$(cd "$(dirname "$0")" && pwd)
private=$(mktemp -d "$V3_ROOT/e32-action-private.XXXXXX")
cleanup_private(){
  rm -f -- "$private/"{overlay,plan,ready,driver,owner,joined,canonical}.json
  rmdir -- "$private" 2>/dev/null || true
}
trap cleanup_private EXIT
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
# The consolidated cold receiver recreates GAMMA during the signed archive
# qualification. Bind its final stock container, not the removed initial ID.
if t.get("gamma_archive_signed_readback") is True:
    g=read(p/"gamma-archive.json")
    require(g["classification"]=="V3_SIGNED_GAMMA_ARCHIVE_READBACK_ONLY"
            and g["result"]=="PASS" and g["source_sha"]==expected
            and g["producer_run"]==producer and g["receiver_daemon"]==t["receiver_daemon"]
            and g["initial_gamma_container"]==ids["gamma"]["container_id"]
            and g["image_id"]==inventory["gamma"]["engine_image_id"]
            and all(g[k] is True for k in ("default_disabled_before_after","exact_http_bytes","non_gamma_containers_unchanged","sql_counts_unchanged"))
            and g["production_authorized"] is False and g["business_campaign_executed"] is False)
    gamma_ids=[g[k] for k in ("initial_gamma_container","active_gamma_container","restored_gamma_container")]
    import re
    require(len(set(gamma_ids))==3 and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in gamma_ids))
    final,=json.loads(docker("inspect",gamma_ids[-1]))
    require(final["Id"]==gamma_ids[-1] and final["Image"]==inventory["gamma"]["engine_image_id"]
            and final["Config"]["Image"]==bom["images"]["gamma"]["reference"]
            and final["Config"]["Labels"]["com.docker.compose.project"]=="v3-console-cold-ci"
            and final["Config"]["Labels"]["com.docker.compose.service"]=="gamma"
            and not any(v.startswith("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB=") for v in final["Config"]["Env"])
            and final["State"]["Running"] is False)
    ids["gamma"]={"container_id":gamma_ids[-1]}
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
               "action_execution_attested":False,"production_authorized":False},f,sort_keys=True)
PY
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
ref() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"][sys.argv[2]]["reference"])' "$bundle/enterprise-console-bom.json" "$1"; }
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
owner=$(ref enterprise-owner)
docker volume create --label io.aiops.scope=e32-cache-action "$owner_state" >/dev/null
docker volume create --label "com.docker.compose.project=$project" --label com.docker.compose.volume=e32-policy-state "$policy_state" >/dev/null
for volume in "$owner_state" "$policy_state"; do
  docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN \
   --security-opt no-new-privileges --read-only --mount "type=volume,source=$volume,target=/state" \
   --entrypoint python "$owner" -c 'import os; assert not os.listdir("/state"); os.chmod("/state",0o700); os.chown("/state",1000,1000)'
done
docker run --rm --network none --pull never --cap-drop ALL --security-opt no-new-privileges --read-only \
   --entrypoint python "$owner" -B -c 'import pathlib,sys; assert pathlib.Path("/lab/source-sha").read_text().strip()==sys.argv[1]; import dependency_cache_receipt_join, dependency_cache_owner_bootstrap' "$E32_SIGNED_EXPECTED_SOURCE_SHA"
mapfile -t selected < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["start_services"]))' "$private/plan.json")
test "${#selected[@]}" = 8
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 "${selected[@]}"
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
  --entrypoint python "$owner" /lab/qa/dependency_product_worker_campaign.py /state/owner.json 18114 18115 --cache-policy-owner-only >/dev/null
python3 - "$private/ready.json" <<'PY'
import json,os,re,subprocess,sys,time
from pathlib import Path
dest=Path(sys.argv[1])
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
        classes=re.findall(r"^([A-Z][A-Za-z]+(?:Error|Exception)):",p.stderr,re.M)
        sys.exit("E32 owner stopped before readiness: "+(classes[-1] if classes else "unknown"))
    time.sleep(0.35)
else: sys.exit("E32 readiness window was not reached")
PY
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
    'import json,sys; from dependency_cache_receipt_join import join; a,b=json.load(sys.stdin); verdict=a["owner_verify"]["verification"]["record"]["verification"]["component_verdict"]; print(json.dumps(join(a,b,sys.argv[1],verdict),sort_keys=True))' \
    "$E32_SIGNED_EXPECTED_SOURCE_SHA" > "$private/joined.json"
install -m 0600 "$private/joined.json" "$result/joined-cache-receipt.json"
# This is a separate, read-only recheck. Keep the joined action/Verify receipt
# even if the Evidence read fails, but never declare the readback successful.
timeout 35s docker run --rm -i --network "$net" --pull never --user 1000:1000 \
    --cap-drop ALL --security-opt no-new-privileges --read-only \
    --mount "type=volume,source=$owner_state,target=/state,readonly" \
    -e AIOPS_V3_E32_CANONICAL_RECEIPT_READER=1 -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN \
    --entrypoint python "$owner" -B /lab/qa/dependency_cache_canonical_readback.py \
    < "$private/joined.json" > "$private/canonical.json"
install -m 0600 "$private/canonical.json" "$result/canonical-cache-receipt.json"
# The consolidated demonstration is a single explicit fresh LAB exercise.
# Keep the action and canonical proof even if the native UI readback fails.
if [[ "${E32_SIGNED_GAMMA_DEMO:-0}" == 1 ]]; then
  test "$E32_SIGNED_EXPECTED_SOURCE_SHA" = 5b3c3a0efd0f1f11110053a6d483cfa2439616ed
  test "$E32_SIGNED_EXPECTED_PRODUCER_RUN" = 47819922463
  test "$GITHUB_REF_NAME" = qa/v3-enterprise-consolidated-cold-20261207
  "${compose[@]}" stop worker
  docker stop v3-e32-a v3-e32-c >/dev/null
  for stopped in dependency-target v3-e32-a v3-e32-c; do
    test "$(docker inspect --format '{{.State.Running}}' "$stopped")" = false
  done
  test "$(docker inspect --format '{{.State.Running}}' "$("${compose[@]}" ps -aq worker)")" = false
  "${compose[@]}" up -d --no-deps --no-build --pull never --wait --wait-timeout 120 gamma
  gamma_id=$("${compose[@]}" ps -q gamma)
  PLAYWRIGHT_BROWSERS_PATH="$RUNNER_TEMP/e32-demo-browsers" \
    "$RUNNER_TEMP/e32-demo-venv/bin/python" "$scripts/e32-gamma-live-readback.py" \
    "$V3_ROOT" "$gamma_id" "$V3_ROOT/e32-gamma-demo-proof"
fi
# Retain a validated non-recovery as evidence, but fail the recovery exercise.
python3 - "$result/joined-cache-receipt.json" <<'PY'
import json,sys
with open(sys.argv[1]) as f:
    verdict=json.load(f)["component_verdict"]
if verdict != "RECOVERED":
    raise SystemExit("E32_CACHE_ACTION_NOT_RECOVERED")
PY
