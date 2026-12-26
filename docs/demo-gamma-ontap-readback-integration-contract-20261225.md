# GAMMA ↔ Demo ONTAP observed-source timeline — integration handoff

Status: **DESIGN / NOT IMPLEMENTED / NOT QUALIFIED**. This document does not claim a native GAMMA integration.

## Verified existing inputs

- Optional Demo branch PR #1173: `v3-spike/kit/san-sim/reconcile_installed_enterprise_observed_https.py` produces a GET-only source-byte comparison receipt with a `presentation` projection, using three ONTAP phases BASELINE → DEGRADED → RESTORED.
- Offline `observed_source_timeline.html` reads a local JSON file. It is **not GAMMA** and cannot authenticate the file, the server, or the bytes.
- Enterprise Evidence HTTP receiver is separately pinned at `3154f39948172947d8bcae33abb981bcc6f05613`; do not modify or redeploy Enterprise to accommodate Demo.
- Joint OCI POST-once/GET-only/restart test #51828865053 PASS; Chromium browser runs #51833561369 and #51834362603 PASS. Focused UI CI #51835619123 and #51836783415 PASS. These are **not** native GAMMA readback qualification.
- The canonical architecture document `docs/ARCHITECTURE-AND-BOUNDARIES.md` assigns user-facing Run/evidence inspection to Portal/Command Center, forbids direct DB access, and requires explicit provenance.

## Branch divergence verified — do not splice into wrong UI

- On branch `feat/gamma-convergence-1152-20261223-121333`, `app/portal/main.py` renders a distinct `Operations Command Center` root page. Its Run entry is `#run-detail-id` / `#run-detail-open` and it loads `/assets/portal-run-link.js`. It **does not** contain `#overview-content` or `#overview-persisted`. This is a separate UI lineage from the KEEP GAMMA browser test. The browser test selectors must **not** be assumed to apply to this branch.
- Consequently the exact GAMMA deployment target and current Run-detail frontend need to be identified before implementation. Inspect `/assets/portal-run-link.js` route registration and source on the chosen integration SHA, as well as `#overview-content` implementation on the KEEP branch. Do not mount an ONTAP panel into a mismatched template or claim integration merely from a read-only HTML page.
- This discrepancy is an explicit **integration blocker for source selection**, not a reason to block existing qualified Demo/Enterprise exchange. No new Enterprise dependency is authorized.

## Exact Run-detail controller inspected — authorization gate is currently closed

On `feat/gamma-convergence-1152-20261223-121333`, source `app/portal/acme_run_detail.py` explicitly states that an internal Core bearer **does not authorize viewer tenant access**. `_project()` returns a constant `_unqualified_run()` with `TENANT_ACL_NOT_QUALIFIED` even for a valid four-field Core Run identity. `app/portal/portal_run_link_client.js` exchanges a one-time token but deliberately does **not** navigate on HTTP 2xx because no positive server-derived exact-Run actor+tenant ACL exists. The real Run detail route therefore cannot be treated as an authorized ONTAP Evidence host today.

**Implementation prerequisite:** qualify an independently authenticated viewer identity and exact actor+tenant+Run read permission in the existing Portal/Core authorization contract. Preserve fail-closed behavior until a security-reviewed positive server-side ACL exists. Demo must never weaken `_project`, infer ACL from an internal bearer, inject tenant identity from a JSON fixture, or expose Enterprise Evidence bytes through a browser token. Once qualified, mount a read-only Demo source projection as a separately labeled subpanel of the authorized Run detail; negative cross-tenant/foreign-Run tests are mandatory.

This is a concrete code-level dependency, not a claim that the currently blocked Run-detail journey is usable. It does not block the separately qualified offline source-only UI or joined OCI readback.

## Minimal native integration contract (proposed)

