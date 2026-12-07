#!/usr/bin/env bash
# Disposable CI receiver only. No checkout, build, source mount or production grant.
set -euo pipefail
umask 077
# Independently choose the plan before any Docker mutation; never infer it from a report.
unset PYTHONOPTIMIZE
export V3_ENTERPRISE_CAMPAIGN_PROFILE="${V3_ENTERPRISE_CAMPAIGN_PROFILE:-historical-six}"
case "$V3_ENTERPRISE_CAMPAIGN_PROFILE" in
  historical-six) export V3_EXPECTED_EPISODES=6 ;;
  unified-two) export V3_EXPECTED_EPISODES=2 ;;
  *) echo "Unsupported Enterprise LAB campaign profile" >&2; exit 1 ;;
esac
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
console="${V3_CONSOLE_BUSINESS:-0}"
case "$console" in
  0) workspace="$GITHUB_WORKSPACE"; export V3_PRODUCT_SOURCE_SHA="$GITHUB_SHA"
     cd "$V3_ROOT/runtime-support"
     bom="$V3_ROOT/e17-content-export/image-bom.json"
     state="$V3_ROOT/enterprise-runtime"; bundle="$state/bundle"
     worker_overlay="$V3_ROOT/runtime-support/v3-spike/kit/compose.enterprise-proxy-lab.yml"
     history_overlay="$V3_ROOT/runtime-support/v3-spike/kit/compose.gamma-history-lab.yml" ;;
  1) case "$GITHUB_REF_NAME" in
       v3-spike/po-shared-runtime-20261204|qa/v3-console-demo-projection-20261206) ;;
       *) echo "Unauthorized Console LAB business receiver branch" >&2; exit 1 ;;
     esac
     test "$V3_ENTERPRISE_CAMPAIGN_PROFILE" = unified-two
     workspace="$V3_CONSOLE_WORKSPACE"
     test "$workspace" = "$V3_ROOT/business-empty-workspace"
     bundle="$V3_ROOT/receiver-inbox/bundle"
     cd "$bundle"
     bom="$bundle/enterprise-console-bom.json"
     state="$V3_ROOT/enterprise-console-business"
     worker_overlay="$bundle/compose.enterprise-proxy-lab.yml"
     history_overlay="$bundle/compose.gamma-history-lab.yml" ;;
  *) exit 1 ;;
esac
test -d "$workspace"
test -z "$(find "$workspace" -mindepth 1 -maxdepth 1 -print -quit)"
test ! -e "$state"
install -m 0700 -d "$state"
export RUNNER_TEMP="$state"
if [[ "$console" == 0 ]]; then
python3 - "$V3_ROOT" "$state" <<'PY'
import json,os,pathlib,subprocess,sys
root,state=map(pathlib.Path,sys.argv[1:])
sys.path.insert(0,"v3-spike/kit/release-lab")
from oci_transport import read_bom,digest
from assemble import SERVICES
raw=(root/"e17-content-export/image-bom.json").read_bytes()
bom=read_bom(raw)
pull_raw=(root/"enterprise-cold-pull.json").read_bytes()
pull=json.loads(pull_raw)
status=json.loads((root/"enterprise-cold-distribution-status.json").read_text())
assert bom["classification"]=="DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM"
assert bom["source_sha"]==pull["source_sha"]==status["source_sha"]==os.environ["V3_PRODUCT_SOURCE_SHA"]
assert digest(raw)==pull["bom_sha256"]==status["bom_sha256"]==os.environ["EXPECTED_BOM_SHA"]
assert pull["result"]==status["result"]=="PASS" and status["runtime_qualified"] is False
assert status["pull_receipt_sha256"]==digest(pull_raw)[7:]
assert set(pull["images_verified"])==set(bom["images"])
base={}
for name,row in bom["images"].items():
    cold=pull["images_verified"][name]
    assert all(cold[k]==v for k,v in row.items())
    info,=json.loads(subprocess.check_output(["docker","image","inspect",row["reference"]]))
    assert info["Id"]==cold["cold_engine_image_id"] and row["reference"] in info["RepoDigests"]
    if name in SERVICES:base[name]={**row,"engine_image_id":info["Id"]}
(state/"base-bom.json").write_text(json.dumps({**bom,"classification":"DISPOSABLE_POC_IMAGE_BOM","images":base},sort_keys=True)+"\n")
PY
/usr/bin/python3 -B v3-spike/kit/release-lab/assemble.py "$state/base-bom.json" "$bundle" --validate-v2
else
# Bind the actual cold receipt, original Console BOM and live image identities.
# This is a runtime image inventory, not a fabricated historical distribution receipt.
python3 - "$V3_ROOT" "$state" "$bundle" <<'PY'
import hashlib,json,os,pathlib,re,subprocess,sys
root,state,bundle=map(pathlib.Path,sys.argv[1:])
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def read(p):
    require(p.is_file() and not p.is_symlink(),"regular file required")
    return p.read_bytes()
