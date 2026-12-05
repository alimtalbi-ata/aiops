#!/usr/bin/env bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
source v3-spike/kit/multiconsole/shared-base.sh
v3_install_or_reuse
export V3_BOUND_RELAY_DIR="$RUNNER_TEMP/bound-n8n-private"
export V3_N8N_BOUND_E12="${V3_N8N_BOUND_E12:-0}"
case "$V3_N8N_BOUND_E12" in 0|1) ;; *) exit 1 ;; esac
mkdir -m 0700 "$V3_BOUND_RELAY_DIR"
export V3_N8N_INTAKE_TOKEN="$(openssl rand -hex 32)"
export V3_N8N_ENCRYPTION_KEY="$(openssl rand -hex 32)"
echo "::add-mask::$V3_N8N_INTAKE_TOKEN"
echo "::add-mask::$V3_N8N_ENCRYPTION_KEY"
test "$V3_N8N_INTAKE_TOKEN" != "$V3_LAB_TOKEN"
timeout 300s docker pull --platform linux/amd64 n8nio/n8n:2.40.6
timeout 300s docker pull --platform linux/amd64 python:3.13-slim
export V3_N8N_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' n8nio/n8n:2.40.6)"
export V3_N8N_GATEWAY_IMAGE="$(docker image inspect --format '{{index .RepoDigests 0}}' python:3.13-slim)"
[[ "$V3_N8N_IMAGE" =~ ^(docker.io/)?n8nio/n8n@sha256:[a-f0-9]{64}$ ]]
[[ "$V3_N8N_GATEWAY_IMAGE" =~ ^(docker.io/)?(library/)?python@sha256:[a-f0-9]{64}$ ]]
project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
n8=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml -f v3-spike/kit/n8n/compose.yml -f v3-spike/kit/multiconsole/n8n-bound.compose.yml --profile n8n-lab)
pid=""
cleanup() {
  "${n8[@]}" stop n8n-bound-intake >/dev/null 2>&1 || true
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -f "$V3_BOUND_RELAY_DIR/credentials.json" "$V3_BOUND_RELAY_DIR/workflows.json" "$V3_BOUND_RELAY_DIR/"*.log "$V3_BOUND_RELAY_DIR/cli.json"
}
trap cleanup EXIT
"${n8[@]}" config --quiet
PYTHONPATH=v3-spike/vertical:v3-spike/kit/observability python3 v3-spike/kit/multiconsole/n8n-bound-handoff.py host &
pid=$!
for i in $(seq 1 30); do
  [[ -S "$V3_BOUND_RELAY_DIR/ingestion.sock" ]] && break
  kill -0 "$pid"
  sleep 1
