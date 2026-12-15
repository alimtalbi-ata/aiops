"""Read-only comparison of two complete LAB BOMs; never creates or signs a BOM.

The caller must independently verify both envelopes and content stores. A matching
descriptor proves identity, not source provenance or runtime compatibility.
"""
import argparse
import json
from pathlib import Path
import re
from oci_transport import read_bom, digest, require, FULL_ENTERPRISE_PROFILE


BASELINE_BOM = "sha256:07f7a914e1bb41b27e3b2c16943442051843580b621a5ab678dc199b5d2f8369"


def audit(old_raw, new_raw, *, old_sha, new_sha, expected_source):
    require(old_sha == BASELINE_BOM, "foreign baseline BOM")
    require(digest(old_raw) == old_sha and digest(new_raw) == new_sha,
            "BOM digest mismatch")
    old, new = read_bom(old_raw), read_bom(new_raw)
    require(old["classification"] == new["classification"] == FULL_ENTERPRISE_PROFILE,
            "full Enterprise profile required")
    require(old["source_sha"] == "b35854e1bca2193b76a65e4ad06cbcb92ab09750",
            "foreign baseline source")
    require(re.fullmatch(r"[a-f0-9]{40}", expected_source) is not None
            and new["source_sha"] == expected_source != old["source_sha"],
            "foreign successor source")
    keys = {"schema_version","classification","source_sha","production_authorized","images"}
    require(set(old) == set(new) == keys, "unexpected BOM fields")
    changed = sorted(k for k in old["images"] if old["images"][k] != new["images"][k])
    require(changed == ["gamma"], "delta is not GAMMA-only")
    a,b = old["images"]["gamma"],new["images"]["gamma"]
    require(a["manifest_digest"] != b["manifest_digest"]
            and a["config_digest"] != b["config_digest"], "GAMMA content unchanged")
    return dict(schema="aiops.oci.gamma-delta-audit.v1", result="DESCRIPTORS_MATCH",
                baseline_source=old["source_sha"], successor_source=new["source_sha"],
                baseline_bom=old_sha, successor_bom=new_sha, unchanged_roles=sorted(
                    set(old["images"])-{"gamma"}), changed_roles=changed,
                baseline_gamma=a["manifest_digest"], successor_gamma=b["manifest_digest"],
                envelopes_verified_by_this_tool=False, content_verified_by_this_tool=False,
                source_provenance_verified=False, runtime_qualified=False,
                distribution_authorized=False, production_authorized=False, enterprise_l4="HOLD")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("successor",type=Path)
    p.add_argument("--baseline-bom-sha",required=True)
    p.add_argument("--successor-bom-sha",required=True)
    p.add_argument("--successor-source",required=True)
    a=p.parse_args()
    require(all(x.is_file() and not x.is_symlink() and x.stat().st_size<=1024**2
                for x in (a.baseline,a.successor)), "unsafe BOM input")
    print(json.dumps(audit(a.baseline.read_bytes(),a.successor.read_bytes(),
                          old_sha=a.baseline_bom_sha,new_sha=a.successor_bom_sha,
                          expected_source=a.successor_source),sort_keys=True))