def sha(raw): return "sha256:"+hashlib.sha256(raw).hexdigest()
def load(p): return json.loads(read(p))
def docker(*args): return subprocess.check_output(["docker",*args],text=True,timeout=60).strip()
e=os.environ; out=root/"receiver-proof"; receipt=load(out/"receipt.json")
require(sha(read(out/"receipt.json"))==e["V3_EXPECTED_CONSOLE_RECEIPT"],"receipt digest")
require(receipt["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER" and receipt["result"]=="PASS"
    and receipt["source_sha"]==e["V3_PRODUCT_SOURCE_SHA"]
    and receipt["producer_checkout_sha"]==e["V3_EXPECTED_CONSOLE_PRODUCER"]
    and receipt["producer_run"]==int(e["V3_EXPECTED_CONSOLE_RUN"])
    and receipt["receiver_daemon"]==e["V3_EXPECTED_CONSOLE_DAEMON"]==docker("info","--format","{{.ID}}")
    and receipt["producer_daemon"]!=receipt["receiver_daemon"]
    and receipt["bom_sha256"]==e["V3_EXPECTED_CONSOLE_BOM"]==e["EXPECTED_BOM_SHA"]
    and receipt["archive_sha256"]==e["V3_EXPECTED_CONSOLE_ARCHIVE"]
    and receipt["images"]==17 and receipt["containers"]==13
    and all(receipt[k] is False for k in ("business_campaign_executed","appliance_campaign_executed","product_build","product_source_checkout","production_authorized")),"cold receipt identity")
m=load(bundle/"console-distribution-manifest.json")
require(sha(read(bundle/"console-distribution-manifest.json"))==e["V3_EXPECTED_CONSOLE_SUPPORT"]
    and m["classification"]=="V3_ENTERPRISE_CONSOLE_BUNDLE_CONTENT" and m["source_sha"]==receipt["source_sha"]
    and m["producer_checkout_sha"]==receipt["producer_checkout_sha"] and m["production_authorized"] is False,"signed support identity")
require(all(not p.is_symlink() for p in bundle.rglob("*")),"linked bundle entry")
actual={p.relative_to(bundle).as_posix():sha(read(p))[7:] for p in bundle.rglob("*")
        if p.is_file() and p.name!="console-distribution-manifest.json"}
require(actual==m["files"],"signed bundle closure")
raw=read(bundle/"enterprise-console-bom.json"); b=json.loads(raw)
require(sha(raw)==receipt["bom_sha256"] and b["classification"]=="DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM"
    and b["source_sha"]==receipt["source_sha"] and b["production_authorized"] is False,"Console BOM")
appliances={"e17-target","capacity-client","enterprise-owner","enterprise-browser"}
services=set("postgres core twin evidence policy temporal-postgres temporal worker gamma temporal-ui prometheus grafana alertmanager".split())
images=load(out/"cold-images.json"); ids=load(out/"containers.json")
require(set(b["images"])==set(images)==services|appliances and set(ids)==services
    and set(receipt["appliance_images_verified"])==appliances,"image inventory")
base={}
for name,row in b["images"].items():
    cold=images[name]; info,=json.loads(docker("image","inspect",row["reference"]))
    require(cold["reference"]==row["reference"] and cold["config_digest"]==row["config_digest"]
        and info["Id"]==cold["engine_image_id"] and row["reference"] in info["RepoDigests"]
        and info["Os"]=="linux" and info["Architecture"]=="amd64","cold image identity")
    if name in services:
        require(ids[name]["image_id"]==info["Id"] and docker("inspect","--format","{{.State.Running}}",ids[name]["container_id"])=="false","technical project boundary")
        base[name]={**row,"engine_image_id":info["Id"]}
(state/"base-bom.json").write_text(json.dumps({"classification":"CONSOLE_RUNTIME_IMAGE_INVENTORY_ONLY",
    "source_sha":receipt["source_sha"],"production_authorized":False,"images":base},sort_keys=True)+"\n")
PY
fi
export V3_DB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
export V3_GRAFANA_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export V3_LAB_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export V3_ENTERPRISE_PROXY_READBACK_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
for value in "$V3_DB_PASSWORD" "$V3_GRAFANA_PASSWORD" "$V3_LAB_TOKEN" "$V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN" "$V3_ENTERPRISE_PROXY_READBACK_TOKEN"; do echo "::add-mask::$value"; done
owner_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["enterprise-owner"]["reference"])' "$bom")
browser_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["enterprise-browser"]["reference"])' "$bom")
export ENTERPRISE_OWNER_IMAGE="$(docker image inspect --format '{{.Id}}' "$owner_ref")"
export OLLAMA_IMAGE=ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99
project=v3-enterprise-cold-runtime
common=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml")
if [[ "$console" == 1 ]]; then common+=(-f "$bundle/compose.consoles.yml"); fi
compose=("${common[@]}" -f "$worker_overlay")
for kind in container volume network; do
  test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
for name in enterprise-proxy-target enterprise-proxy-browser v3-enterprise-a v3-enterprise-c; do
  if docker container inspect "$name" >/dev/null 2>&1; then exit 1; fi
done
for volume in enterprise-proxy-report enterprise-proxy-state enterprise-proxy-browser-captures; do
  if docker volume inspect "$volume" >/dev/null 2>&1; then exit 1; fi
