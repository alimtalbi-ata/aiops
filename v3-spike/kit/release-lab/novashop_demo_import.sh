#!/usr/bin/env bash
# LAB only: consume freshly authenticated layout on a disposable receiver.
set -euo pipefail
root="${1:?Prepared authenticated OCI root required}"
proof="${2:?New proof directory required}"
mkdir "$proof"
cp "$root/receipt.json" "$proof/layout-receipt.json"
python3 - "$root/receipt.json" <<'PY' > "$proof/inventory.tsv"
import json,re,sys

roles = set("nova-api nova-blackbox nova-grafana nova-nginx nova-postgres nova-prometheus nova-redis nova-s3".split())
images = json.load(open(sys.argv[1]))["images"]
if not isinstance(images, list) or len(images) != len(roles):
    raise SystemExit("Rejected incomplete NovaShop image inventory")
seen = set()
inventory = []
for image in images:
    role = image["role"]
    original = image["manifest_digest"]
    native = image["native_manifest_digest"]
    tag = image["candidate_local_tag"]
    if (role not in roles or role in seen
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", original)
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", native)
            or tag != "aiops-demo-lab/" + role + ":" + original[7:]):
        raise SystemExit("Rejected NovaShop inventory identity")
    seen.add(role)
    inventory.append((role, original, native, tag))
# Emit no rows until the entire inventory is validated, before Docker mutation.
for row in inventory:
    print(*row, sep="\t")
PY
while IFS=$'\t' read -r role original digest tag; do
  [[ "$tag" =~ ^aiops-demo-lab/nova-(api|blackbox|grafana|nginx|postgres|prometheus|redis|s3):[a-f0-9]{64}$ ]] || { echo "Rejected candidate tag for role $role" >&2; exit 1; }
  [[ "$tag" == "aiops-demo-lab/$role:"* ]] || { echo "Role/tag mismatch: $role" >&2; exit 1; }
  if docker image inspect "$tag" >/dev/null 2>&1; then exit 1; fi
  test "sha256:$(sha256sum "$root/original-manifests/$role.json" | cut -d' ' -f1)" = "$original"
  cp "$root/original-manifests/$role.json" "$proof/$role.original.json"
  skopeo inspect --raw "oci:$root/oci:$role" > "$proof/$role.manifest"
  test "sha256:$(sha256sum "$proof/$role.manifest" | cut -d' ' -f1)" = "$digest"
  python3 - "$proof/$role.original.json" "$proof/$role.manifest" <<'PY'
import json,sys
a,b=[json.load(open(p)) for p in sys.argv[1:]]
assert b["mediaType"]=="application/vnd.oci.image.manifest.v1+json"
assert (a["config"]["digest"],a["config"]["size"])==(b["config"]["digest"],b["config"]["size"])
assert [(x["digest"],x["size"]) for x in a["layers"]]==[(x["digest"],x["size"]) for x in b["layers"]]
PY
  skopeo inspect --config "oci:$root/oci:$role" > "$proof/$role.config.json"
  daemon_args=()
  if [[ -n "${DOCKER_HOST:-}" ]]; then
    daemon_args+=(--dest-daemon-host "$DOCKER_HOST")
  fi
  skopeo copy "${daemon_args[@]}" "oci:$root/oci:$role" "docker-daemon:$tag"
  docker image inspect "$tag" > "$proof/$role.engine.json"
  python3 - "$proof/$role.config.json" "$proof/$role.engine.json" <<'PY'
import json,sys
expected=json.load(open(sys.argv[1]))
actual=json.load(open(sys.argv[2]))[0]
assert actual["RootFS"]["Layers"]==expected["rootfs"]["diff_ids"]
assert (actual["Os"],actual["Architecture"])==("linux","amd64")
for key in ("User","Entrypoint","Cmd","Env","WorkingDir"):
    a=actual["Config"].get(key)
    b=expected["config"].get(key)
    # Docker inspect renders omitted OCI string defaults as empty strings.
    if key in ("User","WorkingDir"):
        a="" if a is None else a
        b="" if b is None else b
    assert a==b,key
PY
done < "$proof/inventory.tsv"
printf '%s\n' 'NOVASHOP_NATIVE_ROUNDTRIP_8_PASS; runtime not executed; production not authorized' > "$proof/result.txt"

