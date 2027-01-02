#!/usr/bin/env bash
set -euo pipefail
: "${INPUT:?Path to the generated watch inputs required}"
qa="$(cd "$(dirname "$0")" && pwd)"
export SHOP_LAB_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(20))')"
project="gamma65-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
compose=(docker compose -p "$project" -f "$qa/gamma_watch_shop.yml")
cleanup() { "${compose[@]}" down -v --remove-orphans --rmi local; }
trap cleanup EXIT
"${compose[@]}" up -d --build --wait --wait-timeout 160
"${compose[@]}" exec -T api python - <<'PY'
import time
import media_store as store
for attempt in range(45):
    try:
        if store.BUCKET not in [b["Name"] for b in store.client().list_buckets()["Buckets"]]:
            store.client().create_bucket(Bucket=store.BUCKET)
        store.put("products/1/image.png",store.png(1))
        assert store.read("products/1/image.png")[0]==store.png(1)
        break
    except Exception:
        if attempt==44: raise
        time.sleep(2)
PY
addr=$("${compose[@]}" port api 8000)
[[ $addr =~ ^127\.0\.0\.1:[0-9]+$ ]]
python3 -B "$qa/test_gamma_watch_novashop.py" "$INPUT" "${addr##*:}"
