#!/usr/bin/env bash
# Read-only model location, no inference, pulls, removal or restart.
set -euo pipefail
labdocker() { docker --context rootless "$@"; }
pattern='^qwen(3\.5:9b|2\.5:(0\.5b|7b)-instruct)[[:space:]]'
if command -v ollama >/dev/null; then
  echo "Host Ollama"
  timeout 10 ollama list | grep -E "$pattern" || echo "No visible match"
fi
labdocker ps -a --format '{{.Names}} {{.Image}} {{.State}}' |
while read -r name image state; do
  case "${name,,} ${image,,}" in
    *ollama*|*llm-critic*|*llm-analyst*|*qwen*|*gamma*) ;;
    *) continue ;;
  esac
  printf '%s %s %s\n' "$name" "$image" "$state"
  labdocker inspect --format '{{range $key,$net := .NetworkSettings.Networks}}network={{$key}} aliases={{json $net.Aliases}} {{end}}{{range .Mounts}}mount={{.Name}}:{{.Destination}} {{end}}' "$name"
  if [[ "$state" == running && "$name $image" != *gamma* ]]; then
    timeout 10 docker --context rootless exec "$name" ollama list 2>/dev/null | grep -E "$pattern" || echo "No visible match"
  fi
done
labdocker volume ls --format '{{.Name}}' | grep -Ei 'qwen|ollama|llm' || true
