"""Read-only, versioned Demo storage catalog; no Enterprise imports or writes.

Scenario families are transcribed from san-sim/README.md (blob
e67515adb6d0f4dfa9317d919e9ac17eb69b4018). Model-only metadata,
not proof of physical I/O or qualified Enterprise/GAMMA integration.
"""
import json

BLOCK = ("powermax", "powerstore", "flasharray", "ontap")
NAS = ("ontap-nas", "flashblade", "powerscale")
BLOCK_FAULTS = ("capacity", "path-loss", "replication-link",
                "replication-lag", "snapshot-failure", "snapshot-copy-lag")
NAS_FAULTS = ("nfs-unavailable", "smb-unavailable", "quota-saturated",
              "snapshot-failure", "replication-link", "replication-lag")
SAN = ("brocade-fos", "cisco-mds", "iscsi")
SOURCE_BLOB = "e67515adb6d0f4dfa9317d919e9ac17eb69b4018"

def simulator_scenario(family, fault):
    """Preserve the public catalog ID while targeting the existing engine key."""
    if family == "nas" and fault == "quota-saturated":
        return "quota-exhaustion"
    return fault


def catalog():
    scenarios = []
    for family, profiles, faults in (("block", BLOCK, BLOCK_FAULTS),
                                      ("nas", NAS, NAS_FAULTS)):
        for profile in profiles:
            for fault in faults:
                scenarios.append({
                    "id": f"storage.{family}.{profile}.{fault}",
                    "family": family, "profile": profile, "scenario": fault,
                    "simulator_scenario": simulator_scenario(family, fault),
                    "simulation_level": "LOGICAL_MODEL",
                    "real_io_qualified": False,
                    "enterprise_evidence_qualified": False,
                    "enterprise_verify_qualified": False,
                    "gamma_readback_qualified": False,
                })
    if len(scenarios) != 42 or len({x["id"] for x in scenarios}) != 42:
        raise ValueError("storage catalog coverage mismatch")
    return {
        "schema": "aiops.demo.storage-catalog.v1",
        "classification": "MODEL_GENERATED",
        "source_blob_sha": SOURCE_BLOB,
        "production_authorized": False,
        "enterprise_dependency": False,
        "san_profiles": list(SAN),
        "san_scenarios_qualified": False,
        "scenarios": scenarios,
    }

if __name__ == "__main__":
    print(json.dumps(catalog(), sort_keys=True))