done
test -S "$V3_BOUND_RELAY_DIR/ingestion.sock"
"${n8[@]}" up -d --no-deps --no-build --pull never n8n-bound-intake
cid=$("${n8[@]}" ps -q n8n-bound-intake)
docker inspect "$cid" | python3 -c 'import json,sys;c,=json.load(sys.stdin);assert set(c["NetworkSettings"]["Networks"])=={sys.argv[1]+"_n8n_integration"};assert not c["HostConfig"]["Privileged"] and c["HostConfig"]["ReadonlyRootfs"] and c["HostConfig"]["CapDrop"]==["ALL"];assert not c["HostConfig"]["PortBindings"];assert not any(x.startswith("V3_LAB_TOKEN=") for x in c["Config"]["Env"])' "$project"
test "$(docker network inspect --format '{{.Internal}}' "${project}_n8n_integration")" = true
# Validate network and credential isolation from the actual n8n process.
"${n8[@]}" run --rm --no-deps -T --entrypoint node n8n -e 'const dns=require("node:dns").promises;(async()=>{if(process.getuid()!==1000||process.env.V3_LAB_TOKEN||process.env.V3_N8N_INTAKE_TOKEN)throw Error("credential fence");await dns.lookup("n8n-bound-intake");try{await dns.lookup("core");throw Error("backend reachable")}catch(e){if(!["ENOTFOUND","EAI_AGAIN"].includes(e.code))throw e;} if(!(await fetch("http://n8n-bound-intake:8188/health")).ok)throw Error("gateway");})().catch(e=>{console.error(e.message);process.exit(1)})'
python3 - "$V3_BOUND_RELAY_DIR" <<'PY'
import os,json,pathlib,sys
p=pathlib.Path(sys.argv[1])
cred={"id":"V3N8NBOUND000001","name":"V3 isolated bound intake","type":"httpHeaderAuth","data":{"name":"Authorization","value":"Bearer "+os.environ["V3_N8N_INTAKE_TOKEN"]}}
w=json.loads(pathlib.Path("integration/n8n/v3/incident-to-run.json").read_text())
assert w["active"] is False and len(w["nodes"])==2
e12=os.environ["V3_N8N_BOUND_E12"]=="1"
w["id"]="V3N8NBOUNDW00001";w["name"]="AIOPS V3 LAB — E12 canonical campaign" if e12 else "AIOPS V3 LAB — canonical ingestion handoff"
node=w["nodes"][1]
node["credentials"]={"httpHeaderAuth":{"id":cred["id"],"name":cred["name"]}}
node["parameters"]["url"]="http://n8n-bound-intake:8188/v3/lab/ingestion"
event={"event_id":"E12CAMPAIGN1" if e12 else "DEMO1","family":"E12_MODELED_CAMPAIGN" if e12 else "SYNTHETIC_LATENCY_DEMO","synthetic":True,"tenant":"synthetic-demo"}
node["parameters"]["jsonBody"]="={{ "+json.dumps(event)+" }}"
node["parameters"]["options"]["timeout"]=260000 if e12 else 90000
if e12:
    old=node["name"];node["name"]="Publish existing E12 canonical campaign"
    w["connections"]["Manual LAB trigger"]["main"][0][0]["node"]=node["name"]
(p/"credentials.json").write_text(json.dumps([cred]))
(p/"workflows.json").write_text(json.dumps([w]))
PY
for pair in credentials:credentials workflow:workflows; do
  action="${pair%:*}"; file="${pair#*:}"
  "${n8[@]}" run --rm --no-deps -T --entrypoint sh n8n -c 'umask 077; f=$(mktemp); trap "rm -f $f" EXIT; cat > "$f"; n8n "import:$1" --input="$f"' sh "$action" < "$V3_BOUND_RELAY_DIR/$file.json" > "$V3_BOUND_RELAY_DIR/$file.log" 2>&1 || { echo "Private n8n import failed"; exit 1; }
  rm "$V3_BOUND_RELAY_DIR/$file.json"
done
"${n8[@]}" run --rm --no-deps -T n8n execute --id=V3N8NBOUNDW00001 --rawOutput > "$V3_BOUND_RELAY_DIR/cli.json" 2> "$V3_BOUND_RELAY_DIR/cli.log"
for i in 1 2 3 4 5; do
  docker logs "$cid" > "$V3_BOUND_RELAY_DIR/gateway.log" 2> "$V3_BOUND_RELAY_DIR/gateway.stderr.log"
  [[ "$(grep -c '^V3_BOUND_N8N_RECEIPT ' "$V3_BOUND_RELAY_DIR/gateway.log" || true)" == 1 ]] && break
  sleep 1
done
if [[ "$V3_N8N_BOUND_E12" == 1 ]]; then
  python3 - <<'PY'
