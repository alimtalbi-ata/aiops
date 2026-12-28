"""CI campaign on the actual 52-node Datacenter graph and observation engine."""
import argparse
import json
import os
from pathlib import Path
from enterprise_context import P,Graph
from enterprise_catalog_v2 import SCENARIOS as V2
from enterprise_datacenter_scenarios import LEGACY_SCENARIOS as DC
from enterprise_partition_capacity import PROFILES,measure
from test_enterprise_datacenter_scenarios import graph
from enterprise_observation_correlation import correlate_observations

def partition_rows(index):
    # Real catalogue values, no private scenario metadata in consumer input.
    rows=[]
    for n,row in enumerate(V2+list(DC)):
        asset,metric,unit,normal,alert=row[1],row[3],row[4],row[5],row[6]
        # Independent partitions deliberately share some identical local event IDs.
        # Rotate nominal, alert, conflicting and stale observations.
        mode=(n+index%4)%4
        def obs(t,v):
            return {"resource":P+asset,"metric":metric,"unit":unit,"tick":t,
                "occurred_at":"2026-01-01T09:%02d:00Z"%t,"value":v,
                "classification":"MODEL_GENERATED_OBSERVATION","production_authorized":False}
        sample=obs(3 if mode==3 else 4,normal if mode==0 else alert)
        rows.extend([sample,sample.copy()])
        if mode==2:rows.append(obs(4,normal))
    return rows

def partitions(count):
    base=graph(include_facilities=False,include_storage=False)
    raw={"nodes":list(base.nodes.values()),"edges":[{"source_id":a,"target_id":b,"relation_type":r} for a,b,r in base.edges]}
    for i in range(count):
        yield "PART-%04d"%i,Graph(raw),partition_rows(i)

def run(profile):
    count=PROFILES[profile]
    result=measure(partitions(count),through_tick=4)
    one=measure(partitions(4),through_tick=4)
    assert result["totals"]["partitions"]==count
    assert result["totals"]["nodes"]==52*count and result["totals"]["edges"]==90*count
    assert result["duplicates"]==24*count
    assert result["review_counts"]["CONFLICTING_SAMPLES"]==6*count
    assert result["review_counts"]["NO_CURRENT_SAMPLE"]==6*count
    assert result["review_counts"]["UNCORROBORATED_ALERT"]==6*count
    assert result["totals"]["received"]==54*count and result["totals"]["unique"]==30*count
    assert result["totals"]["series"]==24*count
    assert not result["inference_performed"] and not result["tenant_acl_qualified"]
    result.update(profile=profile,result="PASS",source_sha=os.environ.get("GITHUB_SHA"),
                  scenario_catalog_rows=24,metric_scope="V2_AND_DATACENTER_ONLY")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    reports=[run(profile) for profile in PROFILES]
    a.out.mkdir(parents=True,exist_ok=True)
    for report in reports:
        (a.out/(report["profile"].lower()+".json")).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
        print(json.dumps({k:v for k,v in report.items() if k!="partition_summary"},sort_keys=True))
