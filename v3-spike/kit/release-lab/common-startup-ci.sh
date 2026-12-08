#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
test "$(id -u)" != 0
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
python3 -B v3-spike/kit/release-lab/receive-native-console-companion.py "$RUNNER_TEMP/native-console-companion" "$RUNNER_TEMP/native-console-cold-proof.json" sha256:c83d14ca56d0539b7c6fbdc9be320a807a758d54d913c5bab00a17e114bcb8c3 sha256:8d0e711f024ced0d81c0e164d0476a779fc93077e2f60458da1c238bcdaeb46a 1d157c1b7ed74252dc6946b1641598b14f7a8832 47926178521 c0912e09-6417-496b-be81-02bed4cfd4c0 --existing-enterprise
mkdir -m 0700 "$RUNNER_TEMP/n8n-cold-proof"
python3 -B v3-spike/kit/n8n/receive-companion.py "$RUNNER_TEMP/n8n-companion" a2e76f27fdf9f38adc655ec7aa3484e49e2891af7e5ad4c614408f0dc0fd4b18 "$RUNNER_TEMP/n8n-cold-proof/receipt.json" --existing-enterprise
set -euo pipefail
python3 - <<'PY'
import hashlib,json,os,pathlib,subprocess
p=pathlib.Path(os.environ["RUNNER_TEMP"])
root=p/"native-console-support"
def sha(f): return "sha256:"+hashlib.sha256(f.read_bytes()).hexdigest()
assert not any(x.is_symlink() for x in root.rglob("*"))
assert sha(root/"support-manifest.json")=="sha256:c10de743ef25a7abe998ec027e58715819a8678d66895a6ed752309a0b444ca1"
assert sha(root/"support-public.der")=="sha256:73bd5a9fb3f8d56af7f9ea942cc5f876b54271fcadaeb7810a0aa147d7997b85"
assert sha(root/"support-manifest.sig")=="sha256:4830baa9e80e66d906026f5ab2a8cf1124957d36699ed3127d67549822b2cf62"
subprocess.run(["openssl","pkeyutl","-verify","-pubin","-keyform","DER","-inkey",str(root/"support-public.der"),"-rawin","-in",str(root/"support-manifest.json"),"-sigfile",str(root/"support-manifest.sig")],check=True)
m=json.loads((root/"support-manifest.json").read_text())
r=json.loads((p/"native-console-cold-proof.json").read_text())
actual={x.relative_to(root).as_posix():sha(x) for x in root.rglob("*") if x.is_file() and x.relative_to(root).as_posix() not in {"support-manifest.json","support-public.der","support-manifest.sig"}}
assert actual==m["files"] and len(actual)==9
assert m["classification"]=="V3_NATIVE_CONSOLE_SUPPORT_ASSEMBLED_ONLY" and m["production_authorized"] is False
assert m["cold_load_receipt_sha256"]=="sha256:57c6b8e4a6c7a7125c44accbc3bcb8f9ec8e50689fce9dbfd3bf05174244467d"
assert m["image_manifest_sha256"]==r["manifest_sha256"] and m["images"]==r["images"] and m["base_target"]==r["base_target"]
assert r["enterprise_daemon_load"] is True and r["cold_load_qualified"] is False and r["production_authorized"] is False
PY
set -euo pipefail
umask 077
root="$RUNNER_TEMP/native-console-support"
export GLPI_LAB_DB_PASSWORD="$(openssl rand -hex 24)" GLPI_LAB_ROOT_PASSWORD="$(openssl rand -hex 24)"
export MM_DB_PASSWORD="$(openssl rand -hex 24)"
for secret in "$GLPI_LAB_DB_PASSWORD" "$GLPI_LAB_ROOT_PASSWORD" "$MM_DB_PASSWORD"; do echo "::add-mask::$secret"; done
export GLPI_LAB_PORT=18081 MM_LAB_PORT=18065 MM_LAB_BACKEND_MODE=real
export MM_LAB_BINDING_DIR="$RUNNER_TEMP/private-native-binding"
mkdir -m 0700 "$MM_LAB_BINDING_DIR"
g=(docker compose -p v3-native-glpi-cold -f "$root/kit/glpi-native.compose.yml")
m=(docker compose -p v3-native-mm-cold -f "$root/kit/mattermost-native.compose.yml")
cleanup() { "${g[@]}" stop >/dev/null 2>&1 || true; "${m[@]}" stop >/dev/null 2>&1 || true; }
trap cleanup EXIT
"${g[@]}" up -d --pull never --no-build
"${m[@]}" up -d --pull never --no-build
ready=false
for i in $(seq 1 120); do
  if "${g[@]}" exec -T glpi test -f /var/glpi/config/config_db.php && curl -fsSL --max-time 5 http://127.0.0.1:18081/ -o "$RUNNER_TEMP/glpi-ready.html" && grep -qi GLPI "$RUNNER_TEMP/glpi-ready.html"; then ready=true; break; fi
  sleep 3
