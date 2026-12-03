#!/usr/bin/env bash
# Disposable CI receiver only. No checkout, build, source mount or production grant.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test -z "$(find "$GITHUB_WORKSPACE" -mindepth 1 -maxdepth 1 -print -quit)"
cd "$V3_ROOT/runtime-support"
bom="$V3_ROOT/e17-content-export/image-bom.json"
state="$V3_ROOT/enterprise-runtime"
test ! -e "$state"
install -m 0700 -d "$state"
export RUNNER_TEMP="$state"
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
assert bom["source_sha"]==pull["source_sha"]==status["source_sha"]==os.environ["GITHUB_SHA"]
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
python3 v3-spike/kit/release-lab/assemble.py "$state/base-bom.json" "$state/bundle"
export V3_DB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
export V3_LAB_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export V3_ENTERPRISE_PROXY_READBACK_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
for value in "$V3_DB_PASSWORD" "$V3_LAB_TOKEN" "$V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN" "$V3_ENTERPRISE_PROXY_READBACK_TOKEN"; do echo "::add-mask::$value"; done
owner_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["enterprise-owner"]["reference"])' "$bom")
browser_ref=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["enterprise-browser"]["reference"])' "$bom")
export ENTERPRISE_OWNER_IMAGE="$(docker image inspect --format '{{.Id}}' "$owner_ref")"
export OLLAMA_IMAGE=ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99
project=v3-enterprise-cold-runtime
compose=(docker compose --project-name "$project" --project-directory "$state/bundle" -f "$state/bundle/compose.yml" -f "$V3_ROOT/runtime-support/v3-spike/kit/compose.enterprise-proxy-lab.yml")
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
  docker volume rm enterprise-proxy-report enterprise-proxy-state enterprise-proxy-browser-captures >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
}
trap cleanup EXIT
"${compose[@]}" config --format json | python3 -c 'import json,sys; cfg=json.load(sys.stdin); bom=json.load(open(sys.argv[1])); assert set(cfg["services"])==set(bom["images"]); assert cfg["networks"]["backend"]["internal"] is True; assert all(r["image"]==bom["images"][k]["reference"] and "build" not in r and not r.get("privileged") and not r.get("devices") and not r.get("network_mode") and (k=="gamma" or not r.get("ports")) for k,r in cfg["services"].items())' "$state/base-bom.json"
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core twin evidence policy
for seed in poc-seed.sql poc-seed-expanded.sql poc-seed-datacenter.sql; do
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$state/bundle/sql/$seed"
done
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 worker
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
export V3_CLIENT_SOURCE_SHA="$GITHUB_SHA"
docker volume create --label io.aiops.scope=enterprise-proxy-disposable-ci enterprise-proxy-report
docker volume create --label io.aiops.scope=enterprise-proxy-disposable-ci enterprise-proxy-state
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only \
  --mount type=volume,source=enterprise-proxy-report,target=/report --mount type=volume,source=enterprise-proxy-state,target=/state --entrypoint python "$image" \
  -c 'import os; [(os.chmod(p,0o700),os.chown(p,1000,1000)) for p in ("/report","/state")]'
docker create --name enterprise-proxy-target --hostname enterprise-proxy-target --network "$network" --network-alias enterprise-proxy-target --pull never \
  --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
  -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN -e V3_ENTERPRISE_PROXY_READBACK_TOKEN \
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
python - "$RUNNER_TEMP/enterprise-worker-report.json" "$GITHUB_SHA" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r["source_sha"]==sys.argv[2] and r["production_authorized"] is False
print(json.dumps({k:v for k,v in r.items() if k!="cases"},sort_keys=True))
print(json.dumps([{"incident_type":c["incident_type"],"phase":c["phase"],"result":c["result"],"error_type":c.get("error_type"),"http_status":c.get("http_status")} for c in r["cases"]]))
PY
test "$status" = 0
python - "$RUNNER_TEMP/enterprise-worker-report.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON"
assert r["completed"]==r["worker_receipts"]==r["temporal_histories"]==6
assert r["runs"]==12 and r["owner_free_readback_qualified"] is True
assert r["evidence"]==42 and r["validated_model_calls"]==12
assert r["recovered"]==r["not_recovered"]==3 and r["historical_target_teardown_cases"]==6
assert r["learn_reference_count"]==r["learn_negative_reference_count"]==3
PY

set -euo pipefail
services=(postgres core twin evidence policy temporal-postgres temporal worker)
worker=$("${compose[@]}" ps -q worker)
image="$ENTERPRISE_OWNER_IMAGE"
test "$image" = "$(docker image inspect --format '{{.Id}}' "$owner_ref")"
export V3_CLIENT_SOURCE_SHA="$GITHUB_SHA"
test "$(docker inspect --format '{{.State.Running}}' enterprise-proxy-target)" = false
docker stop v3-enterprise-a v3-enterprise-c
for name in enterprise-proxy-target v3-enterprise-a v3-enterprise-c; do
  test "$(docker inspect --format '{{.State.Running}}' "$name")" = false
done
replay() {
  docker run --rm --network v3-enterprise-cold-runtime_backend --pull never --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e ENTERPRISE_PROXY_REPLAY_ONLY=1 -e PYTHONDONTWRITEBYTECODE=1 \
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
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])
def snapshot(name):
    return {s:{"id":i,"started_at":t,"running":r=="true"}
            for s,i,t,r in (line.split() for line in (p/("enterprise-services-"+name+".txt")).read_text().splitlines())}
before,stopped,after=(snapshot(n) for n in ("before","stopped","after"))
assert len(before)==8 and set(before)==set(stopped)==set(after)
assert all(before[s]["id"]==stopped[s]["id"]==after[s]["id"] and before[s]["running"]
           and not stopped[s]["running"] and after[s]["running"]
           and before[s]["started_at"]!=after[s]["started_at"] for s in before)
