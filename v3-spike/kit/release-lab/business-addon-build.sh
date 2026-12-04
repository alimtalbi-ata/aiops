#!/usr/bin/env bash
# Run from repository root with the existing disposable registry on port 15080.
set -euo pipefail
: "${GLPI_LAB_IMAGE:?explicit tested GLPI digest required}"
: "${MM_LAB_IMAGE:?explicit tested Mattermost digest required}"
source_sha="$(git rev-parse HEAD)"
out="${1:?BOM output directory required}"
[[ "$source_sha" =~ ^[a-f0-9]{40}$ ]]
[[ -z "$(git status --porcelain --untracked-files=no)" ]]
for ref in "$GLPI_LAB_IMAGE" "$MM_LAB_IMAGE"; do
  [[ "$ref" =~ ^[^[:space:]@]+@sha256:[a-f0-9]{64}$ ]]
done
publish_local() {
  local role="$1" ref="$2"
  docker pull --platform linux/amd64 "$ref"
  docker tag "$ref" "127.0.0.1:15080/aiops-v3/$role:ci"
}
publish_local glpi "$GLPI_LAB_IMAGE"
publish_local mattermost "$MM_LAB_IMAGE"
publish_local glpi-db mariadb:10.11
publish_local mattermost-db postgres:16-alpine
publish_local n8n n8nio/n8n:2.40.6
build_gateway() {
  local role="$1" base="$2" dockerfile="$3" pinned
  docker pull --platform linux/amd64 "$base"
  pinned="$(docker image inspect --format '{{index .RepoDigests 0}}' "$base")"
  [[ "$pinned" =~ @sha256:[a-f0-9]{64}$ ]]
  docker build --platform linux/amd64 --network=none --build-arg "PYTHON_BASE=$pinned" \
    --build-arg "SOURCE_SHA=$source_sha" -f "$dockerfile" \
    -t "127.0.0.1:15080/aiops-v3/$role:ci" .
}
build_gateway n8n-intake python:3.13-slim v3-spike/kit/n8n/gateway.Dockerfile
build_gateway mattermost-callback python:3.12-alpine v3-spike/kit/mattermost-callback.Dockerfile
mkdir -p "$out"
python3 v3-spike/kit/poc-image-bom.py create-business-addon "$out" "$source_sha"
python3 v3-spike/kit/release-lab/business-addon-contract.py "$out/image-bom.json" "$source_sha"
