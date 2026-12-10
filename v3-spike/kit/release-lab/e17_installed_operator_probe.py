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

READ_MODES={"read-empty":403,"read-granted":200}

def observe_dossier(session, expected, rid, iid):
    """Observe the installed read-only HTTP page, never submit a command."""
    response=session.get(ORIGIN+"/dossier",timeout=10,allow_redirects=False)
    require(response.status_code==expected,"dossier HTTP mismatch: "+str(response.status_code))
    require(response.headers.get("Cache-Control")=="no-store","unsafe dossier cache")
    if expected!=200:
        require(rid not in response.text and iid not in response.text,
                "unexpected incident data in refusal")
        require(response.json()=={"state":"UNKNOWN","operational_decision":"DENY",
                                  "production_authorized":False},"unexpected refusal body")
        return
    require("form-action 'none'" in response.headers.get("Content-Security-Policy",""),
            "missing dossier form restriction")
    fields=re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>",response.text)
    require(len(fields)==3 and fields[:2]==[("Run",rid),("Incident",iid)]
            and fields[2][0]=="Gravité" and fields[2][1] in ("P1","P3"),
            "dossier does not project the selected episode")
    require(not any(marker in response.text.lower() for marker in
                    ("<form","<script","/api/v1/e17/operator/")),
            "unexpected command surface in dossier")

def main(mode,rid=None,iid=None):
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
        reading=mode in READ_MODES
        require((reading or mode in ("deny","execute")) and type(rid) is str
                and re.fullmatch(r"RUN-[A-F0-9]{16}",rid),"invalid explicit episode")
        require((reading and type(iid) is str and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid))
                or (not reading and iid is None),"invalid expected read witness")
        account=json.loads((ROOT/"login.json").read_text())
        def send(command,payload,expected):
            response=s.post(PREFIX+command,json={"run_id":rid,**payload},
                            headers={"Origin":ORIGIN},timeout=30,allow_redirects=False)
            require(response.status_code==expected,"unexpected "+command+" HTTP "+str(response.status_code))
            result=response.json()
            require(result.get("operational_decision")=="DENY" and result.get("production_authorized") is False,
                    "operational authority changed")
            return result
        if reading:
            observe_dossier(s,401,rid,iid)
        else:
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
        if reading:
            require(callback.headers.get("location")=="/","unexpected private landing")
            landing=s.get(ORIGIN+"/",timeout=10,allow_redirects=False)
            require(landing.status_code==200 and 'href="/dossier"' in landing.text,
                    "private dossier not linked after login")
            observe_dossier(s,READ_MODES[mode],rid,iid)
            print(json.dumps({"classification":"E17_INSTALLED_READ_HTTP_OBSERVATION",
                              "run_id":rid,"incident_id":iid,"anonymous_http":401,
                              "authenticated_http":READ_MODES[mode],"scripted_login":True,
                              "browser_verified":False,"command_attempts":0,
                              "production_authorized":False},sort_keys=True))
            return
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