done
test "$ready" = true
ready=false
for i in $(seq 1 90); do
  if curl -fsS --max-time 5 http://127.0.0.1:18065/api/v4/system/ping > "$RUNNER_TEMP/mm-ready.json"; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
"${m[@]}" exec -T callback python - <<'PY'
import urllib.request,urllib.error,json
req=urllib.request.Request("http://127.0.0.1:8080/api/v1/mattermost/command",data=b"token=invalid",method="POST")
try:
    urllib.request.urlopen(req,timeout=5)
except urllib.error.HTTPError as e:
    assert e.code==403 and json.load(e)=={"error":"UNVERIFIED","policy":"DENY"}
else:
    raise AssertionError("unbound callback must deny")
PY
python3 - <<'PY'
import hashlib,json,os,pathlib,subprocess
p=pathlib.Path(os.environ["RUNNER_TEMP"])
cold=json.loads((p/"native-console-cold-proof.json").read_text())
def run(*a): return subprocess.check_output(["docker",*a],text=True).strip()
assert json.loads((p/"mm-ready.json").read_text())["status"]=="OK"
expected={"v3-native-glpi-cold":{"db":"glpi-db","glpi":"glpi"},"v3-native-mm-cold":{"db":"mattermost-db","mattermost":"mattermost","callback":"mattermost-callback"}}
rows={}
for project,services in expected.items():
    assert run("network","inspect","--format","{{.Internal}}",project+"_backend")=="true"
    for svc,tag in services.items():
        cid=run("ps","-q","--filter","label=com.docker.compose.project="+project,"--filter","label=com.docker.compose.service="+svc)
        r,=json.loads(run("inspect",cid))
        assert r["State"]["Running"] and r["Image"]==cold["images"][tag]["image_id"] and not r["HostConfig"]["Privileged"]
        assert all(b["HostIp"]=="127.0.0.1" for v in (r["HostConfig"]["PortBindings"] or {}).values() for b in v)
        assert not any(m["Destination"]=="/var/run/docker.sock" for m in r["Mounts"])
        if svc=="db": assert r["State"]["Health"]["Status"]=="healthy" and set(r["NetworkSettings"]["Networks"])=={project+"_backend"}
        if svc=="callback": assert set(r["NetworkSettings"]["Networks"])=={project+"_edge"} and all(not m["RW"] for m in r["Mounts"])
        rows[tag]={"container_id":r["Id"],"image_id":r["Image"],"running":True}
assert {v["container_id"] for v in rows.values()} <= set(run("ps","-q","--no-trunc").splitlines())
assert {v["image_id"] for v in rows.values()} <= set(run("image","ls","-aq","--no-trunc").splitlines())
out=p/"native-console-startup-proof"
out.mkdir()
(out/"receipt.json").write_text(json.dumps({"result":"PASS","classification":"V3_NATIVE_CONSOLE_ON_ENTERPRISE_STARTUP_ONLY","qualification_checkout_sha":os.environ["GITHUB_SHA"],"image_manifest_sha256":cold["manifest_sha256"],"support_manifest_sha256":"sha256:c10de743ef25a7abe998ec027e58715819a8678d66895a6ed752309a0b444ca1","receiver_daemon":cold["receiver_daemon"],"containers":rows,"glpi_ready":True,"mattermost_ready":True,"callback_unbound_denied":True,"pull_policy":"never","product_runtime_started":True,"business_integration_requalified":False,"production_authorized":False},sort_keys=True)+"\n")
(out/"cold-load.json").write_bytes((p/"native-console-cold-proof.json").read_bytes())
PY

