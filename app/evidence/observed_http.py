"""Optional Enterprise observed Evidence HTTP router.

Not mounted by default. Enterprise must provision a secret, a restricted
database identity and explicitly mount this router after deployment review.
Demo does not own this endpoint or change Enterprise core.
"""
import base64
import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from observed_db import observed_writer_db, observed_reader_db
from shared.ids import new
from observed_scope import AdmissionDenied
from observed_service_identity import verify_service_token
from observed_write import ObservedWriteConflict
from observed_transaction import commit_observed_once, read_observed_independently

router = APIRouter(prefix="/internal/observed-evidence", tags=["enterprise-observed"])


class ObservedInput(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=64)
    external_id: str = Field(min_length=1, max_length=256)
    source_base64: str = Field(min_length=1, max_length=90000)
    source_sha256: str
    idempotency_key: str


def _credentials(authorization):
    if os.getenv("AIOPS_OBSERVED_HTTP_ENABLED") != "1":
        raise HTTPException(404, "observed receiver unavailable")
    secret = os.getenv("AIOPS_OBSERVED_SERVICE_HMAC_SECRET")
    if not secret or len(secret.encode()) < 32:
        raise HTTPException(503, "observed service identity not configured")
    if not authorization or not authorization.startswith("Bearer ") or authorization.count(" ") != 1:
        raise HTTPException(401, "service authorization required")
    token = authorization[7:]
    verify_service_token(token=token, secret=secret.encode())
    return token, secret.encode()


@router.post("")
def publish_observed(payload: ObservedInput, authorization: str | None = Header(default=None)):
    try:
        token, secret = _credentials(authorization)
        result = commit_observed_once(
            connection_factory=observed_writer_db, token=token, server_secret=secret,
            evidence_id=new("EVD"), **payload.model_dump())
        return result
    except AdmissionDenied as exc:
        raise HTTPException(403, "observed admission denied") from exc
    except ObservedWriteConflict as exc:
        raise HTTPException(409, "observed evidence conflict") from exc
    except ValueError as exc:
        raise HTTPException(422, "invalid observed evidence") from exc


@router.get("/{tenant_id}/{run_id}/{external_id}")
def get_observed(tenant_id: str, run_id: str, external_id: str,
                 authorization: str | None = Header(default=None)):
    try:
        token, secret = _credentials(authorization)
        item = read_observed_independently(
            connection_factory=observed_reader_db, token=token, server_secret=secret,
            tenant_id=tenant_id, run_id=run_id, external_id=external_id)
    except AdmissionDenied as exc:
        raise HTTPException(403, "observed admission denied") from exc
    except ValueError as exc:
        raise HTTPException(422, "invalid observed evidence") from exc
    if item is None:
        raise HTTPException(404, "observed evidence not found")
    return {**{k: v for k, v in item.items() if k != "source_bytes"},
            "source_base64": base64.b64encode(item["source_bytes"]).decode()}
