"""Detached delta statement; independent key and release pins required."""
import json
from distribution_manifest import (authenticated_statement, canonical, write_new,
    require, sha, DIGEST, SOURCE, DAEMON)

CLASSIFICATION = "V3_FULL_ENTERPRISE_LAB_DELTA"

def statement(source, daemon, baseline, target, archive, delta, target_statement):
    require(isinstance(source, str) and SOURCE.fullmatch(source), "invalid source")
    require(isinstance(daemon, str) and DAEMON.fullmatch(daemon), "invalid daemon")
    for value in (baseline, target, archive, delta, target_statement):
        require(isinstance(value, str) and DIGEST.fullmatch(value), "invalid digest")
    return dict(schema_version=1, classification=CLASSIFICATION, source_sha=source,
                producer_daemon_id=daemon, baseline_bom_sha256=baseline,
                target_bom_sha256=target, archive_sha256=archive, delta_sha256=delta,
                target_statement_sha256=target_statement, platform="linux/amd64",
                production_authorized=False)

def create(path, *pins):
    raw = canonical(statement(*pins))
    write_new(path, raw)
    return sha(raw)

def verify(path, signature, public_key, expected_key_sha, *pins):
    raw, key_sha = authenticated_statement(path, signature, public_key, expected_key_sha)
    expected = statement(*pins)
    require(raw == canonical(expected), "delta statement identity or scope mismatch")
    return dict(classification=CLASSIFICATION, result="PASS", statement=expected,
                statement_sha256=sha(raw), public_key_sha256=key_sha,
                production_authorized=False)
