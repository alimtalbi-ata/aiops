#!/usr/bin/env bash
# Disposable hosted runner only; not a customer installer.
set -euo pipefail
umask 077
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "$(id -u)" != 0
root=/tmp/aiops-v3-enterprise-lab
unit=aiops-v3-enterprise-lab.service
test ! -e "$root"
install -m 0700 -d "$root" "$root/docker-data" "$root/docker-client"
printf '{}\n' > "$root/daemon.json"
sudo loginctl enable-linger "$(id -un)"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_CONFIG DOCKER_TLS_VERIFY DOCKER_CERT_PATH
systemctl --user show-environment >/dev/null
test "$(systemctl --user show "$unit" -p LoadState --value)" = not-found
test ! -e "$XDG_RUNTIME_DIR/dockerd-rootless"
rootless=$(command -v dockerd-rootless.sh)
systemd-run --user --unit="$unit" --property=Type=simple --property=Delegate=yes \
  --property=TasksMax=infinity --property=Restart=no \
  --setenv="XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR" \
  --setenv="DBUS_SESSION_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS" \
  -- "$rootless" --config-file "$root/daemon.json" \
  --host "unix://$root/docker.sock" --data-root "$root/docker-data" \
  --exec-root "$root/exec" --pidfile "$root/dockerd.pid" --exec-opt native.cgroupdriver=systemd
# Keep the unit running on success. The caller owns its stop trap.
trap 'systemctl --user stop "$unit" >/dev/null 2>&1 || true' ERR
cli=(docker --config "$root/docker-client" --host "unix://$root/docker.sock")
for i in $(seq 1 60); do
  if test -S "$root/docker.sock" && "${cli[@]}" info >/dev/null 2>&1; then break; fi
  systemctl --user is-active --quiet "$unit"
  sleep 2
done
test -S "$root/docker.sock"
test "$(systemctl --user show "$unit" -p Delegate --value)" = yes
test "$(stat -c %u "$root/docker.sock")" = "$(id -u)"
test "$(stat -c %u "$root/docker-data")" = "$(id -u)"
chmod 0600 "$root/docker.sock"
chmod 0700 "$root/docker-data"
"${cli[@]}" info --format '{{json .SecurityOptions}}' | grep -q name=rootless
test "$("${cli[@]}" info --format '{{.DockerRootDir}}')" = "$root/docker-data"
test "$("${cli[@]}" info --format '{{.CgroupDriver}} {{.CgroupVersion}}')" = 'systemd 2'
printf '%s\n' 'ROOTLESS_SYSTEMD_CGROUP_V2_DELEGATED'
trap - ERR
