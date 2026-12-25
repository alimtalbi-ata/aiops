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
    # Require the identity checker itself to be covered by the signed manifest.
    test -f storage_image_identity.py
    test ! -L storage_image_identity.py
    grep -Eq '^[0-9a-f]{64}  storage_image_identity\.py$' SHA256SUMS
    python3 storage_image_identity.py before
    docker load -i images.tar
    python3 storage_image_identity.py after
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
  play)
    verify_bundle >&2
    test ! -e .env && test ! -L .env
    for name in storage_play.py multivendor_catalog.py storage_image_identity.py compose.yml compose.mock.yml compose.observer.yml compose.offline.yml; do
      test -f "$name"
      test ! -L "$name"
      grep -Fqx "$(sha256sum "$name")" SHA256SUMS
    done
    python3 storage_image_identity.py after >&2
    shift
    python3 storage_play.py "$@"
    ;;
  archive)
    verify_bundle >&2
    test ! -e .env && test ! -L .env
    for name in storage_observed_archive.py storage_play_publication.py storage_play_binding.py; do
      test -f "$name"
      test ! -L "$name"
      grep -Fqx "$(sha256sum "$name")" SHA256SUMS
    done
    shift
    python3 storage_observed_archive.py "$@"
    ;;
  view)
    verify_bundle >&2
    test ! -e .env && test ! -L .env
    for name in serve_storage_catalog.py gamma_storage_catalog.py gamma-storage-catalog.html gamma-storage-view.json multivendor_catalog.py observed_source_timeline.html storage-playback.mjs array-model.mjs nas-model.mjs; do
      test -f "$name"
      test ! -L "$name"
      grep -Fqx "$(sha256sum "$name")" SHA256SUMS
    done
    shift
    # The signed viewer must not serve caller-selected, unverified assets.
    if [[ $# -eq 0 ]]; then
      exec python3 serve_storage_catalog.py
    elif [[ $# -eq 2 && "$1" == "--port" && "$2" =~ ^[0-9]{4,5}$ ]]; then
      exec python3 serve_storage_catalog.py --port "$2"
    else
      echo "Usage: bash addonctl.sh view [--port 18083] (no --directory override)" >&2
      exit 2
    fi
    ;;
  status) "${compose[@]}" ps ;;
  stop) "${compose[@]}" stop ;;
  remove) "${compose[@]}" down ;;
  *) echo "Usage: bash addonctl.sh {verify|install|play|archive|view|status|stop|remove}" >&2; exit 2 ;;
esac
