#!/usr/bin/env bash
# One measured cache readback. No Worker, Temporal workflow or action authorization.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = qa/v3-e32-cache-installed-20261206
test "$(id -u)" != 0
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
bundle="$V3_ROOT/receiver-inbox/bundle"
result="$V3_ROOT/e32-proof"
scripts=$(cd "$(dirname "$0")" && pwd)
install -d -m 0700 "$result"
python3 - "$V3_ROOT" "$bundle" <<'PY'
import hashlib,json, pathlib,subprocess,sys
r,b=map(pathlib.Path,sys.argv[1:])
def require(ok):
    if not ok: raise ValueError("foreign OCI runtime or sealed metadata")
def h(data):return "sha256:"+hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
def docker(*args):return subprocess.check_output(["docker",*args],text=True,timeout=60).strip()
p=r/"receiver-proof"; t=read(p/"receipt.json"); m=read(b/"console-distribution-manifest.json")
a=(b/"enterprise-console-bom.json").read_bytes()
require(t["result"]=="PASS" and t["source_sha"]==m["source_sha"]=="8641caade2ed06182c8043b8dc81659a5c88421f"
        and t["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
        and t["producer_run"]==47696152027 and t["receiver_daemon"]==docker("info","--format","{{.ID}}")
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
PY
project=v3-e32-signed-readback
net="${project}_backend"
export V3_CACHE_AUDIT_VOLUME="$project-owner-state"
for kind in container volume network; do
  test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
for name in dependency-target v3-e32-a v3-e32-c; do ! docker container inspect "$name" >/dev/null 2>&1 || exit 1; done
! docker volume inspect "$V3_CACHE_AUDIT_VOLUME" >/dev/null 2>&1 || exit 1
ref() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"][sys.argv[2]]["reference"])' "$bundle/enterprise-console-bom.json" "$1"; }
for role in policy evidence enterprise-owner; do
  docker run --rm -i --network none --pull never --cap-drop ALL --security-opt no-new-privileges --read-only \
    --entrypoint python "$(ref "$role")" -I -B - "$role" < "$scripts/probe_e32_signed_modules.py" > "$result/import-$role.json"
done
for key in V3_DB_PASSWORD V3_LAB_TOKEN V3_DEPENDENCY_POLICY_READBACK_TOKEN; do
  printf -v "$key" '%s' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"; export "$key"
done
export AIOPS_INTERNAL_TOKEN="$V3_LAB_TOKEN" AIOPS_V3_E32_POLICY_READBACK=1
export V3_CLIENT_SOURCE_SHA=8641caade2ed06182c8043b8dc81659a5c88421f
python3 - > "$V3_ROOT/e32-overlay.json" <<'PY'
import json
flag={"AIOPS_V3_E32_POLICY_READBACK":"1","AIOPS_INTERNAL_TOKEN":"${V3_LAB_TOKEN:?required}"}
print(json.dumps({"services":{
 "evidence":{"pull_policy":"never","environment":flag},
 "policy":{"pull_policy":"never","environment":flag|{
     "V3_CLIENT_SOURCE_SHA":"${V3_CLIENT_SOURCE_SHA:?required}",
     "V3_DEPENDENCY_POLICY_READBACK_TOKEN":"${V3_DEPENDENCY_POLICY_READBACK_TOKEN:?required}"}}}}))
PY
compose=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml" -f "$V3_ROOT/e32-overlay.json")
cleanup(){
  docker rm -fv dependency-target v3-e32-a v3-e32-c >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
  docker volume rm "$V3_CACHE_AUDIT_VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core evidence twin policy
test "$(docker network inspect --format '{{.Internal}}' "$net")" = true
test -z "$("${compose[@]}" ps -q worker temporal temporal-postgres)"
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
owner=$(ref enterprise-owner)
docker volume create --label io.aiops.scope=e32-cache-readback "$V3_CACHE_AUDIT_VOLUME" >/dev/null
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only \
 --mount "type=volume,source=$V3_CACHE_AUDIT_VOLUME,target=/state" --entrypoint python "$owner" \
 -c 'import os; assert not os.listdir("/state"); os.chmod("/state",0o700); os.chown("/state",1000,1000)'
docker run -d --name dependency-target --hostname dependency-target --network "$net" --network-alias dependency-target --pull never --user 1000:1000 \
 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:mode=1777 \
 --mount "type=volume,source=$V3_CACHE_AUDIT_VOLUME,target=/state" \
 -e E32_OWNER_INTERNAL_LAB=1 -e AIOPS_V3_E32_POLICY_READBACK -e V3_CLIENT_SOURCE_SHA -e V3_LAB_TOKEN -e V3_DEPENDENCY_POLICY_READBACK_TOKEN \
 --entrypoint python "$owner" /lab/qa/dependency_product_worker_campaign.py /state/owner.json 18114 18115 --cache-readback-only >/dev/null
python3 - "$V3_ROOT/ready.json" <<'PY'
import json,re,subprocess,sys,time
from pathlib import Path
dest=Path(sys.argv[1])
deadline=time.monotonic()+360
while time.monotonic()<deadline:
    p=subprocess.run(["docker","logs","dependency-target"],text=True,capture_output=True,timeout=5,check=True)
    signals=[json.loads(line) for line in p.stdout.splitlines()
             if line.startswith("{") and '"E32_CACHE_READBACK_READY_ONLY"' in line]
    if len(signals)==1:
        dest.write_text(json.dumps(signals[0],sort_keys=True)); break
    if len(signals)>1: sys.exit("duplicate E32 handoff")
    running=subprocess.check_output(["docker","inspect","--format","{{.State.Running}}","dependency-target"],text=True,timeout=5).strip()
    if running!="true":
        # No credentials or raw model output exported. Print a fixed status and error class only.
        classes=re.findall(r"^([A-Z][A-Za-z]+(?:Error|Exception)):",p.stderr,re.M)
        sys.exit("E32 owner stopped before readiness: "+(classes[-1] if classes else "unknown"))
    time.sleep(0.35)
else: sys.exit("E32 readiness window was not reached")
PY
"${compose[@]}" exec -T --user 1000:1000 policy python -m policy.e32_readback_probe < "$V3_ROOT/ready.json" > "$V3_ROOT/policy-raw.json"
test "$(timeout 80s docker wait dependency-target)" = 0
docker cp dependency-target:/state/owner.json "$V3_ROOT/owner-raw.json"
test -z "$("${compose[@]}" ps -q worker temporal temporal-postgres)"
python3 - "$V3_ROOT" > "$result/cache-policy-readback.json" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
def read(k): return json.loads((p/k).read_bytes())
r,x,o=map(read,("ready.json","policy-raw.json","owner-raw.json"))
fields=("run_id","incident_id","review_id","resource","target_id","plan_sha256")
if (any(x[k]!=r[k] for k in fields) or o["readback_handoff"]!=r or o["source_sha"]!=r["source_sha"]
    or x["classification"]!="E32_POLICY_READBACK_WITH_FRESHNESS_ONLY"
    or x["operational_decision"]!="DENY" or type(x["max_attempts"]) is not int or x["max_attempts"]!=0
    or x["owner_rechecked_after_canonical_read"] is not True
    or x["action_authorized"] is not False or x["production_authorized"] is not False
    or o["result"]!="READBACK_WINDOW_CLOSED" or o["worker_executions"]!=0 or o["temporal_executions"]!=0
    or o["real_model_invocations"]!=2 or len(o["model_attestations"])!=2):
    sys.exit("unverified E32 outcome")
print(json.dumps({"result":"PASS_POLICY_READBACK_ONLY","source_sha":r["source_sha"],
                  **{k:r[k] for k in fields},
                  "operational_decision":"DENY","max_attempts":0,
                  "authorization_issued":False,"owner_rechecked_after_canonical_read":True,
                  "worker_executions":0,"temporal_executions":0,"real_model_invocations":2,
                  "production_authorized":False},sort_keys=True))
PY
