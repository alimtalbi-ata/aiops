"""Actual HTTPS authorization code/PKCE exchange against isolated Keycloak.

The donor router performs its own real token exchange, TLS and RSA validation.
No forged tokens, browser bypass, Core permission or Worker calls. HTTP form
client is not a Chromium or human-operator qualification.
"""
import base64
import json
import os
from pathlib import Path
import ssl
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit
import requests
import uvicorn
from fastapi import FastAPI, Request
from portal import oidc_session

IDP="https://e17-idp.lab.test"
ORIGIN="https://e17-operator.lab.test"
ISSUER=IDP+"/realms/e17"
CLIENT="aiops-e17-lab"
TLS=Path("/run/e17-tls")

def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)

class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.action=None
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        if tag=="form" and values.get("id")=="kc-form-login":
            self.action=values.get("action")

def main():
    require(os.getenv("GITHUB_ACTIONS")=="true" and os.getuid()==1000,"disposable probe required")
    account=json.loads((TLS/"login.json").read_text())
    with requests.Session() as client:
        client.trust_env=False
        client.verify=str(TLS/"ca.pem")
        discovery=None
        for _ in range(90):
            try:
                reply=client.get(ISSUER+"/.well-known/openid-configuration",timeout=3,allow_redirects=False)
                if reply.status_code==200:
                    discovery=reply.json()
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        require(discovery is not None,"IdP discovery unavailable")
        require(discovery["issuer"]==ISSUER and discovery["authorization_endpoint"]==ISSUER+"/protocol/openid-connect/auth"
            and discovery["token_endpoint"]==ISSUER+"/protocol/openid-connect/token"
            and discovery["jwks_uri"]==ISSUER+"/protocol/openid-connect/certs","unexpected discovery endpoints")
        jwks=client.get(discovery["jwks_uri"],timeout=5,allow_redirects=False)
        require(jwks.status_code==200,"JWKS unavailable")
        os.environ.update({
            "AIOPS_V3_E17_NAMED_PROFILE":"E17_NAMED_DISPOSABLE_LAB_V1",
            "AIOPS_PORTAL_OIDC_ISSUER":ISSUER,"AIOPS_PORTAL_OIDC_AUTHORIZATION_ENDPOINT":discovery["authorization_endpoint"],
            "AIOPS_PORTAL_OIDC_TOKEN_ENDPOINT":discovery["token_endpoint"],"AIOPS_PORTAL_OIDC_CLIENT_ID":CLIENT,
            "AIOPS_PORTAL_OIDC_AUDIENCE":CLIENT,"AIOPS_PORTAL_OIDC_REDIRECT_URI":ORIGIN+"/auth/oidc/callback",
            "AIOPS_PORTAL_OIDC_JWKS_JSON":json.dumps(jwks.json()),
            "AIOPS_PORTAL_OIDC_TENANT_GROUP_MAP_JSON":json.dumps({"e17-tenant":"ACME"}),
            "AIOPS_PORTAL_OIDC_ROLE_GROUP_MAP_JSON":json.dumps({"e17-n2":"N2"}),
            "SSL_CERT_FILE":str(TLS/"ca.pem")})
        # The session router uses a real HTTPS connection. Only collect claim
        # presence for diagnosis; never emit the token, subject or credentials.
        original=oidc_session._exchange
        seen={}
        def observed(config,code,verifier):
            token=original(config,code,verifier)
            payload=token.split(".")[1]
            data=json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
            seen.update(nbf_present="nbf" in data,iat_present="iat" in data,
                        exp_present="exp" in data,groups_present="groups" in data)
            return token
        oidc_session._exchange=observed
        app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        app.include_router(oidc_session.router)
        @app.get("/")
        def identity(request:Request):
            session=oidc_session._session_from_cookie(request)
            return {"identity_verified":session is not None and
                     session.identity.subject==account["subject"] and
                     session.identity.tenant_id=="ACME" and session.identity.roles==("N2",),
                     "tenant_acl_qualified":False,"production_authorized":False}
        server=uvicorn.Server(uvicorn.Config(app,host="0.0.0.0",port=443,
            ssl_certfile=str(TLS/"tls.crt"),ssl_keyfile=str(TLS/"tls.key"),
            proxy_headers=False,access_log=False,timeout_graceful_shutdown=3))
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        try:
            deadline=time.monotonic()+10
            while not server.started and thread.is_alive() and time.monotonic()<deadline:
                time.sleep(.1)
            require(server.started,"operator TLS probe unavailable")
            login=client.get(ORIGIN+"/auth/oidc/login",timeout=5,allow_redirects=False)
            require(login.status_code==303 and login.headers["location"].startswith(discovery["authorization_endpoint"]+"?"),"login redirect refused")
            page=client.get(login.headers["location"],timeout=10,allow_redirects=True)
            require(page.status_code==200 and urlsplit(page.url).netloc==urlsplit(IDP).netloc,"unexpected login page")
            form=Form()
            form.feed(page.text)
            require(form.action and form.action.startswith(ISSUER+"/login-actions/"),"unexpected login action")
            submitted=client.post(form.action,data={"username":account["username"],
                "password":account["password"],"credentialId":""},timeout=10,allow_redirects=False)
            require(submitted.status_code in (302,303) and submitted.headers.get("location","").startswith(ORIGIN+"/auth/oidc/callback?"),"IdP authorization callback missing")
            callback=client.get(submitted.headers["location"],timeout=10,allow_redirects=False)
            print(json.dumps({"classification":"E17_REAL_IDP_CALLBACK_PROBE",
                "callback_status":callback.status_code,**seen,"production_authorized":False}),flush=True)
            require(callback.status_code==303,"real OIDC callback rejected")
            require(client.get(ORIGIN+"/",timeout=5).json()=={"identity_verified":True,
                "tenant_acl_qualified":False,"production_authorized":False},"identity binding failed")
            require(client.post(ORIGIN+"/auth/oidc/logout",headers={"Origin":ORIGIN},timeout=5).status_code==204,"logout refused")
            require(client.get(ORIGIN+"/",timeout=5).json()["identity_verified"] is False,"session still active")
            print("E17_REAL_HTTPS_OIDC_PKCE_PASS",flush=True)
        finally:
            oidc_session._exchange=original
            client.close()
            server.should_exit=True
            thread.join(10)
            require(not thread.is_alive(),"probe TLS listener leaked")


if __name__=="__main__":
    main()
