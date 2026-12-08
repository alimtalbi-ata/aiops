#!/usr/bin/env bash
# Build the four existing LAB appliances against the already published runtime BOM.
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$#" = 2
base="$1"
state="$2"
test -f "$base/image-bom.json"
test ! -e "$state"
mkdir -m 0700 "$state"
kit=v3-spike/kit
worker=$(python3 - "$base/image-bom.json" "$GITHUB_SHA" <<'PY'
import json,sys
b=json.load(open(sys.argv[1]))
assert b["source_sha"]==sys.argv[2] and b["production_authorized"] is False
assert b["classification"]=="DISPOSABLE_POC_IMAGE_BOM"
assert set(b["images"])==set("postgres core twin evidence policy temporal-postgres temporal worker gamma".split())
print(b["images"]["worker"]["reference"])
PY
)
python3 "$kit/release-lab/stage-e17-target.py" v3-spike "$state/e17-context" "$worker" > "$state/e17-context-report.json"
docker build --network none --pull --platform linux/amd64 -t 127.0.0.1:15080/aiops-v3/e17-target:ci "$state/e17-context"
install -m 0700 -d "$state/target-bom"
python3 "$kit/poc-image-bom.py" create-e17-target "$state/target-bom" "$GITHUB_SHA"
python3 "$kit/poc-image-bom.py" extend-e17 "$base" "$state/target-bom" "$state/e17-bom" "$GITHUB_SHA"
git archive --format=tar "$GITHUB_SHA" -- app/policy v3-spike/vertical v3-spike/qa "$kit/capacity-client-lab.Dockerfile" |
  docker build --network none --pull --platform linux/amd64 --build-arg "WORKER_BASE=$worker" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/capacity-client-lab.Dockerfile" -t 127.0.0.1:15080/aiops-v3/capacity-client:ci -
install -m 0700 -d "$state/capacity-bom"
python3 "$kit/poc-image-bom.py" create-capacity-client "$state/capacity-bom" "$GITHUB_SHA"
python3 "$kit/poc-image-bom.py" extend-capacity "$state/e17-bom" "$state/capacity-bom" "$state/distribution-bom" "$GITHUB_SHA"
git archive --format=tar "$GITHUB_SHA" -- app/core/main.py app/core/v3_e32_reconcile.py app/core/v3_e32_select.py app/core/v3_e32_run_source.py app/core/v3_e32_native_reconcile.py app/core/v3_n8n_admission.py app/policy v3-spike/vertical v3-spike/qa "$kit/enterprise-proxy-client-lab.Dockerfile" |
  docker build --network none --pull --platform linux/amd64 --build-arg "WORKER_BASE=$worker" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/enterprise-proxy-client-lab.Dockerfile" -t 127.0.0.1:15080/aiops-v3/enterprise-owner:ci -
browser=mcr.microsoft.com/playwright/python:v1.51.0-noble
timeout 420s docker pull --platform linux/amd64 "$browser"
browser_digest=$(docker image inspect --format '{{index .RepoDigests 0}}' "$browser")
[[ "$browser_digest" =~ ^mcr\.microsoft\.com/playwright/python@sha256:[a-f0-9]{64}$ ]]
git archive --format=tar "$GITHUB_SHA" -- app/requirements.txt app/shared app/worker app/policy v3-spike/vertical v3-spike/qa "$kit/Dockerfile.enterprise-proxy-browser" |
  docker build --pull=false --platform linux/amd64 --build-arg "BROWSER_BASE=$browser_digest" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/Dockerfile.enterprise-proxy-browser" -t 127.0.0.1:15080/aiops-v3/enterprise-browser:ci -
install -m 0700 -d "$state/appliance-bom"
python3 "$kit/poc-image-bom.py" create-enterprise-appliances "$state/appliance-bom" "$GITHUB_SHA"
python3 "$kit/poc-image-bom.py" extend-enterprise "$state/distribution-bom" "$state/appliance-bom" "$state/enterprise-bom" "$GITHUB_SHA"