a,b=(json.loads((p/("enterprise-replay-"+n+".json")).read_text()) for n in ("before","after"))
assert a==b and b["result"]=="PASS" and b["runs"]==12 and b["evidence"]==42
assert len(b["database_sha256"])==19 and b["temporal_histories"]==6
assert b["learn_references"]==3 and b["negative_references"]==0
for k in ("new_submissions_by_reader","new_inferences_by_reader","new_actions_by_reader"):assert b[k]==0
out={"classification":"SOURCE_ENTERPRISE_PROXY_SERVICE_RESTART","result":"PASS",
     "service_restart_qualified":True,"services":{"before":before,"stopped":stopped,"after":after},
     "owner_and_models_stopped":True,"replay":b,"production_authorized":False}
(p/"enterprise-restart-report.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
print(json.dumps({"result":"PASS","restarted_services":8,"databases_unchanged":19,"runs":12,"evidence":42,"temporal_histories":6}))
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
export V3_CLIENT_SOURCE_SHA="$GITHUB_SHA"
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
  -e HOME=/tmp -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e ENTERPRISE_PROXY_REPLAY_ONLY=1 \
  --mount type=volume,source=enterprise-proxy-report,target=/report,readonly \
  --mount type=volume,source=enterprise-proxy-state,target=/state \
  --mount type=volume,source=enterprise-proxy-browser-captures,target=/captures \
  --entrypoint python "$image" /lab/qa/enterprise_proxy_gamma_product_browser.py /report/enterprise-worker-report.json /report/enterprise-restart-report.json /captures
docker inspect enterprise-proxy-browser | python -c 'import json,sys; r,=json.load(sys.stdin); assert set(r["NetworkSettings"]["Networks"])=={"v3-enterprise-cold-runtime_backend"} and not r["HostConfig"]["PortBindings"] and not r["HostConfig"]["Privileged"]; assert not any(e.startswith(("V3_ENTERPRISE_PROXY_ACTIVITY_TOKEN=","V3_ENTERPRISE_PROXY_READBACK_TOKEN=")) for e in r["Config"]["Env"]); assert r["Image"]==sys.argv[1] and r["Config"]["Labels"]["org.opencontainers.image.revision"]==sys.argv[2] and r["HostConfig"]["ReadonlyRootfs"]; assert {(m["Type"],m["Destination"]) for m in r["Mounts"] if m["Type"]!="tmpfs"}=={("volume","/report"),("volume","/state"),("volume","/captures")}; assert all(not m["RW"] for m in r["Mounts"] if m["Destination"]=="/report"); print(json.dumps({"image_id":r["Image"],"source_mount":False,"mount_destinations":sorted(m["Destination"] for m in r["Mounts"]),"production_authorized":False}))' "$image" "$GITHUB_SHA" > "$RUNNER_TEMP/enterprise-browser-mounts.json"
set +e
timeout --kill-after=10s 1200s docker start -a enterprise-proxy-browser
status=$?
set -e
mkdir -p "$RUNNER_TEMP/enterprise-gamma-captures"
docker cp enterprise-proxy-browser:/captures/. "$RUNNER_TEMP/enterprise-gamma-captures/"
test "$status" = 0
python - "$RUNNER_TEMP/enterprise-gamma-captures" "$GITHUB_SHA" <<'PY'
import json,sys,pathlib,hashlib
p=pathlib.Path(sys.argv[1]);r=json.loads((p/"receipt.json").read_text())
assert r["source_sha"]==sys.argv[2] and r["result"]=="PASS" and r["no_response_fixtures"] is True
assert r["captures"]==72 and r["desktop_viewports"]==4 and len(r["cases"])==24
assert r["learn_positive_reads"]==r["learn_negative_reads"]==12
assert r["new_inferences_by_browser"]==r["new_submissions_by_browser"]==r["new_actions_by_browser"]==0
assert len({(c["run_id"],tuple(c["viewport"])) for c in r["cases"]})==24
assert len({c["run_id"] for c in r["cases"]})==6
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

python3 - "$state" <<'PY'
import hashlib,json,os,pathlib,sys
root=pathlib.Path(sys.argv[1])
files=["enterprise-worker-report.json","enterprise-restart-report.json","enterprise-gamma-captures/receipt.json","enterprise-owner-mounts.json","enterprise-browser-mounts.json"]
data=[json.loads((root/f).read_text()) for f in files]
report,restart,browser,owner,mount=data
assert report["source_sha"]==browser["source_sha"]==os.environ["GITHUB_SHA"]
assert report["result"]=="PASS_SOURCE_ENTERPRISE_PROXY_WORKER_COMPARISON" and restart["result"]==browser["result"]=="PASS"
assert restart["service_restart_qualified"] is True and browser["captures"]==72
assert owner["source_mount"] is mount["source_mount"] is False
out={"classification":"V3_ENTERPRISE_COLD_RUNTIME_LAB","result":"PASS","source_sha":os.environ["GITHUB_SHA"],
     "bom_sha256":os.environ["EXPECTED_BOM_SHA"],"proof_sha256":{f:hashlib.sha256((root/f).read_bytes()).hexdigest() for f in files},
     "runtime_qualified":True,"model_artifacts_fetched_separately":True,"source_checkout":False,"product_build":False,
     "production_authorized":False,"l4_ready":False}
(root/"enterprise-cold-runtime-status.json").write_text(json.dumps(out,sort_keys=True)+"\n")
PY
test -z "$(find "$GITHUB_WORKSPACE" -mindepth 1 -maxdepth 1 -print -quit)"
