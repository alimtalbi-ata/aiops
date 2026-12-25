# GAMMA / ONTAP — navigation LAB source

The optional Storage LAB navigation opens a standalone ONTAP timeline from
GAMMA. The native SAN/NAS receipt reader remains unchanged. The HTML is an exact
copy of the qualified Demo source at commit
`a3d69e2f3a2d8cc8199c1f1df8507ab3688b666f`, blob
`5754fbf772986b049ced2bb139b38f00db4b1a47` (PR #1173).
The QA JSON is the output of that commit's
`make_synthetic_ontap_operator_bundle.py`, explicitly synthetic.

The server allows only the exact GET path `/observed_source_timeline.html`;
existing normal/container/historical boundary rules remain in effect, with
that single read-only page added to the historical allowlist. No arbitrary
static directory, service connection, new action, Core write, or Demo runtime
dependency is introduced.

## Qualification

From repository root, the HTTP-only check requires no Playwright or Chromium.
For desktop qualification, install Playwright in the active Python environment:

```bash
python3 v3-spike/qa/gamma_ontap_navigation.py --http-only
python3 -m pip install playwright==1.58.0
python3 -m playwright install chromium
python3 v3-spike/qa/gamma_ontap_navigation.py
```

Source HTTP tests cover route bytes, response headers, operator navigation
anchor, rejection of query paths and POST, and hostile Origin in guarded
handlers. They passed in the isolated LAB. JS syntax checks passed for both
HTML files. The desktop browser test checks popup navigation, empty state,
synthetic import with three phases (2/1/2 paths), restored path count, horizontal overflow, foreign Run rejection and
return to the GAMMA reader (1920x1080, 1600x1000 and 1440x900). A dedicated job in the
existing source POC workflow exercises this without launching Docker. The Ubuntu operator result is recorded below.

This is source LAB only, not an installed OCI qualification, not an authenticated
Evidence readback, not a physical storage test, and not production authorization.
The parent Enterprise OCI is not modified or deployed by this change.

## Synchronization with Demo #1173

The previous copy could show data from a superseded symptom file on the same receipt. A local Node harness reproduced the stale completion and passed both success and failure orderings with the synchronized page. The QA fixture matches the Demo generator output byte for byte. The source HTTP check returned GAMMA_ONTAP_SOURCE_HTTP_PASS for the synchronized page across all three handlers. The GAMMA popup was exercised separately from the standalone Demo.

## Ubuntu acceptance on 2026-12-26 (Paris)

The operator supplied the terminal output for [3cc46fd13d](https://github.com/alimtalbi-ata/aiops/commit/3cc46fd13d059ff2fc2a53bd722fc1c427373836) after running `python3 v3-spike/qa/gamma_ontap_navigation.py` from the repository root. Result: `GAMMA_ONTAP_SOURCE_HTTP_CHROMIUM_PASS`.

Chromium completed the GAMMA Storage LAB → ONTAP popup → GAMMA reader path at 1920×1080, 1600×1000 and 1440×900. The synthetic bundle showed 2/1/2 active paths. A foreign Run cleared the display. The HTTP checks accepted the exact page and rejected the unexpected query, direct operator file access, POST and disallowed origins where applicable. The 403 and 404 responses were expected.

The result reported `synthetic_fixture_only=true`, `installed_oci_qualified=false`, `gamma_integration_qualified=false` and `production_authorized=false`. [Source CI](https://github.com/alimtalbi-ata/aiops/actions/runs/51861016510) and the [separate Demo OCI check](https://github.com/alimtalbi-ata/aiops/actions/runs/51860976095) were queued when recorded.
