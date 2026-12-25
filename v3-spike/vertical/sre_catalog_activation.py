"""Offline projection only; does not register documents or modify historical storage."""
from enterprise_context import digest
from sre_skill_candidate import candidate

def project(resource, historical_tick, activation_tick):
    for tick in (historical_tick, activation_tick):
        if type(tick) is not int or tick < 1:
            raise ValueError("invalid logical tick")
    row = candidate(resource)
    refs = [] if historical_tick < activation_tick else [row]
    result = {"classification": "UNAPPROVED_SRE_ACTIVATION_PROTOTYPE",
              "resource": resource, "historical_tick": historical_tick,
              "activation_tick": activation_tick, "references": refs,
              "runtime_registered": False, "production_authorized": False,
              "operational_decision": "DENY"}
    return {**result, "sha256": digest(result)}


def persist_candidate(clock, resource):
    """Explicit offline candidate registration; never approves model excerpts."""
    import json
    from contextlib import closing
    row = candidate(resource)
    with closing(clock.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute("SELECT tick,step,step_hash,receipt FROM journal ORDER BY tick DESC LIMIT 1").fetchone()
        if latest is None or clock.decode(latest)["publication"] is None:
            raise ValueError("committed logical tick required")
        # Effective only on a future tick; never alter an already published history.
        tick = latest[0] + 1
        from enterprise_clock import MAX_TICK
        if tick > MAX_TICK:
            raise ValueError("logical clock exhausted")
        db.execute("CREATE TABLE IF NOT EXISTS sre_candidate_activation(resource TEXT NOT NULL, doc_id TEXT NOT NULL, version INTEGER NOT NULL, registered_tick INTEGER NOT NULL REFERENCES journal(tick), activation_tick INTEGER NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL, PRIMARY KEY(resource,doc_id,version))")
        saved = db.execute("SELECT registered_tick,activation_tick,payload,payload_hash FROM sre_candidate_activation WHERE resource=? AND doc_id=? AND version=?", (resource,row["id"],row["version"])).fetchone()
        if saved is not None:
            registered, effective, payload, fingerprint = saved
            if json.loads(payload) != row or fingerprint != digest(row) or effective != registered + 1:
                raise ValueError("immutable candidate mismatch")
            tick = effective
        else:
            db.execute("INSERT INTO sre_candidate_activation VALUES(?,?,?,?,?,?,?)", (resource,row["id"],row["version"],latest[0],tick,json.dumps(row,sort_keys=True),digest(row)))
    return {"activation_tick":tick,"candidate_sha256":row["sha256"],
            "runtime_registered":False,"production_authorized":False,"operational_decision":"DENY"}
