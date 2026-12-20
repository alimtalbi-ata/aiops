#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
project=aiops-demo-lab
compose=(docker compose -p "$project" -f compose.yml -f compose.mock.yml -f compose.observer.yml -f compose.offline.yml)
verify_bundle() {
  local key="${DEMO_TRUSTED_PUBLIC_KEY:?Set DEMO_TRUSTED_PUBLIC_KEY to an independently trusted public key (CI may explicitly use the LAB key)}"
  openssl pkeyutl -verify -rawin -pubin -inkey "$key" -in SHA256SUMS -sigfile SHA256SUMS.sig
  sha256sum -c SHA256SUMS
}
case "${1:-}" in
  verify)
    verify_bundle
    ;;
  install)
    verify_bundle
    # Never overwrite an existing image tag with different content.
    while read -r expected tag; do
      [[ "$tag" == aiops-demo-lab/*:local ]] || exit 1
      actual=$(docker image inspect --format '{{.Id}}' "$tag" 2>/dev/null || true)
      [[ -z "$actual" || "$actual" == "$expected" ]] || { echo "Conflicting addon image: $tag" >&2; exit 1; }
    done < image-ids.txt
    docker load -i images.tar
    docker image inspect aiops-demo-lab/san-sim:local aiops-demo-lab/storage-mock-api:local aiops-demo-lab/storage-observer:local --format '{{.Id}} {{index .RepoTags 0}}' | diff - image-ids.txt
    umask 077
    mkdir -p .secrets
    chmod 0700 .secrets
    for name in sim_observer sim_controller mock_api_reader; do
      if [[ ! -e ".secrets/$name" ]]; then
        openssl rand -hex 32 > ".secrets/$name"
        chmod 0444 ".secrets/$name"
      fi
    done
    "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 75
    ;;
  status) "${compose[@]}" ps ;;
  stop) "${compose[@]}" stop ;;
  remove) "${compose[@]}" down ;;
  *) echo "Usage: bash addonctl.sh {verify|install|status|stop|remove}" >&2; exit 2 ;;
esac
