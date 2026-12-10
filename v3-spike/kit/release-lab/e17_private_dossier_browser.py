"""Playwright witness for the private E17 LAB dossier; no business writes.

This is a receiver-side probe, not part of a signed product image.
Use only a private network and an already-provisioned disposable IdP account.
"""
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from urllib.parse import urlsplit

PORTAL = "https://e17-operator.lab.test"
IDP = "https://e17-idp.lab.test"
REALM = "/realms/e17"
SIZE = (1920, 1080)
READ = {"read-empty": 403, "read-granted": 200}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def allowed(method, url):
    try:
        split = urlsplit(url)
        origin = split.scheme + "://" + split.netloc
        path = split.path
        if split.fragment or re.search(r"%|[\\]", path) or ".." in path:
            return False
    except ValueError:
        return False
    if origin == PORTAL:
        return method == "GET" and (
            path in ("/", "/dossier", "/auth/oidc/login", "/favicon.ico") and not split.query
            or path == "/auth/oidc/callback" and bool(split.query))
    if origin != IDP:
        return False
    if method == "GET":
        return path == REALM + "/protocol/openid-connect/auth" or path.startswith("/resources/")
    return method == "POST" and path == REALM + "/login-actions/authenticate"


def checked_png(raw):
    require(type(raw) is bytes and 24 <= len(raw) <= 8_000_000
            and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR"
            and struct.unpack(">II", raw[16:24]) == SIZE,"invalid screenshot envelope")
    return {"size": list(SIZE),"sha256":hashlib.sha256(raw).hexdigest(),
            "png_base64":base64.b64encode(raw).decode("ascii")}


def receipt(mode, rid, iid, login, status, image):
    return {"classification":"E17_PRIVATE_PLAYWRIGHT_READ_WITNESS","mode":mode,
            "run_id":rid,"incident_id":iid,"anonymous_http":401,"authenticated_http":status,
            "scripted_login":login,"browser_verified":True,"authenticated_human_approval":False,
            "command_attempts":0,"production_authorized":False,"capture":image}


def observe(mode, rid, iid, account):
    from playwright.sync_api import sync_playwright
    require(mode in READ and re.fullmatch(r"RUN-[A-F0-9]{16}",rid)
            and re.fullmatch(r"INC-CI-INGEST-[a-f0-9]{32}",iid),"invalid episode")
    require(type(account) is dict and all(type(account.get(k)) is str and 0<len(account[k])<=256
            for k in ("username","password")),"invalid ephemeral account")
    fence = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width":SIZE[0],"height":SIZE[1]},
                                     device_scale_factor=1,locale="fr-FR",
                                     ignore_https_errors=False,service_workers="block",
                                     accept_downloads=False)
            def route(handling):
                if allowed(handling.request.method,handling.request.url):
                    handling.continue_()
                else:
                    fence.append(False)
                    handling.abort()
            ctx.route("**/*",route)
            # Observe redirect requests too; the network namespace remains private.
            ctx.on("request",lambda req: fence.append(False) if not allowed(req.method,req.url) else None)
            page = ctx.new_page()
            page.set_default_timeout(12000)
            anon = page.goto(PORTAL+"/dossier",wait_until="domcontentloaded")
            require(anon is not None and anon.status==401,"anonymous access was not refused")
            page.goto(PORTAL+"/",wait_until="domcontentloaded")
            page.get_by_role("link",name="Se connecter au LAB",exact=True).click()
            form = page.locator("form#kc-form-login")
            form.wait_for()
            require(allowed("GET",page.url) and page.url.startswith(IDP+REALM+"/")
                    and allowed("POST",form.get_attribute("action") or ""),"foreign login form")
            form.locator('input[name="username"]').fill(account["username"])
            form.locator('input[name="password"]').fill(account["password"])
            form.locator('input[type="submit"],button[type="submit"]').click()
            page.wait_for_url(PORTAL+"/",wait_until="domcontentloaded")
            with page.expect_response(lambda item: item.url==PORTAL+"/dossier"
                                     and item.request.is_navigation_request()) as navigated:
                page.get_by_role("link",name="Consulter le dossier E17",exact=True).click()
            page.wait_for_url(PORTAL+"/dossier",wait_until="domcontentloaded")
            response=navigated.value
            require(response is not None and response.status==READ[mode]
                    and response.headers.get("cache-control")=="no-store","dossier response mismatch")
            image = None
            if mode=="read-granted":
                require(page.locator("dl dt").all_text_contents()==["Run","Incident","Gravité"],
                        "unexpected dossier labels")
                actual=page.locator("dl dd").all_text_contents()
                require(len(actual)==3 and actual[:2]==[rid,iid] and actual[2] in ("P1","P3"),
                        "dossier does not match expected incident")
                require(page.locator("form,button,script").count()==0,"unexpected command surface")
                image=checked_png(page.screenshot(animations="disabled"))
            else:
                require(response.json()=={"state":"UNKNOWN","operational_decision":"DENY",
                                         "production_authorized":False},"unexpected refusal body")
            require(not fence and len(ctx.pages)==1,"browser left the approved LAB read path")
            return receipt(mode,rid,iid,True,response.status,image)
        finally:
            browser.close()


def main():
    require(len(sys.argv)==4,"expected mode, Run and incident")
    account=json.loads(Path("/probe/login.json").read_text())
    print(json.dumps(observe(*sys.argv[1:],account),sort_keys=True,separators=(",",":")))


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        # Playwright exceptions may carry OIDC URLs; report only a stable type.
        print("E17 private browser witness failed: "+type(exc).__name__,file=sys.stderr)
        raise SystemExit(1) from None
