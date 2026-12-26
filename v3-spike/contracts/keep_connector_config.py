"""LAB configuration metadata only; no network, secret resolution or activation."""
import re

PROVIDERS=frozenset(("prometheus","grafana","zabbix"))
IDENTIFIER=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",re.ASCII)
SECRET_REF=re.compile(r"secret://[A-Za-z0-9][A-Za-z0-9_-]{0,63}/[A-Za-z0-9][A-Za-z0-9_-]{0,63}",re.ASCII)

def validate(config, *, tenant):
    if type(config) is not dict or set(config)!={"tenant","instance","provider","secret_ref","enabled"}:
        raise ValueError("invalid connector fields")
    if not isinstance(tenant,str) or not IDENTIFIER.fullmatch(tenant):
        raise ValueError("invalid trusted tenant")
    if config["tenant"]!=tenant:
        raise PermissionError("connector tenant mismatch")
    if not isinstance(config["instance"],str) or not IDENTIFIER.fullmatch(config["instance"]):
        raise ValueError("invalid instance")
    if not isinstance(config["provider"],str) or config["provider"] not in PROVIDERS:
        raise ValueError("unsupported provider")
    ref=config["secret_ref"]
    if not isinstance(ref,str) or not SECRET_REF.fullmatch(ref) or ref.split("/")[2]!=tenant:
        raise ValueError("invalid tenant-scoped secret reference")
    if config["enabled"] is not False:
        raise ValueError("activation unavailable in LAB configuration")
    return dict(config)

def public_view(config, *, tenant):
    checked=validate(config,tenant=tenant)
    return {"tenant":tenant,"instance":checked["instance"],"provider":checked["provider"],
            "enabled":False,"state":"CONFIGURED_DISABLED","production_authorized":False}

def validate_catalog(configs, *, tenant):
    """Validate a bounded configuration snapshot before any persistence."""
    if not isinstance(tenant,str) or not IDENTIFIER.fullmatch(tenant):
        raise ValueError("invalid trusted tenant")
    if type(configs) is not list or len(configs)>100:
        raise ValueError("invalid connector catalog")
    checked=[]
    seen=set()
    for config in configs:
        item=validate(config,tenant=tenant)
        if item["instance"] in seen:
            raise ValueError("duplicate connector instance")
        seen.add(item["instance"])
        checked.append(item)
    return sorted(checked,key=lambda item:item["instance"])

def public_catalog(configs, *, tenant):
    return {"items":[public_view(item,tenant=tenant)
                     for item in validate_catalog(configs,tenant=tenant)],
            "production_authorized":False}
