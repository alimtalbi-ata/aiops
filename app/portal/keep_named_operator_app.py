"""Private ASGI composition, not a listener or production deployment."""
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from portal import oidc_session
from portal.keep_browser_api import build_router
from keep_connector_config import validate_catalog

def compose_operator_app(*, tenant, token, reference_inventory=None, lifecycle_store=None):
    validate_catalog([],tenant=tenant)
    if type(token) is not str or not 32<=len(token)<=256 or not token.isascii() or not token.isalnum():
        raise ValueError("invalid dedicated LAB credential")
    config=oidc_session._config()
    host=urlsplit(config.origin).netloc
    if urlsplit(config.origin).port is not None:
        raise ValueError("dedicated HTTPS origin required")
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.include_router(oidc_session.router)
    from portal.keep_secret_bindings import build_bindings
    bindings=None if reference_inventory is None else build_bindings(reference_inventory,tenant=tenant)
    app.include_router(build_router(tenant=tenant,token=token,bindings=bindings,lifecycle_store=lifecycle_store))
    @app.middleware("http")
    async def boundary(request,call_next):
        if (request.url.scheme!="https" or request.headers.getlist("host")!=[host]
            or any(k in request.headers for k in ("forwarded","x-forwarded-host","x-forwarded-proto","x-forwarded-for"))
            or (request.method in ("POST","PUT","PATCH","DELETE") and request.headers.getlist("origin")!=[config.origin])):
            response=JSONResponse({"state":"DENY","production_authorized":False},status_code=403)
        else:
            response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        return response
    @app.get("/keep-ui.css")
    def stylesheet(request: Request):
        if oidc_session._session_from_cookie(request) is None:
            return Response(status_code=401)
        from portal.keep_operator_ui import STYLE
        return Response(STYLE,media_type="text/css")
    @app.get("/keep-ui.js")
    def script(request: Request):
        if oidc_session._session_from_cookie(request) is None:
            return Response(status_code=401)
        from portal.keep_operator_ui import SCRIPT
        return Response(SCRIPT,media_type="application/javascript")
    @app.get("/")
    def landing(request: Request):
        session=oidc_session._session_from_cookie(request)
        body=('<h1>GAMMA · Connecteurs Keep LAB</h1>'
              '<p>Production DENY · Connecteurs désactivés</p>')
        body+=('<p>Session reconnue. Autorisations vérifiées séparément.</p>' if session else
               '<p><a href="/auth/oidc/login">Se connecter</a></p>')
        if session:
            from portal.keep_operator_ui import MARKUP
            body+='<link rel="stylesheet" href="/keep-ui.css">'+MARKUP
        return HTMLResponse('<!doctype html><html lang="fr"><meta charset="utf-8"><title>Keep LAB</title>'+body+'</html>',
            status_code=200 if session else 401,
            headers={"Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})
    return app
