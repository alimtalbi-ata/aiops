"""Dependency-free E17 read permission value types (no HTTP or OIDC imports)."""
from dataclasses import dataclass, field
from enum import Enum

READ_PERMISSION = "e17:read"


class ReadOutcome(Enum):
    DENIED = "DENIED"
    UNAVAILABLE = "UNAVAILABLE"
    ALLOWED = "ALLOWED"


@dataclass(frozen=True)
class ReadScope:
    issuer: str = field(repr=False)
    audience: str = field(repr=False)
    subject: str = field(repr=False)
    tenant: str
    run_id: str
    incident_id: str
    context_sha256: str


@dataclass(frozen=True)
class ReadGrant:
    scope: ReadScope
    permission: str
    expires_at: int
    revoked: bool
