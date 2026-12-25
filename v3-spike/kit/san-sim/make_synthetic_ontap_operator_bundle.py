"""Build one clearly synthetic, offline operator bundle for Chromium walkthrough."""
import json
from pathlib import Path
from make_synthetic_timeline_fixture import main as make_receipt

HERE = Path(__file__).resolve().parent


def main():
    make_receipt()
    receipt = json.loads((HERE / "ui_synthetic_source_only_receipt.json").read_text())
    # The fixture producer uses non-simulator external IDs. This standalone
    # walkthrough fixture must explicitly bind them to one synthetic sim Run.
    sim_run = "RUN-0123456789ABCDEF"
    for i, observation in enumerate(receipt["presentation"]["observations"], 1):
        observation["external_id"] = f"{sim_run}:ui-synthetic:{i}"
    symptoms = {
        "schema": "aiops.demo.ontap-path-symptoms.v1",
        "classification": "SYNTHETIC_SIMULATOR_TELEMETRY_ONLY",
        "sim_run_id": sim_run,
        "play_receipt_sha256": "0" * 64,
        "observations": [
            {"phase": phase, "active_paths": count, "expected_paths": 2,
             "redundancy_degraded": count == 1, "service_availability_verified": False}
            for phase, count in zip(("BASELINE", "DEGRADED", "RESTORED"), (2, 1, 2))
        ],
        **{key: False for key in (
            "business_impact_qualified", "root_cause_qualified",
            "remediation_executed", "enterprise_readback_qualified",
            "gamma_integration_qualified", "production_authorized")},
    }
    bundle = {"schema": "aiops.demo.ontap-operator-bundle.v1",
              "synthetic_ui_fixture": True, "receipt": receipt, "symptoms": symptoms}
    target = HERE / "ui_synthetic_ontap_operator_bundle.json"
    target.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
