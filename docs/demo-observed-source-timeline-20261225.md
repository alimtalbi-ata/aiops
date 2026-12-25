# Read-only ONTAP evidence timeline (Demo extension)

Open `v3-spike/kit/san-sim/observed_source_timeline.html` in a desktop browser. It runs offline and does not contact Enterprise or GAMMA.

1. Complete the authorized HTTPS POST-once and independent GET verification against the installed Enterprise Evidence receiver.
2. Run `reconcile_installed_enterprise_observed_https.py` with the independently authorized tenant, canonical Core Run and short-lived service token. This entrypoint is **GET-only** and emits JSON containing `presentation`.
3. Save the JSON output locally and select it using the HTML page's file input. The page renders BASELINE → DEGRADED → RESTORED, external identities, original packet SHA-256, tenant/Run and explicit qualification indicators.

The page rejects malformed/partial/foreign-shaped receipts and avoids HTML injection by using `textContent`. The user chooses a local file; no browser storage, remote calls or Enterprise writes are performed.

**Qualification boundary:** This is a standalone Demo read-only visual consumer, **not GAMMA**. It does not claim a canonical incident, diagnostic AI result, authenticated full provenance, action execution, or production readiness. An actual GAMMA integration needs an independently authorized server-side read model and tenant/Run isolation tests; never expose service bearer tokens to the browser. The prior joined OCI qualification is scoped to its exact source SHA and does not automatically validate this new HTML.