done
cleanup() {
  docker rm -fv enterprise-proxy-target enterprise-proxy-browser v3-enterprise-a v3-enterprise-c >/dev/null 2>&1 || true
  "${compose[@]}" rm -sf gamma >/dev/null 2>&1 || true
  docker volume rm enterprise-proxy-report enterprise-proxy-state enterprise-proxy-browser-captures >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
}
trap cleanup EXIT
"${compose[@]}" config --format json | python3 -c 'import json,sys; cfg=json.load(sys.stdin); bom=json.load(open(sys.argv[1])); assert set(cfg["services"])==set(bom["images"]); assert cfg["networks"]["backend"]["internal"] is True; assert all(r["image"]==bom["images"][k]["reference"] and "build" not in r and not r.get("privileged") and not r.get("devices") and not r.get("network_mode") and (k in ("gamma","temporal-ui","prometheus","grafana","alertmanager") or not r.get("ports")) and all(p["host_ip"]=="127.0.0.1" for p in r.get("ports",[])) for k,r in cfg["services"].items()); assert all(v.get("read_only") is True and __import__("pathlib").Path(v["source"]).resolve().is_relative_to(__import__("pathlib").Path(sys.argv[2]).resolve()) for r in cfg["services"].values() for v in r.get("volumes",[]) if v["type"]=="bind"); assert all(v["target"]!="/var/run/docker.sock" for r in cfg["services"].values() for v in r.get("volumes",[])); assert "observability" not in cfg["networks"] or cfg["networks"]["observability"]["internal"] is True' "$state/base-bom.json" "$bundle"
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core twin evidence policy
for seed in poc-seed.sql poc-seed-expanded.sql poc-seed-datacenter.sql; do
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$bundle/sql/$seed"
done
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 worker
if [[ "$console" == 1 ]]; then
  "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 temporal-ui prometheus grafana alertmanager
fi
test "$(docker network inspect --format '{{.Internal}}' v3-enterprise-cold-runtime_backend)" = true
for name in postgres core twin evidence policy temporal-postgres temporal worker; do
  cid=$("${compose[@]}" ps -q "$name")
  test -n "$cid"
  docker inspect "$cid" | python3 -c 'import json,sys; r,=json.load(sys.stdin); expected=json.load(open(sys.argv[1]))["images"][sys.argv[2]]; assert r["Image"]==expected["engine_image_id"] and r["Config"]["Image"]==expected["reference"] and r["State"]["Health"]["Status"]=="healthy"; assert not r["HostConfig"]["Privileged"] and not r["HostConfig"].get("PortBindings") and set(r["NetworkSettings"]["Networks"])=={"v3-enterprise-cold-runtime_backend"}' "$state/base-bom.json" "$name"
done
set -euo pipefail
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
network=v3-enterprise-cold-runtime_backend
test "$(docker network inspect --format '{{.Internal}}' "$network")" = true
timeout 420s docker pull --platform linux/amd64 "$OLLAMA_IMAGE"
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$OLLAMA_IMAGE")" = linux/amd64
docker image inspect --format '{{json .RepoDigests}}' "$OLLAMA_IMAGE" | python -c 'import json,os,sys; assert os.environ["OLLAMA_IMAGE"] in json.load(sys.stdin)'
for role in a c; do
  name="v3-enterprise-$role"
  if [[ "$role" == a ]]; then model=qwen2.5:0.5b-instruct; else model=qwen2.5:7b-instruct; fi
  docker run -d --name "$name" --network bridge --pull never --cap-drop ALL --security-opt no-new-privileges -e OLLAMA_NUM_PARALLEL=1 -e OLLAMA_MAX_LOADED_MODELS=1 -e OLLAMA_CONTEXT_LENGTH=4096 -e OLLAMA_KEEP_ALIVE=10m "$OLLAMA_IMAGE"
  ready=0
  for i in $(seq 1 60); do
    if docker exec "$name" ollama list >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
  done
  test "$ready" = 1
  timeout 420s docker exec "$name" ollama pull "$model"
  timeout 120s docker exec "$name" ollama run "$model" 'Reply with OK only.' >/dev/null
  docker network connect --alias "$name" "$network" "$name"
  docker network disconnect bridge "$name"
  docker inspect "$name" | python -c 'import json,sys; r,=json.load(sys.stdin); assert set(r["NetworkSettings"]["Networks"])=={sys.argv[1]} and not r["HostConfig"]["PortBindings"] and not r["HostConfig"]["Privileged"]' "$network"
done

set -euo pipefail
worker=$("${compose[@]}" ps -q worker)
test -n "$worker"
image="$ENTERPRISE_OWNER_IMAGE"
test "$image" = "$(docker image inspect --format '{{.Id}}' "$owner_ref")"
network=v3-enterprise-cold-runtime_backend
export V3_CLIENT_SOURCE_SHA="$V3_PRODUCT_SOURCE_SHA"
docker volume create --label io.aiops.scope=enterprise-proxy-disposable-ci enterprise-proxy-report
docker volume create --label io.aiops.scope=enterprise-proxy-disposable-ci enterprise-proxy-state
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report --mount type=volume,source=enterprise-proxy-state,target=/state --entrypoint python "$image" \
  -c 'import os; [(os.chmod(p,0o700),os.chown(p,1000,1000)) for p in ("/report","/state")]'
docker create --name enterprise-proxy-target --hostname enterprise-proxy-target --network "$network" --network-alias enterprise-proxy-target --pull never \
  --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
  -e V3_ENTERPRISE_CAMPAIGN_PROFILE -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN -e V3_ENTERPRISE_PROXY_READBACK_TOKEN \
  -e ENTERPRISE_PROXY_OWNER_INTERNAL_LAB=1 -e PYTHONDONTWRITEBYTECODE=1 \
  --mount type=volume,source=enterprise-proxy-report,target=/report --mount type=volume,source=enterprise-proxy-state,target=/state --entrypoint python "$image" /lab/qa/enterprise_proxy_product_worker_campaign.py /report/enterprise-worker-report.json
