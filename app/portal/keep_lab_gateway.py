"""Private server-side client; not a browser route or tenant authorization."""
import json
import httpx
from keep_connector_config import validate_catalog

URL="http://127.0.0.1:1819/api/v1/lab/connectors/keep"

def request_catalog(*, tenant, token, operation="read", configs=None):
    validate_catalog([],tenant=tenant)
    if type(token) is not str or not 32<=len(token)<=256 or not token.isascii() or not token.isalnum():
        raise ValueError("invalid LAB credential")
    if operation not in ("read","validate","replace"):
        raise ValueError("unsupported operation")
    method={"read":"GET","validate":"POST","replace":"PUT"}[operation]
    kwargs={}
    if operation!="read":
        kwargs["json"]=validate_catalog(configs,tenant=tenant)
    elif configs is not None:
        raise ValueError("unexpected read payload")
    with httpx.Client(timeout=5,trust_env=False,follow_redirects=False) as client:
        with client.stream(method,URL+("/validate" if operation=="validate" else ""),
                           headers={"Authorization":"Bearer "+token},**kwargs) as response:
            if response.status_code!=200:
                raise RuntimeError("Keep LAB request refused")
            body=bytearray()
            for chunk in response.iter_bytes():
                if len(body)+len(chunk)>65536:
                    raise ValueError("oversized catalogue response")
                body.extend(chunk)
    result=json.loads(body)
    if type(result) is not dict or set(result)!={"items","production_authorized"} or result["production_authorized"] is not False:
        raise ValueError("invalid catalogue response")
    items=result["items"]
    if type(items) is not list or len(items)>100:
        raise ValueError("invalid catalogue items")
    seen=set()
    for item in items:
        if type(item) is not dict or set(item)!={"tenant","instance","provider","enabled","state","production_authorized"}:
            raise ValueError("invalid public connector")
        if item["tenant"]!=tenant or item["enabled"] is not False or item["production_authorized"] is not False or item["state"]!="CONFIGURED_DISABLED":
            raise ValueError("invalid public connector authority")
        validate_catalog([dict(tenant=tenant,instance=item["instance"],provider=item["provider"],secret_ref="secret://"+tenant+"/placeholder",enabled=False)],tenant=tenant)
        if item["instance"] in seen:
            raise ValueError("duplicate public connector")
        seen.add(item["instance"])
    return result
