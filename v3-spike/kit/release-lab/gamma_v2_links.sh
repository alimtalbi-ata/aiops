#!/usr/bin/env bash
set -euo pipefail
umask 077
kit="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
base="$HOME/aiops-deployment"
target="$base/gamma-v2/receiver"
unit=aiops-gamma-links.service
folder="$HOME/.config/systemd/user"
file="$folder/$unit"
case "${1:-}" in
  stop)
    systemctl --user disable --now "$unit"
    exit 0 ;;
  install)
    [[ "${2:-}" == --authorized-lab && "$kit" =~ ^/[a-zA-Z0-9_./-]+$ && "$target" =~ ^/[a-zA-Z0-9_./-]+$ ]]
    bash "$kit/aiops" upgrade-check "$base/enterprise-retained/receiver-qualified" v3-lab-enterprise "$target" --authorized-lab
    mkdir -p "$folder"
    if [[ -e "$file" || -L "$file" ]]; then
      [[ ! -L "$file" ]] && grep -qx '# Managed by gamma_v2_links.sh' "$file" || exit 1
    fi
    tmp=$(mktemp "$folder/.links.XXXXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    cat > "$tmp" <<EOF
# Managed by gamma_v2_links.sh
[Unit]
Description=AIOps LAB GAMMA local console links
After=docker.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 -B "$kit/gamma_v2_upgrade_links.py" "$target" --authorized-lab
Restart=on-failure
RestartSec=15
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=default.target
EOF
    mv -T "$tmp" "$file"
    systemctl --user daemon-reload
    systemctl --user enable "$unit"
    systemctl --user restart "$unit"
    for i in {1..60}; do
      if curl -q --noproxy '*' -fs --max-time 2 http://127.0.0.1:18083/api/health >/dev/null; then break; fi
      sleep 1
    done ;;
  check) ;;
  *) echo 'install --authorized-lab | check | stop'; exit 2 ;;
esac
failed=0
for route in 18080/enterprise/status 18081/ 18083/api/health 18084/-/ready 18085/-/ready 18086/ 18087/healthz/readiness; do
  url="http://127.0.0.1:$route"
  code=$(curl -q --noproxy '*' -s --max-time 8 -H 'Accept: text/html' -o /dev/null -w '%{http_code}' "$url" || true)
  echo "$url HTTP $code"
  [[ "$code" =~ ^[23][0-9][0-9]$ ]] || failed=1
done
if (( failed )); then
  journalctl --user -u "$unit" -n 8 --no-pager
  exit 1
fi