docker inspect enterprise-proxy-target | python -c 'import json,sys; r,=json.load(sys.stdin); assert r["Image"]==sys.argv[1] and r["HostConfig"]["ReadonlyRootfs"] and not r["HostConfig"]["Privileged"] and not r["HostConfig"]["PortBindings"]; assert set(r["NetworkSettings"]["Networks"])=={"v3-enterprise-cold-runtime_backend"}; assert {(m["Type"],m["Destination"]) for m in r["Mounts"]}=={("volume","/report"),("volume","/state")}; print(json.dumps({"image_id":r["Image"],"source_mount":False,"mount_destinations":sorted(m["Destination"] for m in r["Mounts"]),"production_authorized":False}))' "$image" > "$RUNNER_TEMP/enterprise-owner-mounts.json"
set +e
timeout --kill-after=10s 1000s docker start -a enterprise-proxy-target
status=$?
set -e
docker run --rm --network none --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report,readonly --entrypoint python "$image" \
  -c 'import os,sys; fd=os.open("/report/enterprise-worker-report.json",os.O_RDONLY|os.O_NOFOLLOW); raw=os.read(fd,8388609); assert 0<len(raw)<=8388608; sys.stdout.buffer.write(raw)' \
  > "$RUNNER_TEMP/enterprise-worker-report.json"
python - "$RUNNER_TEMP/enterprise-worker-report.json" "$V3_PRODUCT_SOURCE_SHA" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r["source_sha"]==sys.argv[2] and r["production_authorized"] is False
print(json.dumps({k:v for k,v in r.items() if k!="cases"},sort_keys=True))
print(json.dumps([{"incident_type":c["incident_type"],"phase":c["phase"],"result":c["result"],"error_type":c.get("error_type"),"http_status":c.get("http_status")} for c in r["cases"]]))
PY
test "$status" = 0
python - "$RUNNER_TEMP/enterprise-worker-report.json" <<'PY'
import json,os,sys
r=json.load(open(sys.argv[1]))
n=int(os.environ["V3_EXPECTED_EPISODES"])
profile=os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"]
assert r["campaign_profile"]==profile and r["source_sha"]==os.environ["V3_PRODUCT_SOURCE_SHA"] and r["production_authorized"] is False
assert r["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
assert r["completed"]==r["worker_receipts"]==r["temporal_histories"]==len(r["cases"])==n
assert r["runs"]==2*n and r["owner_free_readback_qualified"] is True
assert r["evidence"]==7*n and r["validated_model_calls"]==2*n
assert r["recovered"]==r["not_recovered"]==n//2 and r["historical_target_teardown_cases"]==n
assert r["learn_reference_count"]==r["learn_negative_reference_count"]==n//2
expected=[(f,v) for f in ("VCENTER_API_DOWN","NAS_PROTOCOL_UNAVAILABLE","NETWORK_PACKET_LOSS") for v in ("RECOVERED","NOT_RECOVERED")] if profile=="historical-six" else [("VCENTER_API_DOWN","RECOVERED"),("NAS_PROTOCOL_UNAVAILABLE","NOT_RECOVERED")]
assert [(c["incident_type"],c["verify"]["record"]["verification"]["component_verdict"]) for c in r["cases"]]==expected
PY

set -euo pipefail
services=(postgres core twin evidence policy temporal-postgres temporal worker)
worker=$("${compose[@]}" ps -q worker)
image="$ENTERPRISE_OWNER_IMAGE"
test "$image" = "$(docker image inspect --format '{{.Id}}' "$owner_ref")"
export V3_CLIENT_SOURCE_SHA="$V3_PRODUCT_SOURCE_SHA"
test "$(docker inspect --format '{{.State.Running}}' enterprise-proxy-target)" = false
docker stop v3-enterprise-a v3-enterprise-c
for name in enterprise-proxy-target v3-enterprise-a v3-enterprise-c; do
  test "$(docker inspect --format '{{.State.Running}}' "$name")" = false
done
replay() {
  docker run --rm --network v3-enterprise-cold-runtime_backend --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    -e V3_ENTERPRISE_CAMPAIGN_PROFILE -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e ENTERPRISE_PROXY_REPLAY_ONLY=1 -e PYTHONDONTWRITEBYTECODE=1 \
    --mount type=volume,source=enterprise-proxy-report,target=/report,readonly --mount type=volume,source=enterprise-proxy-state,target=/state --entrypoint python "$image" \
    /lab/qa/enterprise_proxy_restart_replay.py /report/enterprise-worker-report.json
}
snapshot() {
  for svc in "${services[@]}"; do
    id=$("${compose[@]}" ps -aq "$svc")
    test -n "$id"
    test "$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$id")" = v3-enterprise-cold-runtime
    printf '%s ' "$svc"
    docker inspect --format '{{.Id}} {{.State.StartedAt}} {{.State.Running}}' "$id"
  done
}
replay > "$RUNNER_TEMP/enterprise-replay-before.json"
snapshot > "$RUNNER_TEMP/enterprise-services-before.txt"
"${compose[@]}" stop worker core twin evidence policy
"${compose[@]}" stop temporal
"${compose[@]}" stop postgres temporal-postgres
snapshot > "$RUNNER_TEMP/enterprise-services-stopped.txt"
"${compose[@]}" up -d --no-build --no-recreate --pull never --wait --wait-timeout 300 "${services[@]}"
snapshot > "$RUNNER_TEMP/enterprise-services-after.txt"
for name in enterprise-proxy-target v3-enterprise-a v3-enterprise-c; do
  test "$(docker inspect --format '{{.State.Running}}' "$name")" = false
