"""Explicit server-owned reference inventory; no secret values or activation."""
from types import MappingProxyType
from keep_connector_config import validate_catalog

def build_bindings(configs, *, tenant):
    checked=validate_catalog(configs,tenant=tenant)
    return MappingProxyType({(item["provider"],item["instance"]):item["secret_ref"] for item in checked})

def resolve_drafts(drafts, *, tenant, bindings):
    validate_catalog([],tenant=tenant)
    if type(drafts) is not list or len(drafts)>100:
        raise ValueError("invalid drafts")
    configs=[]
    for draft in drafts:
        if type(draft) is not dict or set(draft)!={"provider","instance"}:
            raise ValueError("invalid draft")
        provider,instance=draft["provider"],draft["instance"]
        if type(provider) is not str or type(instance) is not str:
            raise ValueError("invalid draft")
        ref=bindings.get((provider,instance))
        if ref is None:
            raise PermissionError("reference not provisioned")
        configs.append(dict(tenant=tenant,provider=provider,instance=instance,secret_ref=ref,enabled=False))
    return validate_catalog(configs,tenant=tenant)