import os,pathlib,json,hashlib,socket,http.client
root=pathlib.Path(os.environ["V3_BOUND_RELAY_DIR"])
out=pathlib.Path(os.environ["RUNNER_TEMP"])/"v3-observability"
raw=(out/"e12-cases.json").read_bytes()
m=json.loads(raw)
lines=(root/"gateway.log").read_text().splitlines()
line,=lines
assert line.startswith("V3_BOUND_N8N_RECEIPT ")
r=json.loads(line.split(" ",1)[1])
assert r["classification"]=="V3_N8N_E12_CANONICAL_CAMPAIGN_HANDOFF" and r["source_sha"]==m["source_sha"]==os.environ["GITHUB_SHA"]
assert r["manifest_sha256"]==hashlib.sha256(raw).hexdigest()
assert r["run_ids"]==sorted(c["run_id"] for c in m["cases"]) and len(set(r["run_ids"]))==16
assert r["evidence_count"]==64 and r["model_generated"] is True and r["execution_submitted"] is False and r["production_authorized"] is False
class Conn(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(10)
        self.sock.connect(str(root/"ingestion.sock"))
def call(body,token):
    c=Conn("localhost",timeout=10)
    try:
        c.request("POST","/v3/lab/ingestion",json.dumps(body),{"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        res=c.getresponse();data=json.loads(res.read(8193));assert data["production_authorized"] is False
        return res.status,data
    finally:c.close()
event={"event_id":"E12CAMPAIGN1","family":"E12_MODELED_CAMPAIGN","synthetic":True,"tenant":"synthetic-demo"}
token=os.environ["V3_N8N_INTAKE_TOKEN"]
assert call(event,"0"*64)[0]==403
assert call(dict(event,synthetic=False),token)[0]==400
assert call(event,token)==(409,{"state":"ALREADY_ATTEMPTED","production_authorized":False})
assert (out/"e12-cases.json").read_bytes()==raw
r.update(result="PASS",native_cli_exit_success=True,replay_denied=True,foreign_auth_denied=True,
         non_synthetic_denied=True,core_token_forwarded=False,n8n_image=os.environ["V3_N8N_IMAGE"],
         callback_image=os.environ["V3_N8N_GATEWAY_IMAGE"])
(out/"e12-n8n.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("Native n8n E12 canonical 16-case campaign handoff PASS")
PY
  exit 0
fi
PYTHONPATH=v3-spike/vertical:v3-spike/kit/multiconsole python3 - <<'PY'
import os,pathlib,json,socket,http.client
from importlib import import_module
from evidence_retrieval import index_references
api=import_module("incident-binding");b=api.load()
root=pathlib.Path(os.environ["V3_BOUND_RELAY_DIR"]);out=pathlib.Path(os.environ["V3_SHARED_ROOT"])
line,=(root/"gateway.log").read_text().splitlines()
assert line.startswith("V3_BOUND_N8N_RECEIPT ")
r=json.loads(line.split(" ",1)[1])
assert r["classification"]=="V3_N8N_CANONICAL_INGESTION_HANDOFF" and r["source_sha"]==b["source_sha"]
assert r["run_id"]==b["run_id"] and r["incident_id"]==b["incident_id"]
assert index_references(r["evidence"])==index_references(b["evidence"]) and r["core_status"]=="CREATED"
assert r["production_authorized"] is False and r["execution_submitted"] is False
# Direct local negative readback: an already attempted publication must not write again.
class Conn(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(10)
        self.sock.connect(str(root/"ingestion.sock"))
def call(body,token):
    c=Conn("localhost",timeout=10)
    try:
        c.request("POST","/v3/lab/ingestion",json.dumps(body),{"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        res=c.getresponse();data=json.loads(res.read(8193));assert data["production_authorized"] is False
        return res.status,data
    finally:c.close()
event={"event_id":"DEMO1","family":"SYNTHETIC_LATENCY_DEMO","synthetic":True,"tenant":"synthetic-demo"}
assert call(event,"0"*64)[0]==403
assert call(dict(event,synthetic=False),os.environ["V3_N8N_INTAKE_TOKEN"])[0]==400
assert call(event,os.environ["V3_N8N_INTAKE_TOKEN"])==(409,{"state":"ALREADY_ATTEMPTED","production_authorized":False})
r.update(native_cli_exit_success=True,callback_receipt_count=1,replay_denied=True,foreign_auth_denied=True,non_synthetic_denied=True,
         core_token_forwarded=False,n8n_image=os.environ["V3_N8N_IMAGE"],callback_image=os.environ["V3_N8N_GATEWAY_IMAGE"])
(out/"n8n-bound.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
PY