done
replay > "$RUNNER_TEMP/enterprise-replay-after.json"
python - "$RUNNER_TEMP" <<'PY'
import json,os,sys,pathlib
p=pathlib.Path(sys.argv[1]); n=int(os.environ["V3_EXPECTED_EPISODES"])
def snapshot(name):
    return {s:{"id":i,"started_at":t,"running":r=="true"}
            for s,i,t,r in (line.split() for line in (p/("enterprise-services-"+name+".txt")).read_text().splitlines())}
before,stopped,after=(snapshot(n) for n in ("before","stopped","after"))
assert len(before)==8 and set(before)==set(stopped)==set(after)
assert all(before[s]["id"]==stopped[s]["id"]==after[s]["id"] and before[s]["running"]
           and not stopped[s]["running"] and after[s]["running"]
           and before[s]["started_at"]!=after[s]["started_at"] for s in before)
a,b=(json.loads((p/("enterprise-replay-"+n+".json")).read_text()) for n in ("before","after"))
assert a==b and b["result"]=="PASS" and b["campaign_profile"]==os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"]
assert b["runs"]==2*n and b["evidence"]==7*n and len(b["cases"])==n
assert len(b["database_sha256"])==1+3*n and b["temporal_histories"]==n
assert b["learn_references"]==n//2 and b["negative_references"]==0
for k in ("new_submissions_by_reader","new_inferences_by_reader","new_actions_by_reader"):assert b[k]==0
out={"classification":"SOURCE_ENTERPRISE_PROXY_SERVICE_RESTART","result":"PASS",
     "service_restart_qualified":True,"services":{"before":before,"stopped":stopped,"after":after},
     "owner_and_models_stopped":True,"replay":b,"production_authorized":False}
