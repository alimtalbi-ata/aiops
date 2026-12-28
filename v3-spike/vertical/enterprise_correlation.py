"""Read-only bounded temporal/topological candidate projection, not incident publication."""
from datetime import datetime
from collections import defaultdict,deque
from enterprise_context import digest, normalize
from ingestion_demo import ingest

VERSION="E15_TEMPORAL_TOPOLOGY_PREVIEW_V1"
def timestamp(value):
    return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ")

def dependency_path(graph,start,end):
    # Edges point from dependent to dependency. Containment, membership and
    # shared user/app access alone do not establish technical dependency.
    edges=defaultdict(list)
    for a,b,r in graph.edges:
        if r in ("requires","depends_on","depends"):
            edges[a].append((b,a,b,r))
        elif r=="hosts":
            edges[b].append((a,a,b,r))
    pending=deque([(start,[])])
    seen={start}
    while pending:
        node,path=pending.popleft()
        if len(path)>=8: continue
        for other,a,b,r in sorted(edges[node]):
            if other in seen: continue
            step={"source_id":a,"target_id":b,"relation_type":r}
            new=path+[step]
            if other==end: return new
            seen.add(other)
            pending.append((other,new))
    return None

def compatible(a,b):
    # Explicitly disjoint app/group/user contexts must not be joined.
    return all(not(a.get(k) and b.get(k) and a[k]!=b[k]) for k in ("application_id","group_id","user_id"))

def preview(records,graph,window_seconds=120,*,allow_modeled_observation=False):
    if type(window_seconds) is not int or not 1<=window_seconds<=3600:
        raise ValueError("invalid bounded window")
    normalized=ingest(records,allow_modeled_observation=allow_modeled_observation)
    partitions=defaultdict(list)
    undated=[]
    for incident in normalized["incidents"]:
        root=incident["resource"]
        graph.scope(root)
        for event in incident["evidence"]:
            scope=event.get("enterprise")
            if scope is None:
                undated.append({"event_id":event["event_id"],"resource":root,"sha256":event["sha256"],
                                "state":"TIMESTAMP_UNAVAILABLE"})
                continue
            kind=event["source"].split(":",1)[0]
            if allow_modeled_observation is True:
                graph.validate_signal(root,normalize(scope,kind),allow_modeled_observation=True)
            else:
                graph.validate_signal(root,normalize(scope,kind))
            key=(root,*(scope.get(k,"") for k in ("asset_id","application_id","group_id","user_id")))
            partitions[key].append(event)
    groups=[]
    for key,events in sorted(partitions.items()):
        root,*ids=key
        scope={k:v for k,v in zip(("asset_id","application_id","group_id","user_id"),ids) if v}
        events.sort(key=lambda e:(e["enterprise"]["occurred_at"],e["event_id"]))
        chunks=[]
        for event in events:
            at=event["enterprise"]["occurred_at"]
            if not chunks or (timestamp(at)-timestamp(chunks[-1][0]["enterprise"]["occurred_at"])).total_seconds()>window_seconds:
                chunks.append([])
            chunks[-1].append(event)
        for chunk in chunks:
            refs=[{"event_id":e["event_id"],"sha256":e["sha256"],"source":e["source"],
                   "occurred_at":e["enterprise"]["occurred_at"]} for e in chunk]
            group={"resource":root,"scope":scope,"first_at":refs[0]["occurred_at"],"last_at":refs[-1]["occurred_at"],
                   "event_count":len(refs),"distinct_source_labels":len({e["source"] for e in refs}),
                   "independent_sources_verified":False,"signals":refs}
            groups.append({"candidate_group_id":"TC-"+digest([VERSION,window_seconds,group])[:24],**group})
    groups.sort(key=lambda g:(g["first_at"],g["resource"],g["candidate_group_id"]))
    candidates=[]
    for i,a in enumerate(groups):
        for b in groups[i+1:]:
            if a["resource"]==b["resource"] or not compatible(a["scope"],b["scope"]): continue
            gap=max(0,int((timestamp(b["first_at"])-timestamp(a["last_at"])).total_seconds()))
            if gap>window_seconds: continue
            for dependent,dependency in ((a,b),(b,a)):
                path=dependency_path(graph,dependent["resource"],dependency["resource"])
                if path:
                    candidates.append({"dependent_group_id":dependent["candidate_group_id"],"dependency_group_id":dependency["candidate_group_id"],
                                       "dependent_resource":dependent["resource"],"dependency_resource":dependency["resource"],
                                       "gap_seconds":gap,"path":path,"relationship":"TEMPORAL_DEPENDENCY_CANDIDATE_NOT_CAUSAL_PROOF"})
    candidates.sort(key=lambda c:(c["gap_seconds"],c["dependent_group_id"],c["dependency_group_id"]))
    result = {"classification":"SYNTHETIC_TEMPORAL_CORRELATION_PREVIEW","version":VERSION,
            "window_seconds":window_seconds,"tenant":"synthetic-demo",
            "graph_sha256":digest({"nodes":sorted(graph.nodes.values(),key=lambda n:n["node_id"]),"edges":sorted(graph.edges)}),
            "received":normalized["ingestion"]["received"],"unique":normalized["ingestion"]["unique"],
            "groups":groups,"undated":sorted(undated,key=lambda e:(e["resource"],e["event_id"])),
            "candidate_count":len(candidates),"candidates":candidates[:100],"candidates_truncated":len(candidates)>100,
            "causality_established":False,"incidents_created":False,"production_authorized":False,"operational_decision":"DENY"}

    reviews = sql_reviews(normalized["incidents"], graph, window_seconds)
    if reviews:
        result["sql_reviews"] = reviews
    return result