1. **Owner:** existing GAMMA Run-detail/Evidence UI component and its authorized read model. Discover the actual source path, API and auth guard on the current GAMMA branch before implementation; do not copy the standalone HTML into the Enterprise image.
2. **Data source:** Demo extension reads independently through its own scoped HTTPS service identity and produces a server-side **read-only** projection. Never send HMAC secret, bearer token, raw receiver credentials, or unrestricted source bytes to the browser. Do not have the browser fetch Enterprise Evidence directly.
3. **Scope:** authorize the viewer's tenant and Core Run on the GAMMA side **before** exposing the projection. Reject missing/foreign Run, wrong tenant, duplicates, partial phases, mismatched source SHA, and stale or untrusted receipts. Do not trust tenant/Run supplied by a local JSON file as authorization.
4. **Presentation:** render three ordered phases, source IDs/digests, timestamps only when backed by the authoritative contract, and explicit status labels: `source-only compared` vs `provenance not qualified`, `GAMMA readback not qualified`, `incident not admitted`, `AI diagnosis not qualified`, `action not executed`, `production not authorized by this receipt`.
5. **Synthetic fixture:** show a persistent prominent **DONNÉES SYNTHÉTIQUES** marker on all fixture-derived data; never reuse fixture evidence in an authenticated production Run. Fail closed if fixture origin is ambiguous.
6. **Architecture:** optional Demo OCI adapts to the existing Enterprise APIs; no Enterprise image dependency on Demo, Enterprise database write, new Enterprise endpoint, or Enterprise redeployment.
7. **Isolation:** clear previous Run data immediately when viewer changes Run/tenant or validation fails. No cached cross-tenant receipts, no fabricated incident/AI/worker status.

## Acceptance gates (all pending)

- Identify and cite exact GAMMA source files and current branch owner; establish the existing read-only Run/Evidence component API and authorization tests.
- Integrate the server-side Demo read model behind the existing GAMMA read API; verify zero writes on GET-only reconciliation.
- Exercise authenticated same-tenant/Run success and foreign-tenant/Run, missing, duplicate, stale, forged-AI-status, synthetic-origin and restart negatives.
- Capture actual GAMMA screenshots at 1920×1080 and 1440×900, not the standalone offline HTML.
- Preserve exact source/commit SHA, CI run/job, artifact SHA and explicit `GAMMA_READBACK_QUALIFIED` status only after end-to-end authorization/readback passes.

## Verified GAMMA cockpit entry point and safe optional delivery

Source inspection on `feat/gamma-convergence-1152-20261223-121333` confirms that `app/portal/main.py` renders the `Operations Command Center` home page with a navigation bar containing existing synthetic routes `/demo/acme-impact` and `/demo/explore-story`. The same page contains `#run-detail-id`, `#run-detail-open` and loads `/assets/portal-run-link.js`. This is the concrete **desktop cockpit entry point**, not the KEEP `#overview-content` lineage.

**Safe incremental path:** deliver the ONTAP offline walkthrough as an explicitly labelled **optional Demo-owned page or asset** and add a cockpit navigation link only when that optional asset is installed. It must remain distinct from `/runs/{rid}` and the disabled `/api/portal/run-session` flow. A navigation link is not evidence of Enterprise readback, and must not silently ship synthetic fixture data in the Enterprise image. A missing Demo extension must leave the Enterprise cockpit operational, with no broken mandatory dependency.

**Implementation ownership:** confirm the actual deployed cockpit image/branch and optional Demo asset routing before wiring a link; `app/portal/main.py` on this historical GAMMA branch is evidence of an available entry point, **not** evidence that this branch is the current production deployment. Do not edit the Enterprise runtime to serve Demo assets until the independent extension delivery contract is agreed.

**Authorization remains closed:** `app/portal/acme_run_detail.py` returns `TENANT_ACL_NOT_QUALIFIED` and `portal_run_link_client.js` refuses navigation even on HTTP 2xx. Do not bypass these protections to display ONTAP receipts.

## Installed OCI GAMMA provenance — verified by operator, 25 December 2026

The actual installed container is `v3-lab-enterprise-gamma-1`, image ID `sha256:fd2a0c16593cda397c8fd29149447a146469c0361320dbbda83d3c9a24f47713`, bound to host `127.0.0.1:18080`. Operator HTTP checks: `GET /` 200; `/demo/acme-impact`, `/demo/explore-story` and `/assets/portal-run-link.js` each 404. The root title is `GAMMA V3 — synthetic vertical operator`; process `python /lab/gamma-container.py`. The image has no OCI labels. The only Docker mount is `/audit`, not a mounted UI asset. `HEAD /` returned 501 (unsupported by this Python HTTP handler), not a service outage.

