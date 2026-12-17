"""Explicit production profile admission, independent of the synthetic LAB kit.

This module only validates deployment configuration. It does not authorize an
individual remediation, change Worker policy, or claim production readiness.
"""
import re
from urllib.parse import urlsplit

class ProductionProfileError(ValueError):
    pass

def validate_production_profile(config):
    """Return sanitized deployment metadata; never expose or persist credentials."""
    if type(config) is not dict:
        raise ProductionProfileError("configuration required")
    required={"environment","deployment_id","core_url","temporal_address",
              "internal_token","approval_required","audit_enabled"}
    if set(config)!=required:
        raise ProductionProfileError("explicit production fields required")
    if config["environment"]!="PRODUCTION":
        raise ProductionProfileError("not a production profile")
    if not isinstance(config["deployment_id"],str) or not re.fullmatch(r"[a-z][a-z0-9-]{5,63}",config["deployment_id"]):
        raise ProductionProfileError("invalid deployment identity")
    try:
        url=urlsplit(config["core_url"]) if isinstance(config["core_url"],str) else None
    except ValueError as exc:
        raise ProductionProfileError("invalid Core URL") from exc
    if (url is None or url.scheme!="https" or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment or url.path not in ("","/")):
        raise ProductionProfileError("authenticated HTTPS Core endpoint required")
    address=config["temporal_address"]
    if not isinstance(address,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{1,251}:[0-9]{1,5}",address):
        raise ProductionProfileError("explicit Temporal endpoint required")
    host,port=address.rsplit(":",1)
    if not 1<=int(port)<=65535 or host.endswith(".") or ".." in host:
        raise ProductionProfileError("invalid Temporal host or port")
    try:
        core_port=url.port
    except ValueError as exc:
        raise ProductionProfileError("invalid Core port") from exc
    if core_port is not None and not 1<=core_port<=65535:
        raise ProductionProfileError("invalid Core port")
    token=config["internal_token"]
    if not isinstance(token,str) or len(token)<32 or token.strip()!=token or token.lower() in ("changeme","password"):
        raise ProductionProfileError("dedicated credential required")
    if config["approval_required"] is not True or config["audit_enabled"] is not True:
        raise ProductionProfileError("approval and audit are mandatory")
    return {"environment":"PRODUCTION","deployment_id":config["deployment_id"],
            "core_url":config["core_url"],"temporal_address":address,
            "approval_required":True,"audit_enabled":True,
            "remediation_authorized":False,"qualification":"CONFIG_VALIDATED_ONLY"}
