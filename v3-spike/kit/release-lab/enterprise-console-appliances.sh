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
case "${V3_NAMED_E17_SCHEMA:-0}" in
  0) python3 "$kit/release-lab/stage-e17-target.py" v3-spike "$state/e17-context" "$worker" > "$state/e17-context-report.json" ;;
  1)
    test "${V3_CONSOLE_PROFILE:-technical}" = full-enterprise
    # Same reviewed wheel versions and offline target build as native E17 CI.
    mkdir -m 0700 "$state/wheels"
    docker run --rm --platform linux/amd64 --entrypoint python -v "$state/wheels:/wheels" "$worker" -m pip download --only-binary=:all: --no-deps --dest /wheels cryptography==46.0.4 cffi==2.0.0 pycparser==2.23
    python3 "$kit/release-lab/stage-e17-target.py" v3-spike "$state/e17-context" "$worker" --named-owner "$state/wheels" > "$state/e17-context-report.json"
    python3 - "$state/e17-context" "$state/e17-context-report.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]); report=json.load(open(sys.argv[2]))
assert report["classification"]=="V3_E17_NAMED_TARGET_BUILD_CONTEXT"
assert {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}==report["files"]
PY
    ;;
  *) exit 2 ;;
esac
docker build --network none --pull --platform linux/amd64 -t 127.0.0.1:15080/aiops-v3/e17-target:ci "$state/e17-context"
install -m 0700 -d "$state/target-bom"
python3 "$kit/poc-image-bom.py" create-e17-target "$state/target-bom" "$GITHUB_SHA"
if [[ "${V3_NAMED_E17_SCHEMA:-0}" == 1 ]]; then
  target=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["images"]["e17-target"]["reference"])' "$state/target-bom/image-bom.json")
  verify_named_imports=$(cat <<'PY'
import sys
import importlib.util
from pathlib import Path
sys.path.append("/app")
spec = importlib.util.find_spec("shared.db")
if spec is None or spec.origin is None or Path(spec.origin).resolve(strict=True) != Path("/app/shared/db.py"):
    raise ValueError("unexpected Worker shared.db import origin")
PY
  cat "$kit/release-lab/verify-e17-image-imports.py"
  )
  docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges -e AIOPS_INTERNAL_TOKEN=synthetic-ci-import-only-never-production --entrypoint python "$target" -I -B -c "$verify_named_imports" < "$state/e17-context-report.json"
  docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint python "$target" -I -B -c 'import cryptography; from cryptography.hazmat.primitives.asymmetric import rsa,padding; from cryptography.hazmat.primitives import hashes; assert cryptography.__version__=="46.0.4"; k=rsa.generate_private_key(public_exponent=65537,key_size=2048); s=k.sign(b"LAB",padding.PKCS1v15(),hashes.SHA256()); k.public_key().verify(s,b"LAB",padding.PKCS1v15(),hashes.SHA256()); print("NAMED_E17_OFFLINE_RSA_PASS")'
fi
python3 "$kit/poc-image-bom.py" extend-e17 "$base" "$state/target-bom" "$state/e17-bom" "$GITHUB_SHA"
git archive --format=tar "$GITHUB_SHA" -- app/policy v3-spike/vertical v3-spike/qa "$kit/capacity-client-lab.Dockerfile" |
  docker build --network none --pull --platform linux/amd64 --build-arg "WORKER_BASE=$worker" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/capacity-client-lab.Dockerfile" -t 127.0.0.1:15080/aiops-v3/capacity-client:ci -
install -m 0700 -d "$state/capacity-bom"
python3 "$kit/poc-image-bom.py" create-capacity-client "$state/capacity-bom" "$GITHUB_SHA"
python3 "$kit/poc-image-bom.py" extend-capacity "$state/e17-bom" "$state/capacity-bom" "$state/distribution-bom" "$GITHUB_SHA"
git archive --format=tar "$GITHUB_SHA" -- app/core/main.py app/core/v3_n8n_admission.py app/core/v3_e32_reconcile.py app/core/v3_e32_select.py app/core/v3_e32_run_source.py app/core/v3_e32_native_reconcile.py app/policy v3-spike/vertical v3-spike/qa "$kit/enterprise-proxy-client-lab.Dockerfile" |
  docker build --network none --pull --platform linux/amd64 --build-arg "WORKER_BASE=$worker" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/enterprise-proxy-client-lab.Dockerfile" -t 127.0.0.1:15080/aiops-v3/enterprise-owner:ci -
# Catch missing transitive imports in the same Owner before it is distributed.
docker run --rm -i --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  --entrypoint python 127.0.0.1:15080/aiops-v3/enterprise-owner:ci -I -B - "$GITHUB_SHA" \
  < "$kit/release-lab/verify-e32-owner-writer-import.py"
if [[ "$GITHUB_REF_NAME" == "archive/v3-oci-common-storage-e32-producer-20261212" ]]; then
  docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python 127.0.0.1:15080/aiops-v3/enterprise-owner:ci -B -c 'import e32_probe_windows as w; import dependency_product_worker_campaign as c; assert c.retained_probe_windows is w.retained_probe_windows and c.project_measured_window is w.project_measured_window; print("PASS_E32_OWNER_WINDOW_IMPORT_NO_EXECUTION")'
fi
browser=mcr.microsoft.com/playwright/python:v1.51.0-noble
timeout 420s docker pull --platform linux/amd64 "$browser"
browser_digest=$(docker image inspect --format '{{index .RepoDigests 0}}' "$browser")
[[ "$browser_digest" =~ ^mcr\.microsoft\.com/playwright/python@sha256:[a-f0-9]{64}$ ]]
git archive --format=tar "$GITHUB_SHA" -- app/requirements.txt app/shared app/worker app/policy v3-spike/vertical v3-spike/qa "$kit/Dockerfile.enterprise-proxy-browser" |
  docker build --pull=false --platform linux/amd64 --build-arg "BROWSER_BASE=$browser_digest" --build-arg "SOURCE_SHA=$GITHUB_SHA" -f "$kit/Dockerfile.enterprise-proxy-browser" -t 127.0.0.1:15080/aiops-v3/enterprise-browser:ci -
install -m 0700 -d "$state/appliance-bom"
python3 "$kit/poc-image-bom.py" create-enterprise-appliances "$state/appliance-bom" "$GITHUB_SHA"
python3 "$kit/poc-image-bom.py" extend-enterprise "$state/distribution-bom" "$state/appliance-bom" "$state/enterprise-bom" "$GITHUB_SHA"
