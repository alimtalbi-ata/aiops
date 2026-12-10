#!/usr/bin/env bash
# Prepare the exact retained E17 kit, without Docker or network access.
set -euo pipefail
umask 077
if [[ $# != 2 ]]; then
  printf 'Usage: bash %s ZIP_DIRECTORY NEW_RECEIVER_DIRECTORY\n' "$0" >&2
  exit 2
fi
if [[ "$(id -u)" == 0 ]]; then
  echo 'Use a non-root LAB account.' >&2
  exit 2
fi
kit="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo="$(cd -- "$kit/../../.." && pwd -P)"
delivery="$kit/delivery/e17-ab91c2c9"
pins="$repo/.github/lab-pins/e17-named-ab91c2c9.json"
archives="$(cd -- "$1" && pwd -P)"
parent="$(cd -- "$(dirname -- "$2")" && pwd -P)"
name="$(basename -- "$2")"
if [[ "$name" == . || "$name" == .. || "$name" == / ]]; then
  exit 2
fi
stage="$parent/$name"
command -v python3 >/dev/null
command -v openssl >/dev/null
if [[ -e "$stage" || -L "$stage" ]]; then
  echo 'Receiver directory must not exist.' >&2
  exit 2
fi
# Fail before hashing the large OCI archive if the signed support is invalid.
python3 "$kit/check_named_e17_signed_support.py" "$pins" \
  "$archives/v3-full-enterprise-release-signed-producer.zip"
mkdir -m 700 -- "$stage"
# Stage already verifies both original ZIPs; do not hash them twice.
python3 "$kit/full_enterprise_receiver_stage.py" "$pins" \
  "$delivery/run.json" "$delivery/artifacts.json" "$archives" "$stage" \
  --named-e17 --retained
printf 'Receiver prepared: %s\nNo OCI restoration or application startup performed.\n' "$stage"
