"""Partitioned synthetic observation benchmark using existing Graph and correlation.

Partition identifiers are local benchmark namespaces, NOT tenant ACLs.
No real outages, incident creation, inference, persistence or action authorization.
"""
from collections import Counter
import math
import re
import time
from enterprise_context import digest
from enterprise_observation_correlation import correlate_observations,modeled_review_context
from enterprise_legacy_observation_review import review_legacy,STATES as LEGACY_STATES

PROFILES={"ENTERPRISE":10,"LARGE":50,"GLOBAL":200}
STATES=("UNCORROBORATED_ALERT","BELOW_REVIEW_THRESHOLD","CONFLICTING_SAMPLES","NO_CURRENT_SAMPLE","WITHIN_REVIEW_RANGE")
MAX_PARTITIONS=max(PROFILES.values())

def require(ok,message):
    if not ok:raise ValueError(message)

def measure(partitions,*,through_tick,lookback_ticks=4,allow_legacy_unsupported=False):
    """Stream bounded partitions; only keep scoped summary rows, not merged graph."""
    require(type(allow_legacy_unsupported) is bool,"invalid unsupported policy")
    from enterprise_scenarios import CATALOG,root_of
    from enterprise_observation_correlation import METRICS,OBSERVATION_ROOTS
    known_unsupported={(root_of(row),row[6]) for row in CATALOG if row[6] not in METRICS or root_of(row) not in OBSERVATION_ROOTS}
    unsupported_counts=Counter()
    legacy_counts=Counter({k:0 for k in LEGACY_STATES})
    legacy_totals=Counter()
    legacy_hashes=[]
    started=time.perf_counter_ns()
    totals=Counter()
    counts=Counter({k:0 for k in STATES})
    scoped_refs=set()
    summaries=[]
    seen=set()
    durations=[]
    for partition,graph,rows in partitions:
        require(isinstance(partition,str) and re.fullmatch(r"PART-[0-9]{4}",partition)
                and partition not in seen and len(seen)<MAX_PARTITIONS,"invalid partition identity or count")
        seen.add(partition)
        before=time.perf_counter_ns()
        projection=correlate_observations(rows,graph,through_tick=through_tick,lookback_ticks=lookback_ticks)
        _,candidates,aliases=modeled_review_context(projection)
        review=projection["detection_review"]
        require(projection["production_authorized"] is False and projection["action_authorized"] is False
            and projection["incidents_created"] is False and projection["operational_decision"]=="DENY"
            and review["root_cause"]=="UNKNOWN","unsafe projection")
        unsupported=projection["unsupported"]
        require(not unsupported or (allow_legacy_unsupported and all((u["resource"],u["metric"]) in known_unsupported for u in unsupported)),"unsupported projection")
        unsupported_counts.update(u["metric"] for u in unsupported)
        legacy=review_legacy(rows,graph,through_tick=through_tick,lookback_ticks=lookback_ticks)
        require(legacy["occurrences"]==len(unsupported),"legacy occurrence count mismatch")
        legacy_counts.update(legacy["counts"])
        legacy_totals.update(occurrences=legacy["occurrences"],unique=legacy["unique"],series=legacy["series"])
        legacy_hashes.append((partition,legacy["projection_sha256"]))
        refs={(partition,s["event_id"]) for s in projection["signals"]}
        require(len(refs)==projection["unique"] and not scoped_refs.intersection(refs),"ambiguous scoped observation")
        scoped_refs.update(refs)
        users={n for n,item in graph.nodes.items() if item["type"]=="user"}
        exposed=set();apps=set()
        for candidate in candidates.values():
            scope=graph.synthetic_exposure(candidate["resource"])["potential_exposure"]
            exposed.update(scope["users"]);apps.update(scope["applications"])
        require(exposed<=users,"foreign user exposure")
        totals.update(partitions=1,nodes=len(graph.nodes),edges=len(graph.edges),
            modeled_users=len(users),potentially_exposed_users=len(exposed),potentially_exposed_applications=len(apps),
            received=projection["received"],unique=projection["unique"],series=review["series_count"],
            ai_eligible_partitions=int(0<len(candidates)<=24 and len(aliases)<=64),
            ai_context_limited_partitions=int(len(candidates)>24 or len(aliases)>64))
        counts.update(review["counts"])
        summaries.append({"partition":partition,"projection_sha256":projection["projection_sha256"],
            "received":projection["received"],"unique":projection["unique"],
            "unsupported_observations":len(unsupported),
            "current_alerts":len(candidates),"potentially_exposed_users":len(exposed),
            "potentially_exposed_applications":len(apps)})
        durations.append((time.perf_counter_ns()-before)/1e6)
    require(bool(seen),"empty partition campaign")
    require(totals["unique"]==len(scoped_refs) and totals["series"]==sum(counts.values()),"aggregate count mismatch")
    elapsed=(time.perf_counter_ns()-started)/1e9
    ordered=sorted(durations)
    return {"classification":"SYNTHETIC_PARTITION_CAPACITY_BENCHMARK_V1",
        "totals":dict(totals),"review_counts":dict(counts),"duplicates":totals["received"]-totals["unique"],
        "unsupported_observations":sum(unsupported_counts.values()),"unsupported_by_metric":dict(unsupported_counts),
        "legacy_review":{"classification":"LEGACY_MODELED_METRIC_REVIEW_ONLY_V1",
            "totals":dict(legacy_totals),"counts":dict(legacy_counts),"scope_sha256":digest(sorted(legacy_hashes)),
            "subject_binding":"UNAVAILABLE","exposure":"UNKNOWN","canonical_ingestion_qualified":False,
            "observed_recovery_established":False,"inference_performed":False,"action_authorized":False},
        "partition_summary":sorted(summaries,key=lambda x:x["partition"]),
        "scope_sha256":digest(sorted(scoped_refs)),
        "performance":{"elapsed_seconds":elapsed,"observations_per_second":totals["received"]/max(elapsed,1e-9),
            "partition_p95_ms":ordered[math.ceil(.95*len(ordered))-1],"partition_max_ms":ordered[-1]},
        "partition_isolation":"BENCHMARK_NAMESPACE_ONLY","execution":"SEQUENTIAL_IN_PROCESS",
        "tenant_acl_qualified":False,"observed_outage_established":False,"causality_established":False,
        "inference_performed":False,"incidents_created":False,"action_authorized":False,
        "production_authorized":False,"operational_decision":"DENY"}
