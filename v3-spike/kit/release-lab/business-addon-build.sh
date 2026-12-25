#!/usr/bin/env bash
# Run from repository root with the existing disposable registry on port 15080.
set -euo pipefail
: "${GLPI_LAB_IMAGE:?explicit tested GLPI digest required}"
MM_LAB_IMAGE="mattermost/mattermost-team-edition@sha256:35927b9c535a9eb74f0e45385d3fe5d8308b16e0464031f157a834da8af3ee73"
MM_LAB_DB_IMAGE="postgres@sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d"
MM_CALLBACK_BASE_IMAGE="python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"
GLPI_DB_IMAGE="mariadb@sha256:aed943ea1f5904cc600bc1459fb25fe09b1a4cf76b6c1ef9a65af57a8b9f1738"
N8N_IMAGE="n8nio/n8n@sha256:9c7871d5cc4fc2565bb905e4df5bf7d6a5a4bf2f4313fb99a2b3fa380f331d7c"
N8N_GATEWAY_BASE="python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7"
[[ "$GLPI_LAB_IMAGE" == "glpi/glpi@sha256:6bebc8758e2b8dbc1d9d197378ac8b89c2f312ca064f3b28df9d2b3842865900" ]]
[[ "$MM_LAB_IMAGE" =~ ^(docker.io/)?mattermost/mattermost-team-edition@sha256:[a-f0-9]{64}$ ]]
[[ "$MM_LAB_DB_IMAGE" =~ ^(docker.io/)?(library/)?postgres@sha256:[a-f0-9]{64}$ ]]
[[ "$MM_CALLBACK_BASE_IMAGE" =~ ^(docker.io/)?(library/)?python@sha256:[a-f0-9]{64}$ ]]
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$(id -u)" != 0
test "$V3_ROOT" = /tmp/aiops-v3-rootless-ci
test "$DOCKER_HOST" = "unix:///run/user/$(id -u)/docker.sock"
docker info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$(docker info --format '{{.DockerRootDir}}')" = "$V3_ROOT/docker-data"
source_sha="$(git rev-parse HEAD)"
out="${1:?BOM output directory required}"
[[ "$source_sha" =~ ^[a-f0-9]{40}$ ]]
test "$source_sha" = "$GITHUB_SHA"
[[ -z "$(git status --porcelain --untracked-files=no)" ]]
for ref in "$GLPI_LAB_IMAGE" "$MM_LAB_IMAGE" "$GLPI_DB_IMAGE" "$MM_LAB_DB_IMAGE" "$N8N_IMAGE" "$N8N_GATEWAY_BASE" "$MM_CALLBACK_BASE_IMAGE"; do
  [[ "$ref" =~ ^[^[:space:]@]+@sha256:[a-f0-9]{64}$ ]]
done
publish_local() {
  local role="$1" ref="$2"
  if [[ -n "${V3_INCREMENTAL_BASELINE_ROOT:-}" ]]; then
    local pinned
    pinned="$(python3 - "$V3_INCREMENTAL_BASELINE_ROOT/full-receiver-content/image-bom.json" "$role" "$ref" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,"v3-spike/kit/release-lab")
from oci_transport import read_bom,digest,require
raw=Path(sys.argv[1]).read_bytes()
require(digest(raw)=="sha256:b0600fc708693072c022d3fa85e7fc2ad1708e3b21c92fd28046b8d095a5db03","foreign baseline BOM")
row=read_bom(raw)["images"][sys.argv[2]]
if row["manifest_digest"]==sys.argv[3].split("@")[1]:
    print(row["reference"])
PY
)"
    if [[ -n "$pinned" ]]; then
      docker pull --platform linux/amd64 "$pinned"
      docker tag "$pinned" "127.0.0.1:15080/aiops-v3/$role:ci"
      printf 'OCI admitted baseline hit: %s\n' "$role"
      return
    fi
  fi
  # Reuse only an exact digest already present in this isolated daemon.
  # A mutable tag or a different platform never qualifies.
  if docker image inspect "$ref" --format '{{json .}}' 2>/dev/null | python3 -c 'import json,sys; x=json.load(sys.stdin); d=sys.argv[1].split("@")[1]; sys.exit(0 if x["Os"]=="linux" and x["Architecture"]=="amd64" and any(r.endswith("@"+d) for r in x.get("RepoDigests",[])) else 1)' "$ref"; then
    printf 'OCI vendor cache hit: %s\n' "$role"
  else
    docker pull --platform linux/amd64 "$ref"
  fi
  docker tag "$ref" "127.0.0.1:15080/aiops-v3/$role:ci"
}
publish_local glpi "$GLPI_LAB_IMAGE"
publish_local mattermost "$MM_LAB_IMAGE"
publish_local glpi-db "$GLPI_DB_IMAGE"
publish_local mattermost-db "$MM_LAB_DB_IMAGE"
publish_local n8n "$N8N_IMAGE"
build_gateway() {
  local role="$1" base="$2" dockerfile="$3"
  docker pull --platform linux/amd64 "$base"
  [[ "$base" =~ @sha256:[a-f0-9]{64}$ ]]
  docker build --platform linux/amd64 --network=none --build-arg "PYTHON_BASE=$base" \
    --build-arg "SOURCE_SHA=$source_sha" -f "$dockerfile" \
    -t "127.0.0.1:15080/aiops-v3/$role:ci" .
}
build_gateway n8n-intake "$N8N_GATEWAY_BASE" v3-spike/kit/n8n/gateway.Dockerfile
build_gateway mattermost-callback "$MM_CALLBACK_BASE_IMAGE" v3-spike/kit/mattermost-callback.Dockerfile
mkdir -p "$out"
python3 v3-spike/kit/poc-image-bom.py create-business-addon "$out" "$source_sha"
python3 v3-spike/kit/release-lab/business-addon-contract.py "$out/image-bom.json" "$source_sha"
