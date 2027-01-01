"""Feed the existing GAMMA browser checks from modeled LAB receipts, offline.

PYTHONPATH order matters: GAMMA with bridge first, Twin adapter second.
HTTP envelopes for Core are fixtures. The projection, correlation, evidence
and rule-based Copilot response are rebuilt by the actual project modules.
"""
import argparse
import json
from pathlib import Path

from check_enterprise_twin_cmdb import PROFILES, cmdb_graph, dc, expanded
from check_twin_cmdb_roundtrip import fixture
from enterprise_twin_wire import serialize_graph_for_twin
from gamma_demo_twin_bridge import run_demo_preview
from gamma_rag_score import cmdb_cases
from gamma_scenario_guides import GUIDES


def replay(archives):
    cases = {}
    evidence, incidents, profiles = set(), set(), set()
    for archive in archives:
        # Validate the whole archive before decorating input records with its IDs.
        cmdb_cases(archive)
        profile = PROFILES[archive["classification"]]
        if profile in profiles:
            raise ValueError("duplicate profile")
        profiles.add(profile)
        graph = cmdb_graph(profile is dc)
        for row in archive["scenarios"]:
            rid, iid, root = row["run_id"], row["incident_id"], row["asset_id"]
            ids = {ref["evidence_id"] for ref in row["evidence"]}
            if rid in cases or iid in incidents or evidence.intersection(ids):
                raise ValueError("reused Run, incident or Evidence between campaigns")
            evidence.update(ids)
            incidents.add(iid)
            pair = dict(run_id=rid, incident_id=iid)
            core = dict(classification="SYNTHETIC_CANONICAL_RUN", production_authorized=False,
                        run=dict(pair, mode="DEMO", status="CREATED"))
            context = dict(pair, classification="SYNTHETIC_LAB_CONTEXT", root=root,
                           production_authorized=False, tenant_acl_qualified=False,
                           policy="DENY", rca="UNKNOWN", evidence=row["evidence"],
                           affected=[dict(node_id=root, depth=0)], projection_sha256=row["projection_sha256"])
            records = profile.batch(row["scenario_id"], 1, archive["campaign_at"])
            result = run_demo_preview(core, context, [dict(item, **pair) for item in records], graph)
            if (result["correlation"]["unique"] != 4 or result["inference_performed"] is not False
                    or result["correlation"]["graph_sha256"] != result["enterprise_context"]["topology_sha256"]
                    or result["copilot"]["sources"] != row["evidence"]
                    or result["copilot"]["criticism"]["evidence_supported"] is not True):
                raise ValueError("inconsistent replay")
            cases[rid] = dict(
                scenario=row["scenario_id"],
                # Operator review only, never included in the Twin or Copilot inputs.
                review=dict(guide=GUIDES[row["scenario_id"]],
                            has_messages=profile is dc and row["scenario_id"] in dc.SCENARIO_MESSAGES),
                wire=serialize_graph_for_twin(graph, **pair, incident_roots=[root]),
                enterprise=result["enterprise_context"],
                dynamic=dict(binding="VERIFIED_DYNAMIC_LAB_NODE", production_authorized=False,
                             core=core, context=context, copilot=result["copilot"]),
            )
    if profiles != {dc, expanded} or len(cases) != 43 or len(evidence) != 172:
        raise ValueError("expected both full CMDB profiles")
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, nargs=2)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archives = ([json.loads(p.read_bytes()) for p in args.archives] if args.archives
                else [fixture(dc), fixture(expanded)])
    result = replay(archives)
    with args.output.open("x") as handle:
        json.dump(result, handle, allow_nan=False)
    print("GAMMA_CMDB_BRIDGE_PASS", "archive" if args.archives else "fixture",
          len(result), "runs, 172 Evidence, UNKNOWN, DENY")
