#!/usr/bin/env bash
# One E17 observation before approval. No Worker or model in the witness project.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = qa/v3-e17-signed-pending-20261206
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
project=v3-e17-signed-pending
export V3_HITL_WITNESS_VOLUME="$project-target-audit"
for kind in container volume network; do
  test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
! docker volume inspect "$V3_HITL_WITNESS_VOLUME" >/dev/null 2>&1 || exit 1
for key in V3_DB_PASSWORD V3_LAB_TOKEN V3_E17_ACTIVITY_TOKEN; do
  printf -v "$key" '%s' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  export "$key"
done
PYTHONPATH="$scripts" python3 - "$V3_ROOT/receiver-proof/receipt.json" "$(docker info --format '{{.ID}}')" > "$V3_ROOT/e17-pending-overlay.json" <<'PY'
import os,sys,json
from pathlib import Path
from e17_standard_signed_overlay import bound_target
target=bound_target(Path(os.environ["RUNNER_TEMP"])/"signed.zip",Path(sys.argv[1]),sys.argv[2])
print(json.dumps({"services":{"e17-target":{
    "image":target,"pull_policy":"never","profiles":["pending-ci"],"command":["pending-hitl-only"],
    "user":"1000:1000","read_only":True,"tmpfs":["/tmp:mode=1777"],"networks":["backend"],
    "cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"volumes":["pending-audit:/audit"],
    "environment":{"GITHUB_ACTIONS":"true","AIOPS_INTERNAL_TOKEN":"${V3_LAB_TOKEN:?required}",
      "V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}","AIOPS_V3_E17_TARGET":"http://e17-target:816",
      "PYTHONDONTWRITEBYTECODE":"1","NO_PROXY":"127.0.0.1,localhost"}}},
    "volumes":{"pending-audit":{"external":True,"name":"${V3_HITL_WITNESS_VOLUME:?required}"}}}))
PY
compose=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml" -f "$V3_ROOT/e17-pending-overlay.json" --profile pending-ci)
cleanup() {
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
  docker volume rm "$V3_HITL_WITNESS_VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
ref="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["e17-target"]["reference"])' "$bundle/enterprise-console-bom.json")"
docker volume create --label io.aiops.scope=e17-pending-ci "$V3_HITL_WITNESS_VOLUME" >/dev/null
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only   --mount "type=volume,source=$V3_HITL_WITNESS_VOLUME,target=/audit" --entrypoint python "$ref"   -c 'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)'
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core twin evidence policy temporal-postgres temporal
"${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$bundle/sql/poc-seed.sql" >/dev/null
test "$(docker network inspect --format '{{.Internal}}' "${project}_backend")" = true
test -z "$("${compose[@]}" ps -q worker)"
"${compose[@]}" run --rm --no-deps --use-aliases -T e17-target > "$V3_ROOT/e17-pending-full.json"
test -z "$("${compose[@]}" ps -q worker)"
python3 - "$V3_ROOT/e17-pending-full.json" > "$result/preapproval.json" <<'PY'
import json,re,sys
required={"classification":"E17_PREAPPROVAL_LAB_WITNESS","result":"PASS_PREAPPROVAL_ONLY",
          "decision":"HUMAN_APPROVAL","operational_decision":"DENY",
          "submission_journal_state":"AVAILABLE","temporal_describe_status":"NOT_FOUND",
          "fixture_state":"DEGRADED","fixture_action_result_present":False,
          "approval_receipts":0,"worker_submissions":0,"approval_exercised":False,
          "business_workflow_executed":False,"production_authorized":False}
def same(actual,want): return type(actual) is type(want) and actual==want
x=json.load(open(sys.argv[1]))
if (any(not same(x.get(k),v) for k,v in required.items())
        or not re.fullmatch(r"RUN-[A-F0-9]{16}",x["run_id"])
        or not re.fullmatch(r"[A-Za-z0-9_-]{8,100}",x["incident_id"])
        or len(x["evidence"]) < 2):
    sys.exit("Unverified preapproval")
print(json.dumps({**required,"run_id":x["run_id"],"incident_id":x["incident_id"],
                  "evidence_count":len(x["evidence"]),"worker_started_in_witness_project":False},sort_keys=True))
PY
