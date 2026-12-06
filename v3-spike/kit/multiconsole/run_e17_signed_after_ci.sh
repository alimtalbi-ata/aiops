#!/usr/bin/env bash
# One E17 fixture after a scripted SIMULATE_ONLY gate, no operator identity or model.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = qa/v3-e17-signed-after-20261206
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
project=v3-e17-signed-after
export V3_E17_TEST_AUDIT_VOLUME="$project-target-audit"
for kind in container volume network; do
  test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
! docker volume inspect "$V3_E17_TEST_AUDIT_VOLUME" >/dev/null 2>&1 || exit 1
for key in V3_DB_PASSWORD V3_LAB_TOKEN V3_E17_ACTIVITY_TOKEN; do
  printf -v "$key" '%s' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  export "$key"
done
PYTHONPATH="$scripts" python3 - "$V3_ROOT/receiver-proof/receipt.json" "$(docker info --format '{{.ID}}')" > "$V3_ROOT/e17-after-overlay.json" <<'PY'
import os,sys,json
from pathlib import Path
from e17_standard_signed_overlay import bound_target
target=bound_target(Path(os.environ["RUNNER_TEMP"])/"signed.zip",Path(sys.argv[1]),sys.argv[2])
print(json.dumps({"services":{"worker":{"pull_policy":"never","environment":{
    "AIOPS_V3_E17_TARGET":"http://e17-target:816","V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}"}},
    "e17-target":{
    "image":target,"pull_policy":"never","profiles":["approval-ci"],
    "user":"1000:1000","read_only":True,"tmpfs":["/tmp:mode=1777"],"networks":["backend"],
    "cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"volumes":["approval-audit:/audit"],
    "environment":{"GITHUB_ACTIONS":"true","AIOPS_INTERNAL_TOKEN":"${V3_LAB_TOKEN:?required}",
      "V3_E17_ACTIVITY_TOKEN":"${V3_E17_ACTIVITY_TOKEN:?required}","AIOPS_V3_E17_TARGET":"http://e17-target:816",
      "PYTHONDONTWRITEBYTECODE":"1","NO_PROXY":"127.0.0.1,localhost"}}},
    "volumes":{"approval-audit":{"external":True,"name":"${V3_E17_TEST_AUDIT_VOLUME:?required}"}}}))
PY
compose=(docker compose --project-name "$project" --project-directory "$bundle" -f "$bundle/compose.yml" -f "$V3_ROOT/e17-after-overlay.json" --profile approval-ci)
cleanup() {
  "${compose[@]}" down --volumes --remove-orphans --timeout 20 >/dev/null 2>&1 || true
  docker volume rm "$V3_E17_TEST_AUDIT_VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
ref="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["e17-target"]["reference"])' "$bundle/enterprise-console-bom.json")"
docker volume create --label io.aiops.scope=e17-after-ci "$V3_E17_TEST_AUDIT_VOLUME" >/dev/null
docker run --rm --network none --pull never --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --read-only   --mount "type=volume,source=$V3_E17_TEST_AUDIT_VOLUME,target=/audit" --entrypoint python "$ref"   -c 'import os; assert not os.listdir("/audit"); os.chmod("/audit",0o700); os.chown("/audit",1000,1000)'
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 postgres core twin evidence policy temporal-postgres temporal worker
"${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U aiops -d aiops < "$bundle/sql/poc-seed.sql" >/dev/null
test "$(docker network inspect --format '{{.Internal}}' "${project}_backend")" = true
test -n "$("${compose[@]}" ps -q worker)"
"${compose[@]}" run --rm --no-deps --use-aliases -T e17-target > "$V3_ROOT/e17-after-full.json"
test -n "$("${compose[@]}" ps -q worker)"
python3 - "$V3_ROOT/e17-after-full.json" > "$result/after-test-approval.json" <<'PY'
import hashlib,json,math,re,sys
def verify(x):
    def need(ok):
        if not ok: raise ValueError("unverified signed E17 test-approval report")
    def ident(s): return isinstance(s,str) and re.fullmatch(r"RUN-[A-F0-9]{16}",s)
    def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    a=x["action_receipt"]; b=a["binding"]; v=x["verification"]; audit=x["target_audit"]
    rid=x["workflow_id"]; compared=v["comparison_run_id"]; m=v["measurements"]
    need(x["classification"]=="V3_TEMPORAL_E17_LAB_RUNTIME" and x["result"]=="PASS"
         and x["activity_executor"]=="V3_PRODUCT_WORKER" and x["activities_completed"]==1
         and x["production_authorized"] is False and a["production_authorized"] is False
         and v["production_authorized"] is False and a["status"]=="SIMULATED")
    need(ident(rid) and ident(compared) and rid!=compared
         and rid==v["original_run_id"]==b["run_id"]==b["workflow_id"]
         and v["action_receipt_id"]==a["receipt_id"]
         and x["action_receipt_sha256"]==digest(a)==v["action_receipt_sha256"])
    need(audit["decision_count"]==2 and audit["reservation_count"]==1
         and audit["target_id"]==b["lab_action"]["target_id"]
         and v["status"]=="RECOVERED" and m["within_baseline_tolerance"] is True)
    vals={k:m[k] for k in ("baseline_ms","incident_ms","recovery_ms")}
    need(all(type(n) in (int,float) and math.isfinite(n) and n>0 for n in vals.values())
         and vals["incident_ms"]>vals["baseline_ms"] and vals["recovery_ms"]<vals["incident_ms"])
    return {"result":"PASS_TEST_APPROVAL_ONLY","run_id":rid,"comparison_run_id":compared,
            "approval_kind":"SCRIPTED_LAB_SIMULATE_ONLY","human_approval_verified":False,
            "activity_count":1,"history_events":x["history_events"],"worker_receipt_sha256":digest(a),
            "approval_receipt_sha256":b["receipt_sha256"],"audit_sha256":audit["audit_sha256"],
            "decision_count":2,"reservation_count":1,
            "verify":"RECOVERED","measurements_ms":vals,"production_authorized":False}
if __name__=="__main__":
    print(json.dumps(verify(json.load(open(sys.argv[1]))),sort_keys=True))
PY