The installed source family is **`v3-spike/kit/gamma-container.py`** with HTML **`v3-spike/vertical/operator.html`**, copied into the image by **`v3-spike/kit/gamma-enterprise.Dockerfile`**. The Dockerfile copies `v3-spike/vertical` to `/lab/vertical`, and the container runs `/lab/gamma-container.py`. This is distinct from the historical `app/portal/main.py` cockpit: its synthetic routes are not present in the installed service. The operator's file listing shows `/lab/gamma-container.py` (7085 bytes, Dec 11) and `/lab/vertical`. These facts identify the runtime *source family*, but do not by themselves establish the exact Git source commit used to build the installed image.

**Deployment decision:** do not edit or rebuild Enterprise solely to add a Demo link. The optional Demo-owned `serve_optional_ontap_walkthrough.py` serves `/launch` and the ONTAP page on loopback. `--cockpit-url` may point back to the existing HTTPS cockpit for operator navigation. There is **no inbound link from installed GAMMA yet**; achieving one requires a separately approved integration mechanism and its deployment evidence, without adding an Enterprise dependency on Demo. A link from Demo back to GAMMA is not equivalent to native GAMMA integration.

**Qualification scope:** operator verified five real-loopback HTTP tests on `10c42266b6cc27a2d923b5f5b050f96407e4b4f7` (5/5 PASS, 2.064s). This does not qualify browser navigation through a remote SSH tunnel, native GAMMA, or authenticated Enterprise readback.

## Optional OCI packaging (not yet qualified on operator host)

`v3-spike/kit/san-sim/ontap-demo-optional.Dockerfile` and `compose.ontap-demo-optional.yml` package the **standalone synthetic ONTAP timeline only** as a separate Python image, without an Enterprise image, network, volume, service or runtime dependency. The initial Linux `network_mode: host` packaging failed to expose the listener to the Ubuntu host despite the container remaining running, consistent with rootless Docker network isolation (not yet independently proven). The corrected Compose uses a default isolated container network, binds Python to `0.0.0.0` *inside that container only*, and publishes `127.0.0.1:18773:18773` on the host. The standalone Python default remains `127.0.0.1`. The container runs as UID/GID 65534, with read-only root filesystem, all Linux capabilities dropped, and no privilege escalation.

From repository root, after stopping any manually started listener on 18773:

```sh
docker compose -f v3-spike/kit/san-sim/compose.ontap-demo-optional.yml up --build -d
curl -fsS http://127.0.0.1:18773/healthz
curl -fsS -o /dev/null -w '%{http_code}\\n' http://127.0.0.1:18773/launch
docker compose -f v3-spike/kit/san-sim/compose.ontap-demo-optional.yml down
```

The initial OCI image **built successfully** on Ubuntu at `7ffbfd1b77e1`, and the container stayed `running`, logging `OPTIONAL_DEMO_ONLY http://127.0.0.1:18773/`, but host `curl` failed with connection refused (`HTTP 000`). The revised port-published Compose is **not yet tested**. This image is **not** the complete Demo OCI distribution and is not wired into the installed GAMMA cockpit. No Enterprise restart or rebuild is required.

## Operator qualification of corrected optional OCI — 25 December 2026

At exact Git SHA `4a691f55b58b5e1e1d88def0f9b9b22c9d0449ce`, the Ubuntu operator rebuilt and recreated the independent `san-sim-ontap-demo-optional-1` container using `compose.ontap-demo-optional.yml`. Docker confirmed `127.0.0.1:18773->18773/tcp`. Initial immediate host requests produced `curl: (52) Empty reply from server`; subsequent checks confirmed that the container remained running with `RestartCount=0`, no Docker error and log `OPTIONAL_DEMO_ONLY bind=0.0.0.0:18773`. Python `urlopen` **inside** the container returned `GET /healthz = 200` with `{"state":"OPTIONAL_DEMO_ONLY","enterprise_connected":false}` and `GET /launch = 200`. Host `curl --noproxy '*' -v` then returned **HTTP/1.0 200 OK** on `/healthz` with `Cache-Control: no-store`, `X-Frame-Options: DENY` and CSP. Thus corrected OCI loopback access is **operator-verified PASS**; the transient initial empty reply is recorded, not silently erased. Host `/launch` has not been separately evidenced as 200 in the final check (only container-side). No native GAMMA integration, Enterprise readback or production admission is claimed.

## Installed optional OCI browser acceptance (pending operator execution)

