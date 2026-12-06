"""Read-only GAMMA projection for a deployment-owned historical enterprise LAB.

Only the original Run is accepted; no request-supplied filesystem paths,
credentials, target, action or publication callback. No model or Worker calls.
"""
from contextlib import closing
from pathlib import Path
import hashlib,hmac,re,sqlite3
from enterprise_clock import EnterpriseClock
from enterprise_context import Graph
from enterprise_proxy_archive import ROOTS
from enterprise_proxy_admission_journal import EnterpriseProxyHistoryReader
from enterprise_proxy_guarded_publication import GuardedEnterpriseProxyPublisher
from enterprise_proxy_verify_evidence import read_persisted_comparison
from authority_restore_guard_candidate import open_existing
from ai_invocation_ledger import InvocationLedger
from dual_model_advisory import strict_json
from lab_enterprise_component_proxies import digest,require,count


def deployment_catalog(root, *, source_sha, token, core_port=18110, twin_port=18111, evidence_port=18112):
    """Same verified original-Run reader for installed GAMMA and Chromium."""
    from lab_context import get,dynamic_context
    from core_read import read_run

    def read(kind,rid):
        core,ctx=dynamic_context(core_port,token,rid,twin_port,evidence_port,ROOTS[kind],include_signals=True)
        enriched=read_run(core_port,token,rid,include_ingestion_scenario=True)
        require({k:v for k,v in enriched["run"].items() if k!="scenario_id"}==core["run"]
                and {k:v for k,v in enriched.items() if k!="run"}=={k:v for k,v in core.items() if k!="run"},"Core scope")
        return enriched,ctx

    return EnterpriseProxyHistoryCatalog(root,source_sha=source_sha,token=token,read_context=read,
                read_graph=lambda:Graph(get(twin_port,"/api/twin/graph")))


