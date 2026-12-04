# Source only from an already guarded CI entrypoint.
# Separate branch; shared install identity is mandatory, never trust an arbitrary path.
v3_install_or_reuse() {
  if [[ "${V3_SHARED_BASE:-0}" != 1 ]]; then
    python3 v3-spike/kit/pocctl.py install
    return
  fi
  test "$GITHUB_REF_NAME" = v3-spike/po-shared-runtime-20261204
  test "$V3_SHARED_ROOT" = "$RUNNER_TEMP/v3-shared-proof"
  test -d "$V3_SHARED_ROOT" && test -O "$V3_SHARED_ROOT" && test ! -L "$V3_SHARED_ROOT"
  test "$(cat "$V3_SHARED_ROOT/source-sha")" = "$GITHUB_SHA"
  local project
  project="aiops-v3-poc-$(printf %s "$V3_ROOT" | sha256sum | cut -c1-12)"
  local base=(docker compose --project-name "$project" --env-file "$V3_ROOT/poc.env" -f v3-spike/kit/compose.poc-source.yml)
  for service in postgres core twin evidence policy; do
    local id
    id=$("${base[@]}" ps -q "$service")
    test "$id" = "$(cat "$V3_SHARED_ROOT/$service.id")"
    test "$(docker inspect -f '{{.State.Health.Status}}' "$id")" = healthy
  done
}
