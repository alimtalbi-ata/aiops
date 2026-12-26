"""Fail-closed, read-only presentation projection for Demo observed Evidence.

This is a portable data contract for a future GAMMA consumer, NOT a Core
incident admission, diagnostic inference, or proof of GAMMA integration.
"""
import re

_HEX = re.compile(r"^[0-9a-f]{64}$")
_RUN = re.compile(r"^RUN-[A-F0-9]{16}$")


def project_observed_source_status(readback, observations):
    if type(readback) is not dict or type(observations) not in (list, tuple):
        raise ValueError("explicit readback and original observations required")
    if (readback.get("schema") != "aiops.demo.enterprise-source-only-readback.v1"
            or readback.get("source_packet_bytes_verified") is not True
            or type(readback.get("matched_count")) is not int
            or readback["matched_count"] != 3
            or type(readback.get("write_attempts")) is not int
            or readback["write_attempts"] != 0
            or any(readback.get(flag) is not False for flag in (
                "full_provenance_envelope_verified",
                "authenticated_server_readback_qualified",
                "gamma_readback_qualified", "production_authorized"))
            or not isinstance(readback.get("tenant_id"), str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
                                readback["tenant_id"])
            or not isinstance(readback.get("core_run_id"), str)
            or not _RUN.fullmatch(readback["core_run_id"])):
        raise ValueError("unqualified or ambiguous source-only readback")
    if len(observations) != 3:
        raise ValueError("exactly three original observations required")
    projected = []
    for expected_phase, item in zip(("BASELINE", "DEGRADED", "RESTORED"), observations):
        if (type(item) is not dict or item.get("phase") != expected_phase
                or type(item.get("external_id")) is not str
                or not item["external_id"] or len(item["external_id"]) > 256
                or type(item.get("source_sha256")) is not str
                or not _HEX.fullmatch(item["source_sha256"])):
            raise ValueError("invalid original observation identity")
        projected.append({"phase": expected_phase,
                          "external_id": item["external_id"],
                          "source_sha256": item["source_sha256"],
                          "verification": "SOURCE_BYTES_VERIFIED_ONLY"})
    if len({item["external_id"] for item in projected}) != 3:
        raise ValueError("duplicate observation identities")
    return {"schema": "aiops.demo.observed-source-presentation.v1",
            "tenant_id": readback["tenant_id"],
            "core_run_id": readback["core_run_id"],
            "observations": projected,
            "source_packet_bytes_verified": True,
            "full_provenance_envelope_verified": False,
            "authenticated_server_readback_qualified": False,
            "gamma_readback_qualified": False,
            "canonical_incident_admitted": False,
            "diagnostic_ai_qualified": False,
            "action_executed": False,
            "production_authorized": False}
