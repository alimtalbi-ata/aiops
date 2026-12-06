#!/usr/bin/env bash
# One ephemeral E17 standard change on already verified signed OCI images.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = qa/v3-e17-signed-runtime-fixed-20261206
test "$(id -u)" != 0
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
bundle="$V3_ROOT/receiver-inbox/bundle"
result="$V3_ROOT/e17-proof"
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
require(t["result"]=="PASS" and t["source_sha"]==m["source_sha"]=="46e217695fb4fa7302ee7c742eb5ee01877f2d88"
        and t["classification"]=="V3_ENTERPRISE_CONSOLE_COLD_RECEIVER"
        and t["producer_run"]==47672261739 and t["receiver_daemon"]==docker("info","--format","{{.ID}}")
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
project=v3-e17-signed-standard
export V3_LAB_POLICY_VOLUME="$project-policy-audit"
export V3_AUTONOMOUS_AUDIT_VOLUME="$project-target-audit"
for kind in container volume network; do
  test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
for name in v3-e28-a v3-e28-c; do ! docker container inspect "$name" >/dev/null 2>&1 || exit 1; done
for name in "$V3_LAB_POLICY_VOLUME" "$V3_AUTONOMOUS_AUDIT_VOLUME"; do ! docker volume inspect "$name" >/dev/null 2>&1 || exit 1; done
for key in V3_DB_PASSWORD V3_LAB_TOKEN V3_E17_ACTIVITY_TOKEN V3_LAB_POLICY_ISSUER_TOKEN V3_LAB_POLICY_CONSUMER_TOKEN V3_LAB_POLICY_CONTEXT_TOKEN; do
  printf -v "$key" '%s' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  export "$key"
done
python3 "$scripts/e17_standard_signed_overlay.py" "$RUNNER_TEMP/signed.zip" "$V3_ROOT/receiver-proof/receipt.json" "$(docker info --format '{{.ID}}')" > "$V3_ROOT/e17-overlay.json"
compose=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml" -f "$V3_ROOT/e17-overlay.json" --profile e17-standard-ci)
"${compose[@]}" config --format json | python3 "$scripts/check_e17_effective_compose.py" "$bundle/enterprise-console-bom.json" > "$result/compose-preflight.json"
cleanup() {
  docker rm -fv v3-e28-a v3-e28-c >/dev/null 2>&1 || true
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
  docker volume rm "$V3_LAB_POLICY_VOLUME" "$V3_AUTONOMOUS_AUDIT_VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
ref() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"][sys.argv[2]]["reference"])' "$bundle/enterprise-console-bom.json" "$1"; }
docker volume create --label io.aiops.scope=e17-standard-ci "$V3_LAB_POLICY_VOLUME" >/dev/null
docker volume create --label io.aiops.scope=e17-standard-ci "$V3_AUTONOMOUS_AUDIT_VOLUME" >/dev/null
docker run --rm --network none --pull never --cap-drop ALL --security-opt no-new-privileges --read-only \
  --mount "type=volume,source=$V3_LAB_POLICY_VOLUME,target=/audit" --entrypoint python "$(ref policy)" \
  -c 'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700)'
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only \
  --mount "type=volume,source=$V3_AUTONOMOUS_AUDIT_VOLUME,target=/audit" --entrypoint python "$(ref e17-target)" \
  -c 'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)'
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core twin evidence policy temporal-postgres temporal worker
"${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$bundle/sql/poc-seed.sql" >/dev/null
network="$project"_backend
test "$(docker network inspect --format '{{.Internal}}' "$network")" = true
export OLLAMA_IMAGE=ollama/ollama@sha256:1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99
timeout 420s docker pull --platform linux/amd64 "$OLLAMA_IMAGE" >/dev/null
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$OLLAMA_IMAGE")" = linux/amd64
docker image inspect --format '{{json .RepoDigests}}' "$OLLAMA_IMAGE" | python3 -c 'import json,os,sys; assert os.environ["OLLAMA_IMAGE"] in json.load(sys.stdin)'
for role in a c; do
  name="v3-e28-$role"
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
  docker network connect --alias "$name" "$network" "$name"
  docker network disconnect bridge "$name"
  docker inspect "$name" | python3 -c 'import json,sys; r,=json.load(sys.stdin); assert set(r["NetworkSettings"]["Networks"])=={sys.argv[1]} and not r["HostConfig"]["PortBindings"] and not r["HostConfig"]["Privileged"]' "$network"
done
"${compose[@]}" run --rm --no-deps --use-aliases -T e17-target > "$V3_ROOT/e17-full-receipt.json"
python3 - "$V3_ROOT/e17-full-receipt.json" > "$result/worker-verify.json" <<'PY'
import json,re,sys
x=json.load(open(sys.argv[1])); a=x["action_receipt"]; v=x["verification"]; rid=x["workflow_id"]
assert x["result"]=="PASS" and x["classification"]=="V3_E17_AUTONOMOUS_CAMPAIGN"
assert x["worker_submissions"]==1 and x["hitl_receipts"]==0 and v["status"]=="RECOVERED"
assert re.fullmatch(r"RUN-[A-F0-9]{16}",rid) and a["binding"]["run_id"]==rid
assert x["production_authorized"] is a["production_authorized"] is False
print(json.dumps({"workflow_id":rid,"admission_id":a["admission_id"],"admission_sha256":a["admission_sha256"],
                  "consumed_at":a["consumed_at"],"history_events":x["history_events"],
                  "worker_submissions":1,"hitl_receipts":0,"verify":"RECOVERED","production_authorized":False},sort_keys=True))
PY
read -r run admission digest consumed < <(python3 -c 'import sys,json; j=json.load(open(sys.argv[1])); print(*(j[k] for k in ("workflow_id","admission_id","admission_sha256","consumed_at")))' "$result/worker-verify.json")
"${compose[@]}" exec -T policy python - "$run" "$admission" "$digest" "$consumed" > "$result/policy-consumption.json" <<'PY'
import json,sqlite3,sys
with sqlite3.connect("file:/var/lib/aiops-lab-policy/admissions.sqlite3?mode=ro",uri=True) as db:
    rows=db.execute("select run_id,admission_id,payload_hash,consumed_at from lab_admissions").fetchall()
if rows!=[tuple(sys.argv[1:])]: raise ValueError("Policy journal does not match the one Worker receipt")
print(json.dumps({"result":"PASS","row_count":1,"same_run_and_admission":True,"consumed_once":True,"production_authorized":False}))
PY