def sql_reviews(incidents, graph, window_seconds):
    """Review validated LAB logs in one preview. Never infer a LUN from app scope."""
    signals = []
    for incident in incidents:
        root = incident["resource"]
        for event in incident["evidence"]:
            scope = event.get("enterprise", {})
            if (not event["source"].startswith("log:") or scope.get("asset_id") != root
                    or "scenario" in scope):
                continue
            message = scope.get("message", "")
            if message not in {"SQL_TIMEOUT", "LOCK_WAIT_HIGH", "LOCK_WAIT_NORMAL",
                               "IO_WAIT_HIGH", "IO_WAIT_NORMAL"}:
                continue
            ref = {k: event[k] for k in ("event_id", "sha256", "source")}
            ref.update(resource=root, occurred_at=scope["occurred_at"], message=message)
            signals.append((timestamp(scope["occurred_at"]), root, scope, ref))

    signals.sort(key=lambda item: (item[0], item[3]["event_id"]))
    reviews = []
    for at, db, context, timeout in signals:
        if timeout["message"] != "SQL_TIMEOUT" or graph.nodes[db]["type"] != "database":
            continue
        evidence = [timeout]
        locks, io = set(), set()
        paths = {}
        for when, root, scope, ref in signals:
            if not 0 < (at - when).total_seconds() <= window_seconds or not compatible(context, scope):
                continue
            message = ref["message"]
            if root == db and message.startswith("LOCK_WAIT_"):
                locks.add(message)
            elif message.startswith("IO_WAIT_") and graph.nodes[root]["type"] == "storage":
                path = dependency_path(graph, db, root)
                if not path:
                    continue
                paths[root] = path
                io.add(message)
            else:
                continue
            evidence.append(ref)

        family, resource = "UNKNOWN", None
        check = "Compare database lock waits and I/O waits on mapped storage"
        if len(paths) == 1:
            if locks == {"LOCK_WAIT_HIGH"} and io == {"IO_WAIT_NORMAL"}:
                family, resource = "SQL_LOCK_CONTENTION", db
                check = "Inspect blocking sessions and transaction timestamps"
            elif locks == {"LOCK_WAIT_NORMAL"} and io == {"IO_WAIT_HIGH"}:
                family, resource = "STORAGE_IO_DELAY", next(iter(paths))
                check = "Verify database volume mapping and independent host and array observations"
        reviews.append({"timeout_id": timeout["event_id"], "family": family,
                        "candidate_resource": resource, "evidence": evidence,
                        "dependency_paths": paths, "next_check": check,
                        "causality_established": False, "operational_decision": "DENY",
                        "production_authorized": False})
    return reviews
