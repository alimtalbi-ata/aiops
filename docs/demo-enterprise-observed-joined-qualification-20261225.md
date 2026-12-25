# Demo → installed Enterprise Evidence: qualification gate

Status: **NOT QUALIFIED AS A JOINED OCI INTEGRATION**. This document does not
authorize production, assert GAMMA readback, or establish full provenance.

## Already demonstrated separately

- Enterprise receiver PR #1168, head `3154f399`: OCI signed HTTP +
  PostgreSQL qualification workflow #51813467585 SUCCESS. The receiver is
  optional, disabled by default, and uses separate restricted DB identities.
- Demo convergence PR #1173, head `8bea197f`: focused workflow
  #51825432915 SUCCESS. The adapter rejects non-HTTPS origins, redirects,
  missing independent authorization, foreign responses and tampered bytes.
- The Demo probe is **not** executed automatically in the focused workflow.

## Actual joined qualification (still required)

1. Deploy the unmodified Enterprise Evidence OCI image with its optional
   receiver explicitly enabled and PostgreSQL migration/roles installed.
   Provision a disposable tenant and Core Run **in Enterprise**, independently
   of Demo. Keep the receiver disabled in normal deployments.
2. Expose Evidence through a disposable trusted HTTPS endpoint. The receiver's
   existing OCI workflow uses HTTP loopback; **do not** relax the Demo adapter's
   HTTPS restriction or turn off certificate verification.
3. Issue a short-lived service token from Enterprise secret management,
   scoped to the authorized tenant. Do not copy the Enterprise signing secret
   into Demo or CI logs. Provide the token via protected secret injection.
4. Only for the disposable qualification Run, invoke the opt-in probe from
   `v3-spike/kit/san-sim` with these variables:
   `AIOPS_DEMO_OBSERVED_PROBE_EXPLICIT_WRITE=YES`,
   `AIOPS_DEMO_OBSERVED_ENTERPRISE_HTTPS_ORIGIN`,
   `AIOPS_DEMO_OBSERVED_ENTERPRISE_SERVICE_TOKEN`,
   `AIOPS_DEMO_OBSERVED_AUTHORIZED_TENANT`,
   `AIOPS_DEMO_OBSERVED_AUTHORIZED_CORE_RUN`.
   Execute `python3 probe_installed_enterprise_observed_https.py`.
5. Expect 3 source packet writes, 3 independent source GETs, then 3
   reconciliation GETs with a fresh adapter. Capture server-side write counts
   and PostgreSQL evidence rows. **Do not rerun the probe** after an uncertain
   POST outcome: reconcile using GET-only tools instead.
6. Restart Evidence OCI, issue a fresh valid token if needed, and run
   `python3 reconcile_installed_enterprise_observed_https.py` with the same
   HTTPS origin, tenant and Core Run variables. This executable has no submit
   method and performs **GET-only** reconciliation of the same three external
   IDs. Compare all original SHA-256 values and confirm zero additional writes.
   Do not rerun the write probe after restart.
7. Test a foreign tenant/Run and a tampered source in the installed environment.
   Record exact OCI digest, source commit, workflow/job URLs, DB schema version,
   TLS certificate chain, three SHA-256 values, and redacted results.

## Acceptance

Only report `SOURCE_BYTES_VERIFIED_ONLY` if every original source byte and
digest matches after independent readback. Full provenance envelope, server
authentication qualification, GAMMA integration and production admission remain
separate gates. The probe's local `authorized=True` is a declaration supplied
by an independently authorized operator; **it is not Enterprise authorization
by itself**. Enterprise must enforce its own signed identity and Run ownership.

Never call the separate-branch green workflows a joined end-to-end PASS.
