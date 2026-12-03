"""Structural-only OCI manifest consistency; never a trusted registry attestation."""
import ipaddress
import json
import pathlib
import re
import sys
from product_preflight import validate

def read_unique(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=pairs)


def require_product_registry(image):
    # This gate only rejects explicitly local/nonportable references.
    # An enterprise private registry remains valid structurally; availability,
    # durability, registry trust and signatures require separate evidence.
    registry, sep, repository = image.partition("/")
    if not sep or not repository or ("." not in registry and ":" not in registry):
        raise ValueError("explicit product registry required")
    host, colon, port = registry.partition(":")
    if colon and (not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535):
        raise ValueError("invalid product registry port")
    host = host.rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("local LAB registry forbidden for product provenance")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        # Reject ambiguous numerical IPv4 representations as well.
        if not host or all(c in "0123456789." for c in host):
            raise ValueError("ambiguous product registry address")
    else:
        if addr.is_loopback or addr.is_unspecified or addr.is_link_local or addr.is_multicast:
            raise ValueError("local LAB registry forbidden for product provenance")


def verify(bom_path, provenance_path):
    bom = read_unique(bom_path)
    validate(bom)
    provenance = read_unique(provenance_path)
    if not isinstance(provenance, dict) or set(provenance) != {"images"}:
        raise ValueError("untrusted attestation fields forbidden; structural manifest only")
    records = provenance["images"]
    if not isinstance(records, dict) or set(records) != set(bom["services"]):
        raise ValueError("provenance service set mismatch")
    for service, entry in bom["services"].items():
        image = entry["image"]
        require_product_registry(image)
        record = records[service]
        if not isinstance(record, dict) or record.get("image") != image:
            raise ValueError("BOM provenance mismatch: " + service)
        if set(record) != {"image", "license", "source", "registry_receipt"}:
            raise ValueError("untrusted attestation fields forbidden in service record: " + service)
        if not re.search(r"@sha256:[a-f0-9]{64}$", image):
            raise ValueError("image digest missing: " + service)
        if any(not isinstance(record.get(k), str) or not record[k].strip()
               for k in ("license", "source", "registry_receipt")):
            raise ValueError("license/source/registry receipt missing: " + service)
    return True  # STRUCTURAL ONLY; never authorize a release

if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError("expected BOM and provenance paths")
        verify(*sys.argv[1:])
    except (ValueError, OSError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print("STATIC_FAIL:", exc, file=sys.stderr)
        sys.exit(2)
    print("STATIC_PASS structural consistency ONLY; registry and attestation NOT_VERIFIED")
