# Read-only ONTAP evidence timeline (Demo extension)

Open `v3-spike/kit/san-sim/observed_source_timeline.html` in a desktop browser. It runs offline and does not contact Enterprise or GAMMA.

1. Complete the authorized HTTPS POST-once and independent GET verification against the installed Enterprise Evidence receiver.
2. Run `reconcile_installed_enterprise_observed_https.py` with the independently authorized tenant, canonical Core Run and short-lived service token. This entrypoint is **GET-only** and emits JSON containing `presentation`.
3. Save the JSON output locally and select it using the HTML page's file input. The page renders BASELINE → DEGRADED → RESTORED, external identities, original packet SHA-256, tenant/Run and explicit qualification indicators.

The page rejects malformed/partial/foreign-shaped receipts and avoids HTML injection by using `textContent`. The user chooses a local file; no browser storage, remote calls or Enterprise writes are performed.

**Qualification boundary:** This is a standalone Demo read-only visual consumer, **not GAMMA**. It does not claim a canonical incident, diagnostic AI result, authenticated full provenance, action execution, or production readiness. An actual GAMMA integration needs an independently authorized server-side read model and tenant/Run isolation tests; never expose service bearer tokens to the browser. The prior joined OCI qualification is scoped to its exact source SHA and does not automatically validate this new HTML.

## Latest symptom selection on a single receipt

The two reported Ubuntu assertions referenced older source markers. At b2a4d308d449965439b8bc82c07d912b5f33fd9c the 26 tests in test_observed_source_timeline and test_ontap_path_symptoms passed with Python 3.12.16. The original failing checkout was unspecified.

For a single receipt, concurrent symptom imports used to share the same receipt generation. Now each selection also has its own sequence number. Only the latest selection may display telemetry or report an error. The browser test holds an earlier read pending while a newer import completes, then releases the earlier success or parse failure.

Local check with Node 24.24.0 and a minimal DOM harness reproduced stale telemetry after a later rejection before the change. Both cases passed after the change, along with the same 26 tests. Browser execution is delegated to the Chromium workflow at 1920×1080, 1600×1000 and 1440×900. This check uses synthetic fixtures only.
