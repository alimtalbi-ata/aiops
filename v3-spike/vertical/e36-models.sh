#!/usr/bin/env bash
# No deployment. Reuse the LAB network namespace and immutable local image.
set -euo pipefail
cd "$(dirname "$0")"
docker_lab() { docker --context rootless "$@"; }
target=aiops-e35-gamma-qualification
id=$(docker_lab inspect --format '{{.Id}}' "$target")
image=$(docker_lab inspect --format '{{.Image}}' "$id")
test "$image" = sha256:6ac6f7f55b919a6ccfc120372cbac8a66b811fbffc7a503c4315c15d4c9eeec6
test "$(docker_lab inspect --format '{{.State.Running}}' "$id")" = true
if [[ ${1:-} == --route-qwen35 ]]; then
  python3 -B - <<'PY'
from e36_isolated_models import read, DGX_ENDPOINT, DGX_MODEL
models = read(DGX_ENDPOINT.rsplit("/", 1)[0] + "/models")
print("HOST_DGX_EXACT_MATCH", any(isinstance(m, dict) and m.get("id") == DGX_MODEL
                                  for m in models.get("data", [])))
PY
fi
docker_lab run --pull=never --rm --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --network "container:$id" \
  --mount "type=bind,src=$PWD,dst=/e36,readonly" \
  --workdir /e36 --entrypoint python "$image" -E -B -u e36_isolated_models.py "$@"
