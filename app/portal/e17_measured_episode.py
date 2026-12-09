"""Own a measured E17 episode from fault injection to private operator app.

No listener, automatic grant, browser token, or new execution engine.
The caller owns the dedicated disposable LAB lifetime and supplies only
server-side adapters. Leaving the context closes the physical target.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import threading
import time
from fastapi import FastAPI
from lab_context import dynamic_context
from portal.e17_owned_ingestion import publish_owned
from portal.e17_named_owner import compose_episode, NamedEpisode
from portal.e17_named_operator_app import compose_operator_app


@dataclass(frozen=True)
class MeasuredEpisode:
    episode: NamedEpisode
    operator_app: FastAPI
    target: object
    rows: tuple
    evidence: tuple
    metric: object
    event: object


@contextmanager
def prepare_measured_episode(*, fixture, clock, tenant, token, core_port,
                             twin_port, evidence_port, policy_port, post):
    if (not callable(post) or any(type(p) is not int or not 1024<=p<=65535
            or p in (7770,7777,7790)
            for p in (core_port,twin_port,evidence_port,policy_port))):
        raise ValueError("fixed private LAB adapters required")
    _,metric,event=fixture["measured_signal_factory"]()
    resource=fixture["CONFIGS"][0][0]
    measure=fixture["measure"]

    def read_context(rid):
        return dynamic_context(core_port,token,rid,twin_port,evidence_port,resource,
                               include_signals=True,multiasset=True)

    with fixture["LabRecoveryTarget"]() as target:
        thread=threading.Thread(target=target.serve_forever,daemon=True)
        thread.start()
        try:
            baseline=metric("baseline",measure(target))
            time.sleep(1.1)
            target.inject_fault()
            fault=event("fault","Controlled lab response delay applied")
            incident=metric("incident",measure(target))
            if len(target.records)!=10 or any(r["status"]!=200 for r in target.records):
                raise ValueError("unverified measured HTTP window")
            observed=event("http-log","Lab HTTP log: 10 requests completed with status 200",kind="log")
            rows=[baseline,fault,incident,observed]
            result=publish_owned(rows,tenant=tenant,core_port=core_port,
                                 token=token,evidence_port=evidence_port)
            run=result["core"]["run"]
            refs=result["stored_evidence"]
            _,context=read_context(run["run_id"])
            if context["diagnosis"]["hypothesis"]!="LATENCY_REGRESSION_OBSERVED":
                raise ValueError("measured degradation not established")
            episode=compose_episode(target=target,clock=clock,run_id=run["run_id"],
                incident_id=run["incident_id"],evidence=refs,read_context=read_context,
                policy_port=policy_port,post=post)
            yield MeasuredEpisode(episode,compose_operator_app(episode),target,
                                  tuple(rows),tuple(refs),metric,event)
        finally:
            target.shutdown()
            thread.join(5)
            if thread.is_alive():
                raise RuntimeError("private E17 target leaked")


def finish_measured_episode(live, persisted, *, fixture, tenant, token, core_port,
                            twin_port, evidence_port):
    """Read back the product Worker receipt, then independently measure Verify."""
    from recovery_verify import digest
    from e17_readback import read_worker_receipt, dynamic_recovery
    from core.v3_e17_lab_ownership import read_tenant
    rid=live.episode.run_id
    if (persisted["binding"]["run_id"]!=rid
            or persisted["binding"]["incident_id"]!=live.episode.incident_id
            or persisted!=live.target.read_action_result(persisted["receipt_id"])):
        raise ValueError("foreign or changed target receipt")
    if read_tenant(live.episode.incident_id,rid)!=tenant:
        raise ValueError("changed original owner")
    worker=read_worker_receipt(core_port,token,rid)
    receipt_hash=digest(persisted)
    if (worker.get("action_receipt")!=persisted
            or worker.get("action_receipt_sha256")!=receipt_hash):
        raise ValueError("independent Worker receipt mismatch")
    action=live.event("action","Temporal lab action receipt "+receipt_hash+"; original run "+rid)
    time.sleep(1.1)
    recovery=live.metric("recovery",fixture["measure"](live.target))
    if len(live.target.records)!=15:
        raise ValueError("unexpected HTTP measurement cardinality")
    comparison=publish_owned(list(live.rows)+[action,recovery],tenant=tenant,
                              core_port=core_port,token=token,evidence_port=evidence_port)
    other=comparison["core"]["run"]
    if other["run_id"]==rid or read_tenant(other["incident_id"],other["run_id"])!=tenant:
        raise ValueError("unverified comparison owner")
    report=dynamic_recovery(core_port,token,twin_port,evidence_port,
                            fixture["CONFIGS"][0][0],rid,other["run_id"])
    if report["worker"]["action_receipt"]!=persisted or report["worker"]["action_receipt_sha256"]!=receipt_hash:
        raise ValueError("Worker readback changed")
    return report
