"""Narrow, read-only PostgreSQL witness for one exact disposable installed Run."""
import json
import re


def require(condition, label):
    if not condition:
        raise ValueError(label)


def witness(run, cmd, env, gamma):
    rid, iid, evidence = gamma.get("run_id"), gamma.get("incident_id"), gamma.get("evidence")
    require(isinstance(rid, str) and re.fullmatch(r"RUN-[A-F0-9]{16}", rid), "invalid Run")
    require(isinstance(iid, str) and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}", iid), "invalid incident")
    require(type(evidence) is dict and len(evidence) == 2 and all(
        isinstance(eid, str) and re.fullmatch(r"EVD-[A-F0-9]{16}", eid)
        and isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
        for eid, digest in evidence.items()), "invalid Evidence references")
    ids = ", ".join("'" + eid + "'" for eid in sorted(evidence))
    query = f"""BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';
SELECT jsonb_build_object(
    'transaction_read_only', current_setting('transaction_read_only') = 'on',
    'run_id', r.run_id,
    'incident_id', r.incident_id,
    'mode', r.mode,
    'execution_receipt_count', (SELECT count(*) FROM aiops.execution_receipts x WHERE x.run_id = r.run_id),
    'evidence', (SELECT jsonb_object_agg(e.evidence_id, e.payload_hash) FROM aiops.evidence e
                 WHERE e.evidence_id IN ({ids}))
) FROM aiops.runs r WHERE r.run_id = '{rid}';
ROLLBACK;
"""
    result = run(cmd, env, "exec", "-T", "postgres", "psql", "-X", "-qAt",
                 "-v", "ON_ERROR_STOP=1", "-U", "aiops", "-d", "aiops", "-f", "-",
                 stdin=query.encode("ascii"), timeout=15)
    require(isinstance(result, str) and len(result) <= 1500, "invalid SQL output size")
    observed = json.loads(result)
    require(type(observed) is dict and observed.keys() == {
        "transaction_read_only", "run_id", "incident_id", "mode", "execution_receipt_count", "evidence"
    }, "unexpected SQL columns")
    require(observed["transaction_read_only"] is True and observed["run_id"] == rid
            and observed["incident_id"] == iid and observed["mode"] == "DEMO"
            and type(observed["execution_receipt_count"]) is int
            and observed["execution_receipt_count"] == 0
            and observed["evidence"] == evidence, "PostgreSQL and GAMMA witnesses differ")
    return {"classification": "V3_INSTALLED_POSTGRESQL_READ_ONLY_WITNESS",
            "production_authorized": False, "result": "PASS", **observed}
