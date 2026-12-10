"""Private ASGI composition for one named E17 episode, not a listener.

No generic API proxy, browser bearer, caller-supplied tenant or target.
The deployment must provide a dedicated HTTPS origin and one owner process.
The existing OIDC router and E17 command schema/projection remain authoritative.
"""
from base64 import b64encode
from hashlib import sha256
from html import escape
import json
import re
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from e17_operator_http import PREFIX, ROUTES, _unique, _receipt, _project
import portal.oidc_session as oidc_session
from portal.e17_named_owner import NamedEpisode
from portal.e17_named_decision import NamedDecision


_DECISION_SCRIPT = r'''(() => {
  "use strict";
  const panel = document.querySelector("#decision-panel");
  const status = document.querySelector("#decision-status");
  const buttons = ["request", "approve", "refuse", "submit"].map(id => document.getElementById(id));
  const run = panel.dataset.run;
  if (!/^RUN-[A-F0-9]{16}$/.test(run)) return;
  let stage = "start", requestId, receipt;
  const setStage = (next, message) => {
    stage = next;
    status.textContent = message;
    buttons.forEach((button, i) => { button.disabled = !({
      start: [0], pending: [1, 2], admitted: [3]
    }[next] || []).includes(i); });
  };
  async function send(operation, fields) {
    const reply = await fetch("/api/v1/e17/operator/" + operation, {
      method: "POST", credentials: "same-origin", mode: "same-origin",
      redirect: "error", cache: "no-store", signal: AbortSignal.timeout(10000),
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({run_id: run, ...fields})
    });
    if (!reply.ok) throw new Error("refused");
    const result = await reply.json();
    if (result.run_id !== run || result.operational_decision !== "DENY" ||
        result.production_authorized !== false) throw new Error("unexpected result");
    return result;
  }
  function bind(index, requiredStage, action) {
    buttons[index].addEventListener("click", async event => {
      if (!event.isTrusted || stage !== requiredStage) return;
      setStage("busy", "Contrôle en cours…");
      try { await action(); }
      catch (_) {
        requestId = receipt = undefined;
        setStage("stop", "Résultat non confirmé. Ne pas réessayer : vérifier le journal LAB.");
      }
    });
  }
  bind(0, "start", async () => {
    const result = await send("request", {});
    if (result.decision !== "HUMAN_APPROVAL" ||
        typeof result.request_id !== "string" ||
        !/^[A-Za-z0-9_-]{32}$/.test(result.request_id)) throw new Error("invalid request");
    requestId = result.request_id;
    setStage("pending", "Décision nominative attendue. Aucune action soumise.");
  });
  const decide = approved => async () => {
    const result = await send("decide", {request_id: requestId, approved});
    requestId = undefined;
    if (result.decision === "DENY") {
      setStage("stop", "Décision refusée. Aucune action soumise.");
      return;
    }
    if (!approved || result.decision !== "SIMULATE_ONLY" ||
        typeof result.receipt_id !== "string" || !/^HITL-[a-f0-9]{32}$/.test(result.receipt_id) ||
        typeof result.receipt_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(result.receipt_sha256)) {
      throw new Error("invalid decision");
    }
    receipt = {receipt_id: result.receipt_id, receipt_sha256: result.receipt_sha256};
    setStage("admitted", "Accord LAB enregistré. Aucune action soumise.");
  };
  bind(1, "pending", decide(true));
  bind(2, "pending", decide(false));
  bind(3, "admitted", async () => {
    const approvedReceipt = receipt;
    receipt = undefined;
    const result = await send("submit", approvedReceipt);
    if (result.verification !== "UNKNOWN" || result.automatic_retry !== false ||
        !["UNKNOWN", "SUBMITTED"].includes(result.state) ||
        !["ATTEMPTED", "ALREADY_ATTEMPTED"].includes(result.disposition)) {
      throw new Error("invalid submission");
    }
    setStage("stop", result.state === "SUBMITTED"
      ? "Soumission LAB enregistrée. Rétablissement non vérifié."
      : "Soumission non confirmée. Ne pas réessayer : vérifier le journal LAB.");
  });
  setStage("start", "Aucune décision enregistrée. Aucune action déclenchée.");
})();
'''
_DECISION_HASH = b64encode(sha256(_DECISION_SCRIPT.encode('utf-8')).digest()).decode('ascii')