# Native n8n start only: no import, no executions, no duplicate replay.
export V3_N8N_IMAGE=v3-n8n-native:ci V3_N8N_GATEWAY_IMAGE=v3-n8n-gateway:ci
export V3_N8N_ENCRYPTION_KEY="$(openssl rand -hex 32)" V3_N8N_INTAKE_TOKEN="$(openssl rand -hex 32)"
echo "::add-mask::$V3_N8N_ENCRYPTION_KEY"
echo "::add-mask::$V3_N8N_INTAKE_TOKEN"
test "$V3_N8N_INTAKE_TOKEN" != "$V3_LAB_TOKEN"
base="$V3_ROOT/receiver-inbox/bundle"
n=(docker compose -p v3-console-cold-ci -f "$base/compose.yml" -f "$base/compose.consoles.yml" -f "$PWD/v3-spike/kit/n8n/compose.installed.yml" -f "$PWD/v3-spike/kit/multiconsole/n8n-ui.compose.yml" --profile n8n-lab)
trap '"${n[@]}" stop n8n n8n-intake >/dev/null 2>&1 || true; cleanup' EXIT
"${n[@]}" up -d --no-deps --no-build --pull never n8n-intake n8n
bind=$("${n[@]}" port n8n 5678)
[[ "$bind" =~ ^127\.0\.0\.1:[0-9]+$ ]]
ready=false
for i in $(seq 1 60); do
  if curl -fsS --max-time 3 "http://$bind/rest/settings" >/dev/null; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
"${n[@]}" exec -T n8n node -e 'const dns=require("node:dns").promises;(async()=>{if(process.getuid()!==1000||process.env.V3_LAB_TOKEN||process.env.V3_N8N_INTAKE_TOKEN)throw Error("credential boundary");try{await dns.lookup("core");throw Error("backend reachable")}catch(e){if(!["ENOTFOUND","EAI_AGAIN"].includes(e.code))throw e;}const r=await fetch("http://n8n-intake:8188/health");if(!r.ok)throw Error("gateway health")})().catch(e=>{console.error(e.message);process.exit(1)})'
python3 - <<'PY'
import json,os,pathlib,subprocess
p=pathlib.Path(os.environ["RUNNER_TEMP"])
base=pathlib.Path(os.environ["V3_ROOT"])/"receiver-proof"
def read(path): return json.loads(path.read_text())
def run(*a): return subprocess.check_output(["docker",*a],text=True).strip()
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
r=read(base/"receipt.json"); core=read(base/"containers.json")
native=read(p/"native-console-startup-proof/receipt.json")
n8n=read(p/"n8n-cold-proof/receipt.json")
require(r["receiver_daemon"]==native["receiver_daemon"]==run("info","--format","{{.ID}}"),"daemon identity")
rows={}
for name,row in {**core,**native["containers"]}.items():
    current,=json.loads(run("inspect",row["container_id"]))
    require(current["State"]["Running"] and current["Image"]==row["image_id"],"running original "+name)
    rows[name]={"container_id":current["Id"],"image_id":current["Image"]}
for service,tag in (("n8n","v3-n8n-native:ci"),("n8n-intake","v3-n8n-gateway:ci")):
    cid=run("ps","-q","--filter","label=com.docker.compose.project=v3-console-cold-ci","--filter","label=com.docker.compose.service="+service)
    current,=json.loads(run("inspect",cid))
    require(current["State"]["Running"] and current["Image"]==n8n["images"][tag],"n8n image")
    expected={"v3-console-cold-ci_n8n_integration", "v3-console-cold-ci_"+("n8n_ui_edge" if service=="n8n" else "backend")}
    require(set(current["NetworkSettings"]["Networks"])==expected and not current["HostConfig"]["Privileged"],"n8n network")
    require(all(b["HostIp"]=="127.0.0.1" for v in (current["HostConfig"]["PortBindings"] or {}).values() for b in v),"loopback")
    rows[service]={"container_id":current["Id"],"image_id":current["Image"]}
# Names db are unique in the native receipt (glpi-db, mattermost-db).
require(len(rows)==20 and len({v["container_id"] for v in rows.values()})==20,"20 simultaneous service identities")
sql=run("exec",core["postgres"]["container_id"],"psql","-U","aiops","-d","aiops","-Atc","select json_build_object('aiops_runs_total',count(*),'aiops_runs_running',count(*) filter(where status='RUNNING'),'aiops_runs_blocked',count(*) filter(where status='BLOCKED'),'aiops_runs_resolved',count(*) filter(where status='RESOLVED')) from aiops.runs")
require(json.loads(sql)==r["sql_counts"],"canonical run counts unchanged")
out=p/"common-startup-proof";out.mkdir(mode=0o700)
(out/"receipt.json").write_text(json.dumps({"result":"PASS","classification":"V3_ENTERPRISE_LAB_COMMON_STARTUP_ONLY","source_sha":r["source_sha"],"receiver_daemon":r["receiver_daemon"],"containers":rows,"canonical_run_counts_unchanged":True,"n8n_health":True,"glpi_ready":True,"mattermost_ready":True,"callback_unbound_denied":True,"business_campaign_executed":False,"business_integration_requalified":False,"production_authorized":False},sort_keys=True)+"\n")
PY
