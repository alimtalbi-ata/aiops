"""Build a synthetic, explicitly source-only receipt for offline Chromium UI checks.

This fixture never claims Enterprise HTTP readback; it is not an OCI receipt.
"""
import json
from pathlib import Path

from observed_source_presentation import project_observed_source_status


def main():
    readback = {
        "schema": "aiops.demo.enterprise-source-only-readback.v1",
        "tenant_id": "ui-synthetic",
        "core_run_id": "RUN-ABCDEF0123456789",
        "matched_count": 3,
        "write_attempts": 0,
        "source_packet_bytes_verified": True,
        "full_provenance_envelope_verified": False,
        "authenticated_server_readback_qualified": False,
        "gamma_readback_qualified": False,
        "production_authorized": False,
    }
    phases = ("BASELINE", "DEGRADED", "RESTORED")
    observations = [
        {"phase": phase, "external_id": f"ui-fixture-{i}",
         "source_sha256": str(i) * 64}
        for i, phase in enumerate(phases, 1)
    ]
    presentation = project_observed_source_status(readback, observations)
    output = {"synthetic_ui_fixture": True,
              "result": "SOURCE_BYTES_VERIFIED_ONLY",
              "matched_count": 3, "write_attempts": 0,
              "full_provenance_envelope_verified": False,
              "authenticated_server_readback_qualified": False,
              "gamma_readback_qualified": False,
              "production_authorized": False,
              "presentation": presentation}
    path = Path(__file__).with_name("ui_synthetic_source_only_receipt.json")
    path.write_text(json.dumps(output, indent=2, sort_keys=True), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
