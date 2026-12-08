"""Read-only admission of signed Full Enterprise LAB support, not installation."""
import argparse
from importlib import import_module
from pathlib import Path

from distribution_manifest import FULL_ENTERPRISE_CLASSIFICATION, read_regular, sha, verify
from oci_transport import merge_full_enterprise, parse, require

files = import_module("assemble-console-addon").files
PROFILES = {
    "compose.n8n.yml": {"n8n": "n8n", "n8n-intake": "n8n-intake"},
    "compose.glpi.yml": {"db": "glpi-db", "glpi": "glpi"},
    "compose.mattermost.yml": {"db": "mattermost-db", "mattermost": "mattermost",
                               "callback": "mattermost-callback"},
}
SUPPORT = "console-distribution-manifest.json"
BOM = "full-enterprise-bom.json"


def validate(bundle, verifier, manifest, signature, key, key_sha, source, daemon):
    signed = verify(manifest, signature, key, key_sha, source, daemon,
                    classification=FULL_ENTERPRISE_CLASSIFICATION)
    pins = signed["statement"]
    before = files(bundle)

    def fetch(name):
        require(name in before, "missing support: " + name)
        raw = read_regular(bundle / name, 16 * 1024 * 1024)
        require(sha(raw) == "sha256:" + before[name], "support changed: " + name)
        return raw

    support_raw = fetch(SUPPORT)
    require(sha(support_raw) == pins["support_manifest_sha256"], "unsigned support manifest")
    require(sha(read_regular(verifier, 16 * 1024 * 1024)) == pins["support_verifier_sha256"],
            "foreign producer support assembler")
    support = parse(support_raw)
    require(support["classification"] == "V3_FULL_ENTERPRISE_BUNDLE_CONTENT"
            and support["source_sha"] == source and support["production_authorized"] is False
            and support["files"] == {k: v for k, v in before.items() if k != SUPPORT},
            "full support closure")
    raw = fetch(BOM)
    require(sha(raw) == pins["bom_sha256"], "foreign full BOM")
    full = parse(raw)
    require(full == merge_full_enterprise(fetch("enterprise-console-bom.json"),
                                          fetch("business-addon-bom.json"))
            and full["source_sha"] == source, "full BOM does not match components")
    for profile, binding in PROFILES.items():
        services = parse(fetch(profile))["services"]
        require(set(services) == set(binding), "wrong service set: " + profile)
        for service, role in binding.items():
            row = services[service]
            require(row["image"] == full["images"][role]["reference"]
                    and row["platform"] == "linux/amd64" and row["pull_policy"] == "never"
                    and "build" not in row and not row.get("privileged"),
                    "wrong service binding: " + role)
            require(all(isinstance(port, str) and port.startswith("127.0.0.1:")
                        for port in row.get("ports", [])), "non-loopback port: " + role)
    require(isinstance(parse(fetch("n8n-incident-to-run.json")), dict), "wrong n8n workflow format")
    require(files(bundle) == before, "support changed during validation")
    return {"result": "VERIFIED_FULL_ENTERPRISE_SUPPORT_ONLY",
            "source_sha": source, "bom_sha256": pins["bom_sha256"],
            "statement_sha256": signed["statement_sha256"],
            "images": len(full["images"]), "business_profiles": len(PROFILES),
            "archive_verified": False, "sbom_verified": False,
            "cold_install_qualified": False, "production_authorized": False}


if __name__ == "__main__":
    import json
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle", "verifier", "manifest", "signature", "key"):
        p.add_argument(name, type=Path)
    for name in ("key_sha", "source", "daemon"):
        p.add_argument(name)
    args = p.parse_args()
    print(json.dumps(validate(args.bundle, args.verifier, args.manifest, args.signature,
                              args.key, args.key_sha, args.source, args.daemon), sort_keys=True))
