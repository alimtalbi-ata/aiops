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

## Ubuntu operator acceptance at a3d69e2f3a2d8cc8199c1f1df8507ab3688b666f

The operator supplied the terminal output from a detached checkout of [a3d69e2f3a](https://github.com/alimtalbi-ata/aiops/commit/a3d69e2f3a2d8cc8199c1f1df8507ab3688b666f). All 26 tests passed in 0.010 s. Both synthetic JSON files were generated. Chromium returned `CHROMIUM_OFFLINE_UI_PASS` after exercising catalogue navigation, phase selection and superseded symptom imports at 1920×1080, 1600×1000 and 1440×900. The result listed six local screenshots, one catalogue and one ONTAP view per size. The images were not independently reviewed.

Reproduce from the repository root with the Python environment activated and Playwright Chromium installed.

```bash
cd v3-spike/kit/san-sim &&
python -m unittest -v test_observed_source_timeline test_ontap_path_symptoms &&
python make_synthetic_ontap_operator_bundle.py &&
python qualify_observed_source_timeline_chromium.py
```

The result covers offline synthetic fixtures only (`catalog_navigation_qualified=true`, `synthetic_fixture_only=true`, `gamma_integration_qualified=false`). Separate checks for [Chromium CI](https://github.com/alimtalbi-ata/aiops/actions/runs/51860439643) and [optional OCI runtime](https://github.com/alimtalbi-ata/aiops/actions/runs/51860439659) were queued when this evidence was recorded. Native GAMMA navigation and the deployed OCI runtime require their own acceptance evidence.

## Optional OCI timeline identity

The Playwright check compares the actual timeline navigation response with the checked-out HTML at 1920×1080, 1600×1000 and 1440×900. It reports the HTML SHA-256 separately from image identity. A matching page alone cannot establish the image revision. The local HTTP handler with Playwright's request client accepted the expected bytes and rejected a mismatch against the previous GAMMA page. Docker and browser navigation remain separate CI checks.

From the san-sim directory with the matching optional OCI already serving loopback port 18773, run `python3 make_synthetic_ontap_operator_bundle.py && python3 qualify_optional_ontap_oci_chromium.py`. Expect `OPTIONAL_OCI_HTTP_CHROMIUM_PASS` and the three viewport sizes. For this revision the expected HTML SHA-256 is `2c8edd4c48fce0399494f47343e18711ff352839c3280274505f787eeda4217d`.

## Interactive Storage catalog · 2026-12-26

[Optional OCI #1173](https://github.com/alimtalbi-ata/aiops/commit/792837882dcd83b95068845cc08e9f4e86de9997) and [offline addon #1136](https://github.com/alimtalbi-ata/aiops/commit/5e4f81a5536d2019827efc27e186fb9f8975cb75) share the same catalog HTML (Git blob `7c7501e257215497c791600817ed83b5d5af6c85`) and playback module (`bff5478346729d867ec960fd9946bd97925a1837`). The OCI launcher links to `/storage`. The offline viewer serves the catalog at its root. The viewer simulates the model in browser memory and keeps local ONTAP archive imports separate from the model. There is no Docker control endpoint or automatic Enterprise request.

Local checks on these revisions:

- Node executed the real inline controller with a DOM fixture, selected all 42 scenarios, verified 18 catch-up paths, reset, filters and link visibility. The optional OCI branch also checked local archive rendering and rejection of altered data.
- Python passed 11 catalog/viewer tests on #1136 and 8 delivery tests on #1173.
- Both test packages started on loopback with an ephemeral test signature and rejected a changed playback module. The HTTP server started from the exact Dockerfile COPY set in a temporary directory. No image was built in that local check.
- [Offline packaging](https://github.com/alimtalbi-ata/aiops/actions/runs/51862528724), [Storage desktop](https://github.com/alimtalbi-ata/aiops/actions/runs/51862528695) and [optional OCI Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/51862532320) were queued when recorded. Verify the three desktop sizes on these revisions before claiming browser acceptance. Earlier ONTAP results cover the timeline only.

## Ubuntu Compose build and start · 2026-12-26

The operator supplied the BuildKit and Compose output for the detached checkout [792837882d](https://github.com/alimtalbi-ata/aiops/commit/792837882dcd83b95068845cc08e9f4e86de9997). Compose built `san-sim-ontap-demo-optional:latest` and reported `san-sim-ontap-demo-optional-1` started. The log shows the catalog, timeline, both storage models and the playback module copied into the image.

| Local build output | SHA-256 |
| --- | --- |
| Image manifest | `77f2a4ff1b96ca0a53511dd2988a07e51641eace625b0088d38d4aa9b71c397b` |
| Image config | `b26e72f9b95ba2f7babb204b1f5000b728199857e27199c935ac57a3a3f45977` |
| Manifest list | `50ec153eba458c08f5a1d196125b372cc4075d7a1d815163a3936f355fd32d27` |

These identifiers are specific to this build. The start event alone does not establish continued health or browser acceptance. From the same checkout and Python environment, verify the running service without rebuilding it.

```bash
cd v3-spike/kit/san-sim &&
curl --noproxy '*' -fsS http://127.0.0.1:18773/healthz &&
python3 make_synthetic_ontap_operator_bundle.py &&
python3 qualify_optional_ontap_oci_chromium.py
```

Look for `OPTIONAL_OCI_HTTP_CHROMIUM_PASS`. The browser exercises representative ONTAP, FlashBlade and PowerMax paths at all three viewport sizes. The full 42-case check is the separate Node controller test.

### Follow-up on 792837882d · startup failed

The next host GET to /healthz returned curl exit 7. The operator reported Docker state exited, exit code 1, OOMKilled false. Python raised PermissionError while loading /opt/ontap-demo/array-model.mjs before binding the port. The earlier Started event is not a successful deployment.

The Dockerfile now sets mode 0444 on the nine explicitly copied public files. It imports the application and reads the timeline as UID 65534 during the build. Compose checks /healthz on the container loopback. CI uses private checkout permissions on all three model modules, waits for health, then checks the published host port.

A temporary staging directory with Python 3.13 reproduced PermissionError on an unreadable array-model.mjs. Applying the declared modes made the import succeed. The Compose probe failed when stopped and passed when running. The catalog, array model and timeline matched the source over HTTP. This local test ran outside Docker. The subsequent Ubuntu check is recorded below.

### Ubuntu acceptance after the permissions fix · 2026-12-26

The operator reported a successful rebuild (2.3 s) and a healthy container (5.5 s) after the [permissions and readiness fix](https://github.com/alimtalbi-ata/aiops/commit/43b52ef730291e1c1d7a5a1aba85fc41c2d08d83). The host probe returned `OPTIONAL_DEMO_ONLY` with `enterprise_connected=false`. Chromium reported `OPTIONAL_OCI_HTTP_CHROMIUM_PASS` at 1920×1080, 1600×1000 and 1440×900.

The reported timeline SHA-256, `2c8edd4c48fce0399494f47343e18711ff352839c3280274505f787eeda4217d`, matches the repository HTML at 43b52ef730. This identifies the timeline bytes only. The runtime image digest was not supplied. The previous failed build's image identifiers do not apply to this result.

Scope: synthetic local playback with representative ONTAP, FlashBlade and PowerMax paths. The 42-scenario controller test is separate. Enterprise was disconnected and GAMMA integration remains unqualified. The [GitHub Actions check](https://github.com/alimtalbi-ata/aiops/actions/runs/51863097347) was queued when this operator result was recorded.
