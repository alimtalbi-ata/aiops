"""Dedicated private E33 operator page; one named decision, no Worker dispatch."""
from html import escape
import re
from urllib.parse import parse_qsl, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

import portal.oidc_session as oidc_session
from portal.e33_decision_permission import PERMISSION, bind_actor_reader, digest

PATH = "/e33/decision"
CSP = "default-src 'none'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"


def require(ok):
    if not ok:
        raise ValueError("private E33 decision unavailable")


def fields(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 256)
    pairs = parse_qsl(raw.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=2,
                      encoding="ascii", errors="strict")
    require(len(pairs) == 2 and {k for k, _ in pairs} == {"plan_sha256", "approved"})
    row = dict(pairs)
    require(re.fullmatch(r"[a-f0-9]{64}", row["plan_sha256"]) is not None
            and row["approved"] in ("yes", "no"))
    return row["plan_sha256"], row["approved"] == "yes"


def compose_private_e33_decision_app(gate, review_id, load_plan, *, enabled=False):
    """The owner provides an exact live plan for a single dedicated LAB episode."""
    require(enabled is True)
    from hitl_demo import DurableApprovalGate
    from n8n_hitl_authorization import N8nNamedApproval
    from portal.e33_core_permission_source import read_grant, read_tenant

    require(enabled is True and type(gate) is DurableApprovalGate and gate.require_named is True
            and callable(load_plan) and type(review_id) is str
            and re.fullmatch(r"N8N-[a-f0-9]{32}", review_id) is not None)
    config = oidc_session._config()
    issuer = urlsplit(config.origin)
    require(issuer.scheme == "https" and issuer.port is None and bool(issuer.hostname)
            and not issuer.username and not issuer.password and not issuer.path
            and not issuer.query and not issuer.fragment)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(oidc_session.router)

    def deny(status=403):
        return JSONResponse({"state":"DENY","production_authorized":False}, status_code=status)

    @app.middleware("http")
    async def boundary(request, call_next):
        if (request.url.scheme != "https" or request.headers.getlist("host") != [issuer.netloc]
                or any(k in request.headers for k in ("forwarded","x-forwarded-host",
                                                       "x-forwarded-proto","x-forwarded-for"))
                or (request.method == "POST" and request.headers.getlist("origin") != [config.origin])):
            response = deny()
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def bound_reader(request):
        return bind_actor_reader(request, review_id, load_plan, read_tenant, read_grant)

    def render(request):
        reader = bound_reader(request)
        reader(PERMISSION)
        plan = load_plan(review_id)
        reader(PERMISSION)
        scope = plan["lab_action"]
        values = {k:escape(v, quote=True) for k,v in {
            "run":plan["run_id"], "incident":plan["incident_id"], "action":scope["action"],
            "target":scope["target_id"], "sha":digest(plan)}.items()}
        return HTMLResponse(
            '<!doctype html><html lang="fr"><meta charset="utf-8"><title>E33 · Décision LAB</title>'
            '<h1>Décision E33 · LAB uniquement</h1>'
            '<p>Run {run} · Incident {incident}</p><p>Action proposée : {action} · Cible {target}</p>'
            '<p>Cette décision ne soumet aucune exécution.</p>'
            '<form method="post" action="/e33/decision">'
            '<input type="hidden" name="plan_sha256" value="{sha}">'
            '<button type="submit" name="approved" value="yes">Approuver pour le LAB</button>'
            '<button type="submit" name="approved" value="no">Refuser</button></form></html>'.format(**values)
        )

    @app.get("/", include_in_schema=False)
    async def landing():
        return HTMLResponse('<!doctype html><html lang="fr"><meta charset="utf-8">'
                            '<h1>Portail privé E33</h1><p><a href="/auth/oidc/login">Connexion LAB</a></p>'
                            '<p><a href="/e33/decision">Consulter la décision E33</a></p></html>')

    @app.get(PATH)
    async def show(request: Request):
        try:
            require(not request.url.query)
            return await run_in_threadpool(render, request)
        except Exception:
            return deny()

    def decide(request, plan_sha, approved):
        approval = N8nNamedApproval(gate, load_plan, bound_reader(request))
        result = approval.decide(review_id, plan_sha, approved)
        require(type(result) is dict and type(result.get("receipt_sha256")) is str
                and re.fullmatch(r"[a-f0-9]{64}", result["receipt_sha256"]) is not None
                and result.get("record", {}).get("production_authorized") is False
                and result["record"].get("decision") == ("APPROVED_LAB_ONLY" if approved else "DENY"))
        return {"decision": result["record"]["decision"],
                "receipt_sha256": result["receipt_sha256"], "execution_submitted": False,
                "production_authorized": False}

    @app.post(PATH)
    async def submit(request: Request):
        try:
            require(not request.url.query
                    and request.headers.getlist("content-type") == ["application/x-www-form-urlencoded"])
            lengths = request.headers.getlist("content-length")
            require(len(lengths) == 1 and re.fullmatch(r"[1-9][0-9]{0,2}", lengths[0]) is not None
                    and int(lengths[0]) <= 256)
            raw = bytearray()
            async for chunk in request.stream():
                require(len(raw) + len(chunk) <= 256)
                raw.extend(chunk)
            require(len(raw) == int(lengths[0]))
            plan_sha, approved = fields(bytes(raw))
            return JSONResponse(await run_in_threadpool(decide, request, plan_sha, approved))
        except Exception:
            return deny()

    return app