`v3-spike/kit/san-sim/qualify_optional_ontap_oci_chromium.py` drives Chromium against the **running** host-loopback service `http://127.0.0.1:18773`, not a local `file://` timeline. It visits `/launch`, follows the Demo ONTAP link, uploads the synthetic JSON **from the operator's disk** (the server must not expose JSON files), checks the three phases, three telemetry metrics, eight nonqualification flags, degraded/restored path explanation, overflow and JavaScript errors, and captures both desktop sizes. The test only accepts the exact loopback origin. Run after building the optional OCI and generating `ui_synthetic_ontap_operator_bundle.json`:

```sh
cd v3-spike/kit/san-sim
python make_synthetic_ontap_operator_bundle.py
python qualify_optional_ontap_oci_chromium.py
```

The Ubuntu operator **executed and passed** this test at exact Git SHA `bc025ec56e05d91483b540cab88071974f785087`: `OPTIONAL_OCI_HTTP_CHROMIUM_PASS`, viewports `1920x1080` and `1440x900`, `synthetic_fixture_only=true`, `enterprise_connected=false`, `gamma_integration_qualified=false`. The operator generated `ui_synthetic_source_only_receipt.json` and `ui_synthetic_ontap_operator_bundle.json` immediately before testing. Screenshots were written on the Ubuntu server under `timeline-screenshots/`; they have not been independently reviewed or uploaded as CI artifacts. It qualifies neither native GAMMA integration nor Enterprise readback. Its screenshots are synthetic and must not be presented as production evidence.

## CI gate for optional OCI (pending)

The dedicated `.github/workflows/v3-demo-ontap-optional-oci.yml` workflow now builds and starts the optional container, checks host-loopback `/healthz`, `/launch`, `/`, denial of JSON and writes, then runs the real OCI HTTP Chromium walkthrough at 1920×1080 and 1440×900. It uploads `oci-ontap-*.png` screenshots and tears down the optional service even after failure. The first workflow run `51852695373` was observed **queued** on `3531c49cb814`; this later workflow update requires a new exact-head CI result. A successful local Ubuntu browser run at `bc025ec56e05` is separate from GitHub Actions qualification.

## Optional outbound GAMMA navigation via Compose

The optional Demo Compose file accepts `AIOPS_DEMO_GAMMA_HTTPS_ORIGIN` **only** to display an outbound cockpit hyperlink on `/launch`. The server validates an HTTPS origin without credentials, path, query or fragment. No reverse link from GAMMA, no Enterprise API call, no authentication, no tenant/Run authorization and no image rebuild are implied. The variable is optional and defaults to empty.

```sh
# Example only: replace with the actual reachable HTTPS origin of GAMMA.
AIOPS_DEMO_GAMMA_HTTPS_ORIGIN=https://gamma.example.org \
  docker compose -f v3-spike/kit/san-sim/compose.ontap-demo-optional.yml up -d --force-recreate
```

This feature has been committed but **has not yet been operator-qualified** on the installed OCI. In particular, the currently observed GAMMA service was accessed through HTTP on loopback; do not substitute that URL because the launcher intentionally requires HTTPS.

## Navigation boundary regression checks

The focused HTTP suite now includes CLI rejection tests for HTTP cockpit URLs, embedded credentials, non-root paths, query strings, fragments, non-HTTPS schemes, and privileged listening ports. Run `python -m unittest -v test_serve_optional_ontap_walkthrough.py` from `v3-spike/kit/san-sim`. Ubuntu operator executed `python -m unittest -v test_serve_optional_ontap_walkthrough.py` at exact SHA `c0b80def9c1e316bab39139c45b6b719eb664ec4`: **7/7 PASS in 2.649s** (25 Dec 2026 21:56 UTC). This qualifies the local CLI validation and HTTP route boundary, not the optional Compose link in the running OCI or GitHub Actions. The optional Compose link remains an outbound navigation feature only, not native GAMMA integration.

## Compose YAML regression and validation

The opt-in GAMMA navigation Compose change initially contained literal `\\n` sequences in YAML comments, potentially commenting out the `command` override. Corrected at `d9f9e99ebcea`. This was **not covered** by the prior seven Python HTTP tests. Validate the effective Compose configuration before recreating the optional service:

