"""Reuse the historical LAB pins by default; V2 is an explicit base-only profile."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from full_enterprise_producer_pins import NAMED_SOURCE, RETAINED_NAMED_PINS_SHA256, read_json, require
from runtime_payload import read_regular
from verify_gamma_status_v2_transport import IDENTITY, PINS_SHA256

def base_identity(historical_path, *, v2_pins=None):
    if v2_pins is None:
        p=read_json(historical_path)
        raw=json.dumps(p,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()
        require(hashlib.sha256(raw).hexdigest()==RETAINED_NAMED_PINS_SHA256,"foreign historical pins")
        source=NAMED_SOURCE
    else:
        raw=read_regular(Path(v2_pins),65536)
        require(hashlib.sha256(raw).hexdigest()==PINS_SHA256,"foreign V2 pins")
        p=json.loads(raw)
        source,run,_=IDENTITY
        require(p["source_sha"]==p["producer_checkout_sha"]==source and p["producer_run"]==run,
                "foreign V2 source")
    return source, SimpleNamespace(key_sha=p["public_der_sha256"],producer_daemon=p["producer_daemon_id"],
                                    bom_sha=p["bom_sha256"],archive_sha=p["content_tar_sha256"])
