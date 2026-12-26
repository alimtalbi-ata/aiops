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


def read_candidates(clock, resource, historical_tick):
    """Read-only candidate projection; never supplies approved RAG excerpts."""
    import json
    from contextlib import closing
    expected = candidate(resource)
    if type(historical_tick) is not int or historical_tick < 1:
        raise ValueError("invalid historical tick")
    with closing(clock.connect()) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        step = db.execute("SELECT tick,step,step_hash,receipt FROM journal WHERE tick=?", (historical_tick,)).fetchone()
        if step is None or clock.decode(step)["publication"] is None:
            raise ValueError("committed historical tick required")
        refs = []
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sre_candidate_activation'").fetchone():
            rows = db.execute("SELECT doc_id,version,registered_tick,activation_tick,payload,payload_hash FROM sre_candidate_activation WHERE resource=? AND activation_tick<=? ORDER BY doc_id,version", (resource,historical_tick)).fetchall()
            for ident,version,registered,effective,payload,fingerprint in rows:
                row = json.loads(payload)
                if (row != expected or ident != row["id"] or version != row["version"]
                        or effective != registered + 1 or digest(row) != fingerprint):
                    raise ValueError("invalid historical SRE candidate")
                origin = db.execute("SELECT tick,step,step_hash,receipt FROM journal WHERE tick=?", (registered,)).fetchone()
                if origin is None or clock.decode(origin)["publication"] is None:
                    raise ValueError("invalid registration tick")
                refs.append(row)
    result = {"classification":"UNAPPROVED_SRE_HISTORICAL_CANDIDATES",
              "resource":resource,"historical_tick":historical_tick,"references":refs,
              "runtime_registered":False,"production_authorized":False,"operational_decision":"DENY"}
    return {**result,"sha256":digest(result)}


# Maintainer-reviewed immutable entries: (resource, id, version, sha256, effective_tick).
# LAB-only reviewed tuples; see SRE_DOCUMENT_REVIEW.md. Receipt still required.
APPROVED_EXCERPTS = frozenset({
    ('NODE-CI-ENT-K8S-PAR', 'SRE-K8S-TRIAGE-001', 1, 'dc2c23998bda7ce4d7d3ab9d257b818638328a47d65eb0a17c4fc5497c3187cc', 3),
    ('NODE-CI-ENT-POD-PAY', 'SRE-K8S-TRIAGE-001', 1, 'a4ae3b508e665f5b9814836dfdd801ed993014ac7ee361eeddd17fc597d5e075', 3),
})

def approved_excerpts(clock, resource, historical_tick):
    """Offline approval projection; no caller-provided approval or raw skill text."""
    projection = read_candidates(clock, resource, historical_tick)
    refs = []
    for row in projection["references"]:
        key = (resource, row["id"], row["version"], row["sha256"])
        effective = [entry[4] for entry in APPROVED_EXCERPTS if entry[:4] == key]
        if len(effective) > 1 or any(type(t) is not int or t < 1 for t in effective):
            raise ValueError("invalid approval history")
        if effective and effective[0] <= historical_tick and verified_approval(clock, key, effective[0]):
            refs.append({"reference_id":row["id"],"version":row["version"],
                         "sha256":row["sha256"],"resource":resource,
                         "approved_excerpt":row["text"],"approval_effective_tick":effective[0],
                         "observed_evidence":False})
    return {"classification":"SRE_OFFLINE_APPROVED_EXCERPT_PROJECTION",
            "historical_tick":historical_tick,"candidate_projection_sha256":projection["sha256"],
            "references":refs,"runtime_registered":False,
            "production_authorized":False,"operational_decision":"DENY"}


def record_approval(clock, resource):
    """Offline maintainer operation; no runtime endpoint or caller approval flag."""
    import json
    from contextlib import closing
    row = candidate(resource)
    key = (resource,row["id"],row["version"],row["sha256"])
    with closing(clock.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute("SELECT tick,step,step_hash,receipt FROM journal ORDER BY tick DESC LIMIT 1").fetchone()
        if latest is None or clock.decode(latest)["publication"] is None:
            raise ValueError("committed approval tick required")
        effective = latest[0]+1
        from enterprise_clock import MAX_TICK
        if effective > MAX_TICK or key+(effective,) not in APPROVED_EXCERPTS:
            raise ValueError("explicit next-tick approval required")
        saved = db.execute("SELECT activation_tick,payload,payload_hash FROM sre_candidate_activation WHERE resource=? AND doc_id=? AND version=?",key[:3]).fetchone()
        if saved is None or saved[0]>latest[0] or json.loads(saved[1])!=row or saved[2]!=digest(row):
            raise ValueError("active intact candidate required")
        receipt = {"resource":resource,"reference_id":row["id"],"version":row["version"],
                   "candidate_sha256":row["sha256"],"registered_tick":latest[0],
                   "effective_tick":effective,"production_authorized":False,"operational_decision":"DENY"}
        db.execute("CREATE TABLE IF NOT EXISTS sre_approval_receipt(resource TEXT NOT NULL, doc_id TEXT NOT NULL, version INTEGER NOT NULL, registered_tick INTEGER NOT NULL REFERENCES journal(tick), payload TEXT NOT NULL, payload_hash TEXT NOT NULL, PRIMARY KEY(resource,doc_id,version))")
        db.execute("INSERT INTO sre_approval_receipt VALUES(?,?,?,?,?,?)",(*key[:3],latest[0],json.dumps(receipt,sort_keys=True),digest(receipt)))
    return {**receipt,"sha256":digest(receipt)}


def verified_approval(clock, key, effective):
    """Read-only receipt validation; absence never grants approval."""
    import json
    from contextlib import closing
    resource, ident, version, fingerprint = key
    with closing(clock.connect()) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sre_approval_receipt'").fetchone():
            return False
        saved = db.execute("SELECT registered_tick,payload,payload_hash FROM sre_approval_receipt WHERE resource=? AND doc_id=? AND version=?",key[:3]).fetchone()
        if saved is None:
            return False
        registered, payload, checksum = saved
        expected = {"resource":resource,"reference_id":ident,"version":version,
                    "candidate_sha256":fingerprint,"registered_tick":registered,
                    "effective_tick":effective,"production_authorized":False,"operational_decision":"DENY"}
        if registered+1 != effective or json.loads(payload)!=expected or digest(expected)!=checksum:
            raise ValueError("invalid approval receipt")
        origin = db.execute("SELECT tick,step,step_hash,receipt FROM journal WHERE tick=?", (registered,)).fetchone()
        if origin is None or clock.decode(origin)["publication"] is None:
            raise ValueError("uncommitted approval origin")
        return True
