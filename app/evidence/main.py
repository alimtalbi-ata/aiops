import hashlib
import hmac
import json
import os

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from shared.db import db
from shared.ids import new

app = FastAPI(title="ACME Evidence Service", version="2.1.0")


class In(BaseModel):
    source: str
    external_id: str | None = None
    observed_at: str | None = None
    claim: str
    confidence: float = Field(ge=0, le=1)
    provenance: dict = {}
    payload: dict = {}


def authorize_internal(authorization: str | None, expected_token: str | None = None) -> None:
    """Require the configured internal bearer token; fail closed if absent."""
    expected = expected_token
    if expected is None:
        expected = os.getenv("AIOPS_INTERNAL_TOKEN") or os.getenv("AIOPS_ADMIN_TOKEN")
    if not isinstance(expected, str) or not expected:
        raise HTTPException(503, "evidence_internal_auth_not_configured")
    scheme, separator, supplied = (authorization or "").partition(" ")
    if (
        scheme.lower() != "bearer"
        or not separator
        or not supplied
        or any(char.isspace() for char in supplied)
        or not hmac.compare_digest(supplied, expected)
    ):
        raise HTTPException(
            401,
            "invalid_internal_token",
            headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
        )


@app.get("/health")
def health():
    return {"status": "ok", "component": "evidence", "append_only": True}


@app.get("/api/evidence")
def search(
    source: str | None = None,
    run_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
):
    authorize_internal(authorization)
    with db() as c:
        if run_id:
            rows = c.execute(
                "select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload "
                "from aiops.evidence where provenance->>'run_id'=%s order by known_at desc limit %s",
                (run_id, limit),
            ).fetchall()
        elif source:
            rows = c.execute(
                "select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload "
                "from aiops.evidence where source=%s order by known_at desc limit %s",
                (source, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload "
                "from aiops.evidence order by known_at desc limit %s",
                (limit,),
            ).fetchall()
    keys = [
        "evidence_id", "source", "external_id", "observed_at", "known_at",
        "claim", "confidence", "provenance", "payload_hash", "payload",
    ]
    return {"items": [dict(zip(keys, row)) for row in rows]}


@app.post("/api/evidence")
def create(x: In, authorization: str | None = Header(default=None)):
    authorize_internal(authorization)
    payload = json.dumps(x.payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with db() as c:
        duplicate = c.execute(
            "select evidence_id from aiops.evidence where payload_hash=%s and source=%s",
            (digest, x.source),
        ).fetchone()
        if duplicate:
            return {"evidence_id": duplicate[0], "payload_hash": digest, "deduplicated": True}
        evidence_id = new("EVD")
        c.execute(
            "insert into aiops.evidence(evidence_id,source,external_id,observed_at,claim,confidence,provenance,payload_hash,payload) "
            "values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                evidence_id, x.source, x.external_id, x.observed_at, x.claim,
                x.confidence, json.dumps(x.provenance), digest, json.dumps(x.payload),
            ),
        )
    return {
        "evidence_id": evidence_id,
        "payload_hash": digest,
        "synthetic": bool(x.provenance.get("synthetic", False)),
    }


@app.get("/api/evidence/{eid}")
def get(eid: str, authorization: str | None = Header(default=None)):
    authorize_internal(authorization)
    with db() as c:
        row = c.execute(
            "select evidence_id,source,external_id,observed_at,known_at,claim,confidence,provenance,payload_hash,payload "
            "from aiops.evidence where evidence_id=%s",
            (eid,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "evidence not found")
    keys = [
        "evidence_id", "source", "external_id", "observed_at", "known_at",
        "claim", "confidence", "provenance", "payload_hash", "payload",
    ]
    return dict(zip(keys, row))