```sh
docker compose -f v3-spike/kit/san-sim/compose.ontap-demo-optional.yml config --format json \
  | python3 -c 'import json,sys; c=json.load(sys.stdin)["services"]["ontap-demo-optional"]["command"]; assert c[:4]==["--bind-host","0.0.0.0","--port","18773"] and c[4]=="--cockpit-url" and c[5]==""; print("OPTIONAL_DEMO_COMPOSE_COMMAND_PASS")'
```

This tests the unconfigured default only; an explicitly configured HTTPS GAMMA origin still requires separate validation. Ubuntu operator verified the effective Compose command on exact SHA `8539ff6ae9f643d7cf5e9d925a79756b4299c258` with `docker compose -f compose.ontap-demo-optional.yml config --format json` from `v3-spike/kit/san-sim`: **`OPTIONAL_DEMO_COMPOSE_COMMAND_PASS`**. This confirms YAML parsing and the default command only; it does not confirm container recreation or an HTTPS GAMMA link. No Enterprise change is required.

## Optional OCI launcher integration acceptance (not yet run)

`v3-spike/kit/san-sim/qualify_optional_ontap_gamma_navigation.py` validates the **running** optional Demo OCI's `/launch` link using `https://gamma.example.org` as a deliberately non-operational placeholder. It does **not** make a request to GAMMA, read Enterprise data, or validate any Enterprise integration. It checks the effective Compose command, recreates **only the optional Demo service** with the test URL, checks that the outbound link and synthetic-only warnings appear, then restores the default unconfigured service in `finally` and verifies the link disappears. It requires the optional image to be already built and Docker access; it does recreate the optional container twice. Do not run during a live presentation.

```sh
cd v3-spike/kit/san-sim
python qualify_optional_ontap_gamma_navigation.py
```

Expected receipts: `OPTIONAL_DEMO_GAMMA_OUTBOUND_LINK_PASS` and `OPTIONAL_DEMO_DEFAULT_RESTORED_PASS`. Ubuntu operator executed this test on exact SHA `3d5fdab5932eb00bf36645a737520f3ddefaf268`: **`OPTIONAL_DEMO_GAMMA_OUTBOUND_LINK_PASS`** and **`OPTIONAL_DEMO_DEFAULT_RESTORED_PASS`**. This confirms the reversible optional OCI navigation link using the synthetic HTTPS origin, **not** a real GAMMA connection. CI remains separately unconfirmed. If service restoration fails, investigate before presenting Demo; do not infer success from the first receipt alone.

## Automated acceptance coverage after local operator proofs

The optional OCI CI workflow now checks the **effective** default Compose command (not merely YAML syntax), verifies the host-loopback HTTP boundary, runs `qualify_optional_ontap_gamma_navigation.py` to exercise and restore the synthetic HTTPS outbound link, and finally runs Chromium against the running optional OCI with screenshot artifacts. These steps reuse the already operator-proven checks rather than inventing a second Enterprise integration. This CI change at `c1910a0191b8` is **pending runner execution**. Do not equate the queued workflow with a passing CI gate.

Enterprise authorization remains a separate dependency: on PR #1162 `app/portal/acme_run_detail.py` still deliberately returns `503 TENANT_ACL_NOT_QUALIFIED` rather than disclosing Run details through a shared viewer bearer. PR #1168's observed-source receiver qualifies source exchange only. The optional Demo must not override these controls.

## Avoid duplication

Do not rerun joined Enterprise/Demo OCI tests merely for presentation changes. Reuse the qualified source-only projection and the existing GAMMA component after its exact path is confirmed. Do not merge this design document as evidence of implementation.

## Local desktop qualification update

Operator terminal evidence on `srv-unu-07`: 26 Python tests passed on `c39604a2182a01fe8a73c1060f8134578a1d86a1`; separately, Chromium on `b12264389b776d61de50d2a4833ab2feca14cf1c` returned `CHROMIUM_OFFLINE_UI_PASS` at 1920×1080 and 1440×900. Same-file bundle re-selection is now functional. Synthetic fixture only; native GAMMA integration remains pending. See PR #1173 comment 8075897067. No Enterprise rebuild or restart was needed.

For the next functional increment, expose a clearly separate optional Demo entry from the existing desktop cockpit, using the existing offline operator walkthrough. This must not depend on the blocked authenticated Run-detail route or imply native Evidence authorization. Identify the deployed GAMMA entry point and Demo asset delivery mechanism before changing application code.
