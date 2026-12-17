# HTTP POC release acceptance

Reference CENTRAL: f321719e5c5797d2ef3b288d130a15c865ca2400. PR #1011 merged. Candidate CI: 12 workflows successful, 18 jobs successful, 2 skipped. Post-merge CI not attested; tree identity not available through connector.

## Required acceptance on one immutable candidate

| Gate | Required evidence | Status |
|---|---|---|
| OCI cold install | image digests, clean install, health | historical PASS only |
| Desktop journey | 1440x900 Chromium screenshots, incident selection, review, admission, submission, receipt, Verify | NOT_ATTESTED complete |
| Same incident AI | actual Analyst and Critic invocation IDs, evidence IDs, plan digest | NOT_ATTESTED positive chain |
| Worker | one execution, authenticated receipt, replay rejected | historical PASS only |
| Verify | distinct fresh comparison run, recovered and not recovered | historical PASS only |
| Learn | durable record linked to original and comparison runs | NOT_ATTESTED |
| Restart | persisted receipts and audit readback | historical PASS only |

Record exact checkout SHA, OCI digests, incident/run IDs, model digests, token counts, latency, detection-to-verification time, attempt count, evidence hashes and screenshot manifest. Missing metrics must be null, never zero by default. Keep production authorization false. DNS is a parallel extension, not evidence for HTTP acceptance. L4 global HOLD.

Historical evidence: https://github.com/alimtalbi-ata/aiops/pull/1011#issuecomment-7256206449