(p/"enterprise-restart-report.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
print(json.dumps({"result":"PASS","restarted_services":8,"databases_unchanged":1+3*n,"runs":2*n,"evidence":7*n,"temporal_histories":n}))
PY

set -euo pipefail
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(docker network inspect --format '{{.Internal}}' v3-enterprise-cold-runtime_backend)" = true
for name in enterprise-proxy-target v3-enterprise-a v3-enterprise-c; do
  test "$(docker inspect --format '{{.State.Running}}' "$name")" = false
done
image=$(docker image inspect --format '{{.Id}}' "$browser_ref")
python - "$browser_ref" "$image" <<'PY'
import json,os,sys,pathlib
p=pathlib.Path(os.environ["RUNNER_TEMP"])/"enterprise-browser-image.json"
p.write_text(json.dumps({"reference":sys.argv[1],"local_image_id":sys.argv[2],"cold_image":True})+"\n")
PY
export V3_CLIENT_SOURCE_SHA="$V3_PRODUCT_SOURCE_SHA"
docker volume create --label io.aiops.scope=enterprise-proxy-disposable-ci enterprise-proxy-browser-captures
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-browser-captures,target=/captures --entrypoint python "$image" \
  -c 'import os; os.chmod("/captures",0o700); os.chown("/captures",1000,1000)'
# The host receipt is mode 0600 under umask 077. Publish only its bounded
# bytes into the already owned report volume; no host file bind or chmod relaxation.
restart_sha=$(sha256sum "$RUNNER_TEMP/enterprise-restart-report.json" | cut -d' ' -f1)
docker run --rm -i --network none --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report --entrypoint python "$image" \
  -I -B -c 'import hashlib,json,os,sys; raw=sys.stdin.buffer.read(8388609); assert 0<len(raw)<=8388608 and hashlib.sha256(raw).hexdigest()==sys.argv[1]; doc=json.loads(raw); assert doc["result"]=="PASS" and doc["production_authorized"] is False; fd=os.open("/report/enterprise-restart-report.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600); f=os.fdopen(fd,"wb"); f.write(raw); f.flush(); os.fsync(f.fileno()); f.close()' "$restart_sha" < "$RUNNER_TEMP/enterprise-restart-report.json"
docker run --rm --network none --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report,readonly --entrypoint python "$image" \
  -I -B -c 'import hashlib,os,pathlib,stat,sys; p=pathlib.Path("/report/enterprise-restart-report.json"); s=p.lstat(); assert stat.S_ISREG(s.st_mode) and s.st_uid==1000 and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1; assert hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[1]' "$restart_sha"
docker create --name enterprise-proxy-browser --network v3-enterprise-cold-runtime_backend --pull never --user 1000:1000 \
  --cap-drop ALL --security-opt no-new-privileges --read-only --shm-size=256m --tmpfs /tmp:rw,nosuid,nodev,size=512m \
  -e HOME=/tmp -e V3_ENTERPRISE_CAMPAIGN_PROFILE -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e ENTERPRISE_PROXY_REPLAY_ONLY=1 \
  --mount type=volume,source=enterprise-proxy-report,target=/report,readonly \
  --mount type=volume,source=enterprise-proxy-state,target=/state \
  --mount type=volume,source=enterprise-proxy-browser-captures,target=/captures \
  --entrypoint python "$image" /lab/qa/enterprise_proxy_gamma_product_browser.py /report/enterprise-worker-report.json /report/enterprise-restart-report.json /captures
docker inspect enterprise-proxy-browser | python -c 'import json,sys; r,=json.load(sys.stdin); assert set(r["NetworkSettings"]["Networks"])=={"v3-enterprise-cold-runtime_backend"} and not r["HostConfig"]["PortBindings"] and not r["HostConfig"]["Privileged"]; assert not any(e.startswith(("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN=","V3_ENTERPRISE_PROXY_READBACK_TOKEN=")) for e in r["Config"]["Env"]); assert r["Image"]==sys.argv[1] and r["Config"]["Labels"]["org.opencontainers.image.revision"]==sys.argv[2] and r["HostConfig"]["ReadonlyRootfs"]; assert {(m["Type"],m["Destination"]) for m in r["Mounts"] if m["Type"]!="tmpfs"}=={("volume","/report"),("volume","/state"),("volume","/captures")}; assert all(not m["RW"] for m in r["Mounts"] if m["Destination"]=="/report"); print(json.dumps({"image_id":r["Image"],"source_mount":False,"mount_destinations":sorted(m["Destination"] for m in r["Mounts"]),"production_authorized":False}))' "$image" "$V3_PRODUCT_SOURCE_SHA" > "$RUNNER_TEMP/enterprise-browser-mounts.json"
set +e
timeout --kill-after=10s 1200s docker start -a enterprise-proxy-browser
status=$?
set -e
mkdir -p "$RUNNER_TEMP/enterprise-gamma-captures"
docker cp enterprise-proxy-browser:/captures/. "$RUNNER_TEMP/enterprise-gamma-captures/"
test "$status" = 0
python - "$RUNNER_TEMP/enterprise-gamma-captures" "$V3_PRODUCT_SOURCE_SHA" <<'PY'
import json,os,sys,pathlib,hashlib
p=pathlib.Path(sys.argv[1]);r=json.loads((p/"receipt.json").read_text()); n=int(os.environ["V3_EXPECTED_EPISODES"])
assert r["campaign_profile"]==os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"] and r["runs"]==2*n and r["evidence"]==7*n
assert r["source_sha"]==sys.argv[2] and r["result"]=="PASS" and r["no_response_fixtures"] is True
assert r["captures"]==12*n and r["desktop_viewports"]==4 and len(r["cases"])==4*n
assert r["learn_positive_reads"]==r["learn_negative_reads"]==2*n
assert r["new_inferences_by_browser"]==r["new_submissions_by_browser"]==r["new_actions_by_browser"]==0
assert len({(c["run_id"],tuple(c["viewport"])) for c in r["cases"]})==4*n
assert len({c["run_id"] for c in r["cases"]})==n
names=set()
for c in r["cases"]:
    assert c["verdict"] in ("RECOVERED","NOT_RECOVERED")
    assert (c["learn_case_sha256"] is not None)==(c["verdict"]=="RECOVERED")
    assert len(c["captures"])==3 and {f["file"].rsplit("-",1)[-1] for f in c["captures"]}=={"overview.png","dossier.png","learn.png"}
    for f in c["captures"]:
        assert pathlib.Path(f["file"]).name==f["file"] and f["file"].endswith(".png") and f["file"] not in names
        raw=(p/f["file"]).read_bytes()
        assert raw.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(raw).hexdigest()==f["sha256"]
        names.add(f["file"])
assert names=={x.name for x in p.glob("*.png")}
PY

# Attest the same cold-installed runtime while all eight restarted services are alive.
# The verifier and its dependency are part of the signed successor support manifest.
if [[ "$console" == 1 ]]; then
  python3 -B "$bundle/installed-measured-campaign-binding.py"
  if [[ -f "$bundle/installed-console-campaign.sh" ]]; then
    # The qualification checkout is separate from the installed product. Native
    # companion containers never mount the product backend or its source.
    cmp "$bundle/installed-console-campaign.sh" "$GITHUB_WORKSPACE/v3-spike/kit/multiconsole/installed-console-campaign.sh"
    env -u V3_LAB_TOKEN -u V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN -u V3_ENTERPRISE_PROXY_READBACK_TOKEN \
      bash "$bundle/installed-console-campaign.sh"
  fi
fi

# Qualify the actual packaged GAMMA profile against the same selected dossiers.
# No new incident, model call, Worker action or browser campaign.
"${compose[@]}" stop worker
for name in enterprise-proxy-target v3-enterprise-a v3-enterprise-c; do
  test "$(docker inspect --format '{{.State.Running}}' "$name")" = false
done
test "$(docker inspect --format '{{.State.Running}}' "$worker")" = false
export V3_GAMMA_HISTORY_VOLUME=enterprise-proxy-state
export V3_GAMMA_HISTORY_SOURCE_SHA="$V3_PRODUCT_SOURCE_SHA"
history=("${common[@]}" -f "$history_overlay")
test -z "$("${history[@]}" ps -aq gamma)"
"${history[@]}" config --format json | python3 -c 'import json,sys; c=json.load(sys.stdin); g=c["services"]["gamma"]; assert g["environment"]["AIOPS_V3_GAMMA_HISTORY_LAB"]=="1" and g["environment"]["V3_GAMMA_HISTORY_SOURCE_SHA"]==sys.argv[1]; assert c["volumes"]["gamma-history-state"]["external"] is True and c["volumes"]["gamma-history-state"]["name"]=="enterprise-proxy-state"; assert not any(k in g["environment"] for k in ("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN","V3_ENTERPRISE_PROXY_READBACK_TOKEN")); assert g["read_only"] is True and g["user"]=="1000:1000" and "build" not in g' "$V3_PRODUCT_SOURCE_SHA"
"${history[@]}" up -d --no-deps --no-build --pull never --wait --wait-timeout 300 gamma
gamma=$("${history[@]}" ps -q gamma)
test -n "$gamma"
docker inspect "$gamma" | python3 -c 'import json,sys; g,=json.load(sys.stdin); expected=json.load(open(sys.argv[1]))["images"]["gamma"]; assert g["Image"]==expected["engine_image_id"] and g["Config"]["Image"]==expected["reference"] and g["Config"]["User"]=="1000:1000" and g["State"]["Health"]["Status"]=="healthy"; assert g["HostConfig"]["ReadonlyRootfs"] and not g["HostConfig"]["Privileged"]; assert g["HostConfig"]["PortBindings"]=={"18080/tcp":[{"HostIp":"127.0.0.1","HostPort":"18080"}]}; assert set(g["NetworkSettings"]["Networks"])=={"v3-enterprise-cold-runtime_backend","v3-enterprise-cold-runtime_edge"}; assert {(m["Type"],m["Destination"]) for m in g["Mounts"] if m["Type"]!="tmpfs"}=={("volume","/audit"),("volume","/state")}; assert any(m["Name"]=="enterprise-proxy-state" and m["Destination"]=="/state" for m in g["Mounts"]); assert not any(e.startswith(("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN=","V3_ENTERPRISE_PROXY_READBACK_TOKEN=")) for e in g["Config"]["Env"]); print(json.dumps({"image_id":g["Image"],"container_id":g["Id"],"source_mount":False,"loopback_only":True,"production_authorized":False}))' "$state/base-bom.json" > "$state/enterprise-gamma-installed-image.json"
python3 - "$state" "$V3_PRODUCT_SOURCE_SHA" <<'PY'
import hashlib,json,os,pathlib,sys
from http.client import HTTPConnection
root=pathlib.Path(sys.argv[1]); n=int(os.environ["V3_EXPECTED_EPISODES"])
report=json.loads((root/"enterprise-worker-report.json").read_text())
browser=json.loads((root/"enterprise-gamma-captures/receipt.json").read_text())
def request(method,path,body=None,expected=200,host="127.0.0.1:18080"):
    conn=HTTPConnection("127.0.0.1",18080,timeout=60)
    try:
        headers={"Host":host,"Origin":"http://127.0.0.1:18080","Content-Type":"application/json"}
        conn.request(method,path,body=None if body is None else json.dumps(body),headers=headers)
        response=conn.getresponse(); raw=response.read(8388609)
        assert response.status==expected and len(raw)<=8388608,(method,path,response.status)
        return json.loads(raw)
    finally:conn.close()
inventory=request("GET","/api/v1/incident-catalog")
assert inventory["production_authorized"] is False
by_run={x["run_id"]:x for x in inventory["items"]}
assert len(by_run)==len(inventory["items"])
expected_runs={r for c in report["cases"] for r in (c["run_id"],c["comparison"]["comparison_run_id"])}
assert len(expected_runs)==2*n and expected_runs<=by_run.keys()
rows=[]
for c in report["cases"]:
    rid=c["run_id"]; verdict=c["comparison"]["component_verdict"]
    context=request("GET","/api/v1/incident-context/dynamic?run_id="+rid)
    assert context["historical_proxy_only"] is True and context["core"]["run"]["run_id"]==rid
    dossier=request("POST","/api/v1/enterprise-proxy/history",{"run_id":rid})
    expected=[x for x in browser["cases"] if x["run_id"]==rid]
    assert len(expected)==4 and all(x["dossier_sha256"]==dossier["dossier_sha256"] and x["verdict"]==verdict for x in expected)
    assert dossier["production_authorized"] is dossier["action_authorized"] is False
    assert dossier["original_evidence"]==c["comparison"]["original_evidence"] and dossier["comparison_evidence"]==c["comparison"]["comparison_evidence"]
    memory=request("GET","/api/v1/resolution-memory?run_id="+rid)
    cases=[{"case":c["learn"]["record"],"case_sha256":c["learn"]["case_sha256"]}] if verdict=="RECOVERED" else []
    assert memory["cases"]==cases and memory["production_authorized"] is False
    rows.append({"run_id":rid,"dossier_sha256":dossier["dossier_sha256"],"verdict":verdict,"learn_count":len(cases)})
for method,path,body,host in (
    ("GET","/api/v1/demo?simulate=1",None,"127.0.0.1:18080"),
    ("POST","/api/v1/hitl/dynamic/request",{"run_id":rows[0]["run_id"]},"127.0.0.1:18080"),
    ("GET","/api/v1/incident-catalog",None,"foreign.invalid")):
    assert request(method,path,body,403,host)["production_authorized"] is False
assert len(rows)==n and sum(x["learn_count"] for x in rows)==n//2
out={"classification":"INSTALLED_GAMMA_HISTORICAL_PROFILE","source_sha":sys.argv[2],"result":"PASS","campaign_profile":os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"],"cases":rows,"catalog_runs":2*n,"denied_routes":3,"production_authorized":False}
(root/"enterprise-gamma-installed-readback.json").write_text(json.dumps(out,sort_keys=True)+"\n")
PY
# Stop the reader before checking original database bytes. Reuse existing hash helper.
"${history[@]}" stop gamma
test "$(docker inspect --format '{{.State.Running}}' "$gamma")" = false
docker run --rm --network none --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report,readonly --mount type=volume,source=enterprise-proxy-state,target=/state,readonly --entrypoint python "$ENTERPRISE_OWNER_IMAGE" \
  -B -c 'import sys,json,pathlib; sys.path[:0]=["/lab/qa","/lab/vertical"]; from enterprise_proxy_restart_replay import hashes; r=json.load(open("/report/enterprise-worker-report.json")); print(json.dumps(hashes(pathlib.Path("/state/enterprise-proxy"),r["cases"]),sort_keys=True))' > "$state/enterprise-gamma-installed-db-hashes.json"
python3 - "$state" <<'PY'
import json,os,pathlib,sys
p=pathlib.Path(sys.argv[1]); before=json.loads((p/"enterprise-gamma-captures/receipt.json").read_text())["database_sha256"]
after=json.loads((p/"enterprise-gamma-installed-db-hashes.json").read_text())
assert len(before)==1+3*int(os.environ["V3_EXPECTED_EPISODES"]) and before==after
PY

python3 - "$state" <<'PY'
import hashlib,json,os,pathlib,sys
root=pathlib.Path(sys.argv[1])
files=["enterprise-worker-report.json","enterprise-restart-report.json","enterprise-gamma-captures/receipt.json","enterprise-owner-mounts.json","enterprise-browser-mounts.json","enterprise-gamma-installed-image.json","enterprise-gamma-installed-readback.json","enterprise-gamma-installed-db-hashes.json"]
data=[json.loads((root/f).read_text()) for f in files]
report,restart,browser,owner,mount,gamma,readback,db_hashes=data
assert gamma["loopback_only"] is True and gamma["source_mount"] is False and readback["result"]=="PASS" and readback["source_sha"]==os.environ["V3_PRODUCT_SOURCE_SHA"] and db_hashes==browser["database_sha256"]
assert report["source_sha"]==browser["source_sha"]==os.environ["V3_PRODUCT_SOURCE_SHA"]
assert report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON" and restart["result"]==browser["result"]=="PASS"
profile=os.environ["V3_ENTERPRISE_CAMPAIGN_PROFILE"]; n=int(os.environ["V3_EXPECTED_EPISODES"])
assert report["campaign_profile"]==restart["replay"]["campaign_profile"]==browser["campaign_profile"]==readback["campaign_profile"]==profile
assert restart["service_restart_qualified"] is True and browser["captures"]==12*n
assert owner["source_mount"] is mount["source_mount"] is False
out={"classification":"V3_ENTERPRISE_CONSOLE_BUSINESS_LAB" if os.environ.get("V3_CONSOLE_BUSINESS")=="1" else "V3_ENTERPRISE_COLD_RUNTIME_LAB","result":"PASS","source_sha":os.environ["V3_PRODUCT_SOURCE_SHA"],
     "campaign_profile":profile,"bom_sha256":os.environ["EXPECTED_BOM_SHA"],"proof_sha256":{f:hashlib.sha256((root/f).read_bytes()).hexdigest() for f in files},
     "runtime_qualified":True,"installed_gamma_historical_profile_qualified":True,"model_artifacts_fetched_separately":True,"source_checkout":False,"product_build":False,
     "production_authorized":False,"l4_ready":False}
if os.environ.get("V3_CONSOLE_BUSINESS")=="1":
    name="enterprise-installed-measured-binding.json"
    installed=json.loads((root/name).read_text())
    assert installed["classification"]=="V3_INSTALLED_MEASURED_CAMPAIGN_BINDING" and installed["result"]=="PASS"
    assert installed["product_source_sha"]==os.environ["V3_PRODUCT_SOURCE_SHA"] and installed["qualification_checkout_sha"]==os.environ["GITHUB_SHA"]
    assert installed["runtime_attested_at_export"] is True and installed["console_integration_qualified"] is False and installed["production_authorized"] is False
    assert installed["binding"]["report_sha256"]==hashlib.sha256(json.dumps(report,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
    out["proof_sha256"][name]=hashlib.sha256((root/name).read_bytes()).hexdigest()
    out["installed_measured_binding_qualified"]=True
    if pathlib.Path(os.environ["V3_ROOT"],"receiver-inbox/bundle/installed-console-campaign.sh").is_file():
        name="enterprise-installed-native-console-receipt.json"
        native=json.loads((root/name).read_text())
        assert native["classification"]=="V3_INSTALLED_MEASURED_NATIVE_CONSOLE_CONVERGENCE" and native["result"]=="PASS"
        assert native["product_source_sha"]==installed["product_source_sha"] and native["qualification_checkout_sha"]==installed["qualification_checkout_sha"]
        assert native["service_ids"]==installed["binding"]["service_ids"] and native["canonical_tables_unchanged"]==6
        assert native["production_authorized"] is False
        out["proof_sha256"][name]=hashlib.sha256((root/name).read_bytes()).hexdigest()
        out["installed_native_console_convergence_qualified"]=True
    out["cold_receiver_receipt_sha256"]=os.environ["V3_EXPECTED_CONSOLE_RECEIPT"]
    out["archive_sha256"]=os.environ["V3_EXPECTED_CONSOLE_ARCHIVE"]
    out["receiver_daemon"]=os.environ["V3_EXPECTED_CONSOLE_DAEMON"]
(root/"enterprise-cold-runtime-status.json").write_text(json.dumps(out,sort_keys=True)+"\n")
PY
test -z "$(find "$workspace" -mindepth 1 -maxdepth 1 -print -quit)"