class EnterpriseProxyHistoryCatalog:
    def __init__(self,root,*,source_sha,token,read_context,read_graph):
        require(type(source_sha) is str and re.fullmatch(r"[a-f0-9]{40}",source_sha)
                and type(token) is str and re.fullmatch(r"[a-f0-9]{64}",token)
                and callable(read_context) and callable(read_graph),"explicit deployment scope")
        self._root=Path(root)
        self._clock=EnterpriseClock.open_historical(self._root)
        self._sha=source_sha
        self._token=token
        self._read_context=read_context
        self._read_graph=read_graph

    def _file(self,path):
        require(path.is_file() and not path.is_symlink() and path.resolve()==path
                and path.stat().st_nlink==1,"existing private journal required")
        return path

    def snapshot(self,run_id):
        require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id),"original Run required")
        with closing(self._clock.connect()) as db:
            row=db.execute("SELECT review_id,target_id,payload,payload_hash FROM ai_enterprise_preaction_reviews WHERE run_id=?",(run_id,)).fetchone()
        require(row is not None,"historical review unavailable")
        review_id,target,raw,sha=row
        record=strict_json(raw)
        require(digest(record)==sha and record["review_id"]==review_id and record["run_id"]==run_id
                and re.fullmatch(r"[a-f0-9]{32}",target) and record["binding"]["target_id"]==target,"invalid ledger identity")
        kind=record["bundle"]["review"]["incident_type"]
        require(kind in ROOTS,"unknown proxy family")
        directory=self._root/target
        def read(rid):return self._read_context(kind,rid)
        def connect():return sqlite3.connect(self._file(directory/"admission.db").as_uri()+"?mode=ro",uri=True)
        with closing(connect()) as db:
            row=db.execute("SELECT admission_id FROM lab_admissions WHERE run_id=? AND review_id=? AND target_id=?",(run_id,review_id,target)).fetchone()
        require(row is not None,"historical admission unavailable")
        aid=row[0]
        key=hmac.new(bytes.fromhex(self._token),f"enterprise-proxy:{self._sha}:{target}".encode(),hashlib.sha256).hexdigest()
        graph=self._read_graph()
        require(type(graph) is Graph,"verified graph required")
        with closing(open_existing(self._file(directory/"authority.db"))) as authority, closing(open_existing(self._file(directory/"witness.db"))) as witness:
            guard=GuardedEnterpriseProxyPublisher(authority,witness,("synthetic-demo",ROOTS[kind],"COLLECTOR-enterprise-proxy"),key,0,graph)
            history=EnterpriseProxyHistoryReader(connect,clock=self._clock,review_id=review_id,run_id=run_id,read_context=read,publication_guard=guard)
            review=InvocationLedger.enterprise_preaction_snapshot(self._clock,read,run_id,review_id)
            admission=history.read(aid)
            action=history.read_fixture_action(aid)
            verified=history.read_fixture_verify(aid)
            comparison=read_persisted_comparison(history,aid,read)
            require(review["receipt_sha256"]==sha and comparison["original_run_id"]==run_id
                    and comparison["action_receipt_sha256"]==digest(action)
                    and comparison["verify_record_sha256"]==verified["receipt_sha256"],"inconsistent historical dossier")
            v=verified["record"]["verification"]
            require(v["component_verdict"]==comparison["component_verdict"],"inconsistent verdict")
            measures={k:{"observed_at":p["observed_at"],"successes":count(p),"total":len(p["samples"]),
                         "samples":p["samples"]} for k,p in v["measurements"].items()}
            result={"classification":"SYNTHETIC_GAMMA_ENTERPRISE_PROXY_HISTORY","run_id":run_id,
                    "comparison_run_id":comparison["comparison_run_id"],"incident_id":v["incident_id"],
                    "incident_type":kind,"target_id":target,"review_id":review_id,"admission_id":aid,
                    "diagnostic":{"state":review["assessment"]["state"],"root_cause":review["assessment"]["root_cause"],
                                  "invocations":review["assessment"]["invocations"]},
                    "admission":{"consumed_at":admission["consumed_at"],"sha256":admission["admission_sha256"]},
                    "intervention":{"action":action["binding"]["lab_action"]["action"],"status":action["status"],
                                    "completed_at":action["completed_at"],"sha256":digest(action)},
                    "verify":{"verdict":v["component_verdict"],"measurements":measures,"sha256":verified["receipt_sha256"]},
                    "original_evidence":comparison["original_evidence"],"comparison_evidence":comparison["comparison_evidence"],
                    "comparison_sha256":comparison["comparison_sha256"],"historical_only":True,
                    "inference_performed":False,"live_freshness_attested":False,"worker_action_verified":False,
                    "learn_eligible":False,"causality_established":False,"action_authorized":False,
                    "production_authorized":False,"operational_decision":"DENY"}
            return {**result,"dossier_sha256":digest(result)}


    def comparison(self, run_ids):
        """Bounded read-only aggregation of guarded original dossiers."""
        require(type(run_ids) is list and 1 <= len(run_ids) <= 6
                and all(type(r) is str and re.fullmatch(r"RUN-[A-F0-9]{16}", r) for r in run_ids)
                and len(set(run_ids)) == len(run_ids), "distinct original Runs required")
        rows = []
        for rid in run_ids:
            d = self.snapshot(rid)
            require(d["historical_only"] is True and d["production_authorized"] is False
                    and d["action_authorized"] is False and d["operational_decision"] == "DENY",
                    "historical scope required")
            # Reuse the guarded context adapter; this is a current LAB topology
            # read, not a historically measured business outage.
            core, ctx = self.original_context(rid)
            require(core["run"]["incident_id"] == d["incident_id"]
                    and ctx["root"] == ROOTS[d["incident_type"]]
                    and self.snapshot(rid)["dossier_sha256"] == d["dossier_sha256"],
                    "comparison context changed")
            affected = ctx["affected"]
            require(type(affected) is list and 1 <= len(affected) <= 10000
                    and all(type(n) is dict and set(n) == {"node_id", "depth"}
                            and type(n["node_id"]) is str
                            and re.fullmatch(r"NODE-CI-[A-Z0-9-]{1,80}", n["node_id"])
                            and type(n["depth"]) is int and 0 <= n["depth"] <= 10000
                            for n in affected)
                    and len({n["node_id"] for n in affected}) == len(affected)
                    and [n["node_id"] for n in affected if n["depth"] == 0] == [ctx["root"]],
                    "invalid potential impact inventory")
            depths = {}
            for n in affected:
                depths[n["depth"]] = depths.get(n["depth"], 0) + 1
            topology = {"classification": "SYNTHETIC_LAB_POTENTIAL_IMPACT",
                        "root": ctx["root"], "node_count_including_root": len(affected),
                        "depth_counts": [{"depth": k, "count": depths[k]} for k in sorted(depths)],
                        "impact_snapshot_sha256": digest(sorted(affected, key=lambda n: n["node_id"])),
                        "historical_topology_attested": False,
                        "measured_business_impact": False,
                        "causality_established": False}
            # The enterprise graph uses typed reverse dependencies, distinct
            # from the generic Twin impact traversal. Exposures are current
            # synthetic reference context, never evidence of business outage.
            graph = self._read_graph()
            require(type(graph) is Graph, "verified enterprise graph required")
            exposure = graph.scope(ctx["root"])
            from enterprise_context import digest as graph_digest
            groups = {k: [{"node_id": n, "type": graph.nodes[n]["type"],
                           "name": graph.nodes[n]["name"], "site": graph.nodes[n]["site"]}
                          for n in sorted(ids)] for k, ids in sorted(exposure.items())}
            business_context = {
                "classification": "SYNTHETIC_ENTERPRISE_POTENTIAL_EXPOSURE",
                "root": ctx["root"], "groups": groups,
                "topology_sha256": graph_digest({"nodes": sorted(graph.nodes.values(), key=lambda n: n["node_id"]),
                                                  "edges": sorted(graph.edges)}),
                "historical_topology_attested": False,
                "observed_outage_established": False,
                "causality_established": False,
                "production_authorized": False,
                "operational_decision": "DENY"}
            phases = {}
            for phase in ("baseline", "incident", "after"):
                m = d["verify"]["measurements"][phase]
                successes, total = m["successes"], m["total"]
                require(type(successes) is int and type(total) is int
                        and 0 <= successes <= total and total > 0, "invalid probe inventory")
                phases[phase] = {"successes": successes, "total": total,
                                 "success_percent": round(100 * successes / total, 2)}
            verdict = d["verify"]["verdict"]
            require(verdict in ("RECOVERED", "NOT_RECOVERED"), "unknown outcome")
            rows.append({"run_id": rid, "incident_id": d["incident_id"],
                         "incident_type": d["incident_type"], "verdict": verdict,
                         "phases": phases, "dossier_sha256": d["dossier_sha256"],
                         "persistence": {"classification": "GUARDED_HISTORICAL_RECEIPTS",
                                         "original_run_id": rid,
                                         "comparison_run_id": d["comparison_run_id"],
                                         "receipt_sha256": {"admission": d["admission"]["sha256"],
                                                            "intervention": d["intervention"]["sha256"],
                                                            "verify": d["verify"]["sha256"],
                                                            "comparison": d["comparison_sha256"],
                                                            "dossier": d["dossier_sha256"]},
                                         "historical_only": True, "live_sql_attested": False,
                                         "service_restart_attested": False, "production_authorized": False},
                         "potential_impact": topology,
                         "business_context": business_context,
                         "diagnostic": {"state": d["diagnostic"]["state"],
                                        "root_cause": d["diagnostic"]["root_cause"],
                                        "invocations": [{**{k: i[k] for k in ("role", "model", "status", "latency_ms", "total_tokens")},
                                                          **{k: i.get(k) for k in ("prompt_tokens", "completion_tokens", "request_count", "retry_count", "request_bytes", "prompt_version", "usage_source", "ttft_ms", "provider_identity_attested")}}
                                                        for i in d["diagnostic"]["invocations"]]},
                         "intervention": {"status": d["intervention"]["status"],
                                          "sha256": d["intervention"]["sha256"]},
                         "evidence_counts": {"original": len(d["original_evidence"]),
                                             "comparison": len(d["comparison_evidence"])},
                         "learn_eligible": d["learn_eligible"],
                         "worker_action_verified": d["worker_action_verified"],
                         "inference_performed": d["inference_performed"],
                         "operational_decision": "DENY"})
        return {"classification": "SYNTHETIC_GAMMA_HISTORICAL_COMPARISON",
                "historical_only": True, "live_runtime_bound": False,
                "production_authorized": False, "operational_decision": "DENY",
                "episode_count": len(rows),
                "recovered_count": sum(r["verdict"] == "RECOVERED" for r in rows),
                "not_recovered_count": sum(r["verdict"] == "NOT_RECOVERED" for r in rows),
                "rows": rows}


    def original_context(self,run_id):
        """Narrow read adapter for the existing incident selection route.

        The generic graph validator must not be weakened for proxy events.
        Only a complete, guarded original dossier can supply this context.
        Return None only for a Run absent from the proxy ledger, never on a
        corrupt or incomplete record.
        """
        require(type(run_id) is str and re.fullmatch(r"RUN-[A-F0-9]{16}",run_id),"original Run required")
        with closing(self._clock.connect()) as db:
            row=db.execute("SELECT review_id FROM ai_enterprise_preaction_reviews WHERE run_id=?",(run_id,)).fetchone()
        if row is None:return None
        dossier=self.snapshot(run_id)
        core,ctx=self._read_context(dossier["incident_type"],run_id)
        require(core["run"]["run_id"]==ctx["run_id"]==run_id
                and core["run"]["incident_id"]==dossier["incident_id"]
                and core["run"]["mode"]=="DEMO" and core["production_authorized"] is False
                and ctx["root"]==ROOTS[dossier["incident_type"]]
                and ctx["classification"]=="SYNTHETIC_LAB_CONTEXT"
                and ctx["policy"]=="DENY" and ctx["production_authorized"] is False
                and ctx["tenant_acl_qualified"] is False and ctx["rca"]=="UNKNOWN"
                and len(ctx["evidence"])==4
                and {(e["evidence_id"],e["payload_hash"]) for e in ctx["evidence"]}==
                    {(e["evidence_id"],e["payload_hash"]) for e in dossier["original_evidence"]},
                "historical context mismatch")
        require(self.snapshot(run_id)==dossier,"historical dossier changed during context read")
        from copy import deepcopy
        details=deepcopy(ctx)
        details.pop("verified_signals",None)
        return deepcopy(core),details
