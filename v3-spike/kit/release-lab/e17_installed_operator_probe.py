"""Independent HTTP operator for disposable installed E17 qualification.
No DB, Core token, Worker token or owner private TLS key is mounted here.
"""
import json
from pathlib import Path
import re
import sys
import time
import requests
from html.parser import HTMLParser
from urllib.parse import urlsplit

ORIGIN="https://e17-operator.lab.test"
IDP="https://e17-idp.lab.test"
ISSUER=IDP+"/realms/e17"
ROOT=Path("/probe")
PREFIX=ORIGIN+"/api/v1/e17/operator/"

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.action=None
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        if tag=="form" and values.get("id")=="kc-form-login":
            self.action=values.get("action")

def main(mode,rid=None):
    with requests.Session() as s:
        s.trust_env=False
        s.verify=str(ROOT/"ca.pem")
        if mode=="jwks":
            for _ in range(90):
                try:
                    reply=s.get(ISSUER+"/.well-known/openid-configuration",timeout=3,allow_redirects=False)
                    if reply.status_code==200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("installed IdP unavailable")
            doc=reply.json()
            require(doc["issuer"]==ISSUER and doc["authorization_endpoint"]==ISSUER+"/protocol/openid-connect/auth"
                    and doc["token_endpoint"]==ISSUER+"/protocol/openid-connect/token"
                    and doc["jwks_uri"]==ISSUER+"/protocol/openid-connect/certs","foreign discovery")
            response=s.get(doc["jwks_uri"],timeout=5,allow_redirects=False)
            require(response.status_code==200 and type(response.json().get("keys")) is list,"invalid JWKS")
            print(json.dumps(response.json(),separators=(",",":")))
            return
        require(mode in ("deny","execute") and re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"invalid explicit episode")
        account=json.loads((ROOT/"login.json").read_text())
        def send(command,payload,expected):
            response=s.post(PREFIX+command,json={"run_id":rid,**payload},
                            headers={"Origin":ORIGIN},timeout=30,allow_redirects=False)
            require(response.status_code==expected,"unexpected "+command+" HTTP "+str(response.status_code))
            result=response.json()
            require(result.get("operational_decision")=="DENY" and result.get("production_authorized") is False,
                    "operational authority changed")
            return result
        send("request",{},401)
        login=s.get(ORIGIN+"/auth/oidc/login",timeout=5,allow_redirects=False)
        require(login.status_code==303 and login.headers["location"].startswith(ISSUER+"/protocol/openid-connect/auth?"),"login refused")
        page=s.get(login.headers["location"],timeout=10)
        require(page.status_code==200 and urlsplit(page.url).netloc==urlsplit(IDP).netloc,"foreign login page")
        form=Form()
        form.feed(page.text)
        require(form.action and form.action.startswith(ISSUER+"/login-actions/"),"foreign form")
        reply=s.post(form.action,data={"username":account["username"],"password":account["password"],"credentialId":""},
                     timeout=10,allow_redirects=False)
        require(reply.status_code in (302,303) and reply.headers["location"].startswith(ORIGIN+"/auth/oidc/callback?"),"callback missing")
        callback=s.get(reply.headers["location"],timeout=10,allow_redirects=False)
        require(callback.status_code==303,"real installed callback rejected")
        if mode=="deny":
            send("request",{},409)
            require(s.post(ORIGIN+"/auth/oidc/logout",headers={"Origin":ORIGIN},timeout=5).status_code==204,"logout failed")
            print(json.dumps({"identity":True,"anonymous_refused":True,"without_grant_refused":True,"run_id":rid,"production_authorized":False}))
            return
        request=send("request",{},200)
        refused=send("decide",{"request_id":request["request_id"],"approved":False},200)
        require(refused["decision"]=="DENY","explicit refusal failed")
        request=send("request",{},200)
        approval=send("decide",{"request_id":request["request_id"],"approved":True},200)
        require(approval["decision"]=="SIMULATE_ONLY","approval refused")
        result=send("submit",{key:approval[key] for key in ("receipt_id","receipt_sha256")},200)
        require(result["state"]=="SUBMITTED" and result["disposition"]=="ATTEMPTED","submission not confirmed")
        print(json.dumps({"identity":True,"explicit_refusal":True,"run_id":rid,"approval":approval,
                          "submission":result,"production_authorized":False}))

if __name__=="__main__":
    main(*sys.argv[1:])
