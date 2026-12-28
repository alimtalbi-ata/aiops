#!/usr/bin/env bash
# No deployment. Reuse the LAB network namespace and immutable local image.
set -euo pipefail
cd "$(dirname "$0")"
docker_lab() { docker --context rootless "$@"; }
target=aiops-e36-gamma-qualification
id=$(docker_lab inspect --format '{{.Id}}' "$target")
image=$(docker_lab inspect --format '{{.Image}}' "$id")
[[ "$image" == sha256:467ab2a2c1c6* ]] || { echo "Unexpected E36 image: $image"; exit 1; }
docker_lab network inspect aiops-e36-llm --format '{{range .Containers}}{{println .Name}}{{end}}' | grep -Fx aiops-e36-qwen35
docker_lab inspect --format '{{range $name,$net := .NetworkSettings.Networks}}{{println $name}}{{end}}' "$id" | grep -Fx aiops-e36-llm
echo "E35/Enterprise network members (no changes)"
docker_lab network inspect aiops-v3-llm-internal --format '{{range .Containers}}{{println .Name}}{{end}}' || true
test "$(docker_lab inspect --format '{{.State.Running}}' "$id")" = true
for service in "$target" v3-lab-enterprise-gamma-1; do
  echo "$service"
  docker_lab exec "$service" python -B -c 'import os
for key in ("DGX_LOCAL_PROFILE","DGX_FALLBACK_LAB","DGX_LAB"):
    print(key,os.getenv("AIOPS_V3_GAMMA_"+key,"UNSET"))' || echo PROFILE_UNVERIFIED
done
python3 -B - <<'PY'
from e36_isolated_models import inventory_dgx
inventory_dgx("HOST")
PY
docker_lab run --pull=never --rm --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --network "container:$id" \
  --mount "type=bind,src=$PWD,dst=/e36,readonly" \
  --workdir /e36 --entrypoint python "$image" -E -B -u e36_isolated_models.py "$@"