def compose_operator_app(episode):
    if type(episode) is not NamedEpisode or type(episode.decision) is not NamedDecision:
        raise ValueError("private named episode required")
    config = oidc_session._config()
    host = urlsplit(config.origin).netloc
    # Never bind or borrow a protected historical port.
    if urlsplit(config.origin).port is not None:
        raise ValueError("dedicated HTTPS origin without explicit port required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(oidc_session.router)

    def deny(status=403):
        return JSONResponse({"state":"UNKNOWN","operational_decision":"DENY",
                             "production_authorized":False},status_code=status,
                            headers={"Cache-Control":"no-store"})

    @app.middleware("http")
    async def boundary(request, call_next):
        if (request.url.scheme != "https" or request.headers.getlist("host") != [host]
                or any(k in request.headers for k in ("forwarded","x-forwarded-host",
                                                       "x-forwarded-proto","x-forwarded-for"))
                or (request.method == "POST" and request.headers.getlist("origin") != [config.origin])):
            return deny()
        response = await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        return response


    @app.get("/", include_in_schema=False)
    async def landing(request: Request):
        """Post-login landing only; identity never authorizes incident data."""
        has_session = oidc_session._session_from_cookie(request) is not None
        if has_session:
            heading = "Session reconnue"
            detail = "<p>Aucun dossier n’est affiché. Le droit de lecture doit être vérifié séparément.</p>"
            detail += '<p><a href="/dossier">Consulter le dossier E17</a></p>'
        else:
            heading = "Connexion requise"
            detail = '<p><a href="/auth/oidc/login">Se connecter au LAB</a></p>'
        return HTMLResponse(
            '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>AIOPS V3 · LAB E17</title></head><body><main>'
            '<p>AIOPS V3 · LAB E17</p><h1>' + heading + '</h1>' + detail
            + '</main></body></html>',
            status_code=200 if has_session else 401,
            headers={"Content-Security-Policy":
                     "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"},
        )

    @app.get("/dossier", include_in_schema=False)
    async def dossier(request: Request):
        """Show the one server-owned dossier, never a caller-selected scope."""
        if request.url.query:
            return deny(400)
        session = oidc_session._session_from_cookie(request)
        if session is None:
            return deny(401)

        def project():
            from portal.e17_core_read_source import DossierSummary, read_dossier, read_grant
            from portal.e17_read_permission import ReadOutcome, check_read_permission

            def check():
                return check_read_permission(request, episode.run_id,
                                             episode.decision.resolve, read_grant)

            verdict, scope = check()
            if verdict is not ReadOutcome.ALLOWED:
                return 503 if verdict is ReadOutcome.UNAVAILABLE else 403, None
            if (scope.run_id != episode.run_id or scope.incident_id != episode.incident_id):
                return 403, None
            summary = read_dossier(scope)
            if (type(summary) is not DossierSummary
                    or (summary.run_id, summary.incident_id) != (scope.run_id, scope.incident_id)
                    or summary.severity not in ("P1", "P3")):
                return 403, None

            # Render before the final authorization, so returning the body is
            # the only work left after checking the original session and scope.
            body = ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width, initial-scale=1">'
                    '<title>Dossier E17 · AIOPS V3 LAB</title></head><body><main>'
                    '<h1>Dossier E17 · lecture seule</h1><dl><dt>Run</dt><dd>'
                    + escape(summary.run_id) + '</dd><dt>Incident</dt><dd>'
                    + escape(summary.incident_id) + '</dd><dt>Gravité</dt><dd>'
                    + escape(summary.severity) + '</dd></dl>'
                    '<p><a href="/decision">Ouvrir l’espace décision LAB</a></p>'
                    '</main></body></html>')
            final, live_scope = check()
            if final is ReadOutcome.UNAVAILABLE:
                return 503, None
            if (final is not ReadOutcome.ALLOWED or live_scope != scope
                    or oidc_session._session_from_cookie(request) is not session):
                return 403, None
            return 200, body

        try:
            status, body = await run_in_threadpool(project)
        except Exception:
            return deny(503)
        if status != 200:
            return deny(status)
        if oidc_session._session_from_cookie(request) is not session:
            return deny()
        return HTMLResponse(
            body, headers={"Content-Security-Policy":
                           "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"},
        )

    @app.get("/decision", include_in_schema=False)
    async def decision_entry(request: Request):
        """Read-only authorization gate; it does not request or grant a decision."""
        if request.url.query:
            return deny(400)
        session = oidc_session._session_from_cookie(request)
        if session is None:
            return deny(401)

        from portal.e17_decision_permission import check_decision_permission

        scope = await run_in_threadpool(
            check_decision_permission, request, episode.run_id,
            episode.decision.resolve, episode.decision.read_grant,
        )
        if (scope is None or (scope.run_id, scope.incident_id) !=
                (episode.run_id, episode.incident_id)
                or oidc_session._session_from_cookie(request) is not session):
            return deny()
        from portal.e17_core_read_source import read_grant
        from portal.e17_read_permission import ReadOutcome, check_read_permission

        read, dossier_scope = await run_in_threadpool(
            check_read_permission, request, episode.run_id,
            episode.decision.resolve, read_grant,
        )
        if read is ReadOutcome.UNAVAILABLE:
            return deny(503)
        fields = ("issuer", "audience", "subject", "tenant", "run_id",
                  "incident_id", "context_sha256")
        can_render = (read is ReadOutcome.ALLOWED and dossier_scope is not None
                      and all(getattr(scope, key) == getattr(dossier_scope, key) for key in fields))
        if not can_render:
            controls = ('<p>Droit de décision vérifié. Le droit de lecture du même dossier '
                        'est nécessaire pour afficher les commandes.</p>')
            scripts = ""
            extras = ""
        else:
            final = await run_in_threadpool(
                check_decision_permission, request, episode.run_id,
                episode.decision.resolve, episode.decision.read_grant,
            )
            if final != scope:
                return deny()
            controls = (
                '<section id="decision-panel" aria-label="Décision LAB" data-run="'
                + escape(scope.run_id, quote=True) + '"><p>Incident <strong>'
                + escape(scope.incident_id) + '</strong> · Run <code>' + escape(scope.run_id)
                + '</code></p><dl><dt>Action proposée</dt><dd><code>' + escape(scope.action)
                + '</code></dd><dt>Composant LAB</dt><dd>' + escape(scope.resource)
                + '</dd></dl><p>Aucune action en production.</p>'
                '<ol><li><button type="button" id="request" disabled>'
                'Demander une décision</button></li><li>'
                '<button type="button" id="approve" disabled>Approuver pour le LAB</button> '
                '<button type="button" id="refuse" disabled>Refuser</button></li><li>'
                '<button type="button" id="submit" disabled>Soumettre séparément au LAB</button>'
                '</li></ol><p id="decision-status" role="status" aria-live="polite">'
                'Aucune décision enregistrée. Aucune action déclenchée.</p>'
                '<p><a href="/dossier">Revenir au dossier</a></p></section>'
            )
            scripts = '<script>' + _DECISION_SCRIPT + '</script>'
            extras = "; script-src 'sha256-" + _DECISION_HASH + "'; connect-src 'self'"
        if oidc_session._session_from_cookie(request) is not session:
            return deny()
        return HTMLResponse(
            '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Espace décision E17 · AIOPS V3 LAB</title></head><body><main>'
            '<h1>Espace décision E17 · LAB uniquement</h1>' + controls
            + '</main>' + scripts + '</body></html>',
            headers={"Content-Security-Policy":
                     "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
                     + extras},
        )

    @app.post(PREFIX+"{command}", include_in_schema=False)
    async def command(request: Request, command: str):
        path=PREFIX+command
        if path not in ROUTES:
            return deny(404)
        if oidc_session._session_from_cookie(request) is None:
            return deny(401)
        try:
            lengths=request.headers.getlist("content-length")
            if (request.url.query or request.headers.getlist("content-type") != ["application/json"]
                    or "transfer-encoding" in request.headers or len(lengths)!=1
                    or re.fullmatch(r"[0-9]{1,4}",lengths[0]) is None
                    or not 0<int(lengths[0])<=4096):
                return deny(400)
            raw=bytearray()
            async for chunk in request.stream():
                if len(raw)+len(chunk)>4096:
                    return deny(413)
                raw.extend(chunk)
            if len(raw)!=int(lengths[0]):
                return deny(400)
            data=json.loads(raw,object_pairs_hook=_unique)
            if type(data) is not dict or set(data)!=ROUTES[path]:
                return deny(400)
            rid=data["run_id"]
            if type(rid) is not str or rid!=episode.run_id:
                return deny(409)
            if command=="request":
                result=await run_in_threadpool(episode.decision.request,request,rid)
            elif command=="decide":
                if (type(data["approved"]) is not bool or type(data["request_id"]) is not str
                        or re.fullmatch(r"[A-Za-z0-9_-]{32}",data["request_id"]) is None):
                    return deny(400)
                result=await run_in_threadpool(episode.decision.decide,request,rid,
                                              data["request_id"],data["approved"])
            else:
                if not _receipt(data):
                    return deny(400)
                result=await run_in_threadpool(episode.decision.submit,request,rid,
                    {k:data[k] for k in ("receipt_id","receipt_sha256")})
            if (type(result) is not dict or result.get("operational_decision")!="DENY"
                    or result.get("production_authorized",False) is not False):
                return deny(409)
            return JSONResponse(_project(path,rid,result))
        except Exception:
            return deny(409)
    return app
