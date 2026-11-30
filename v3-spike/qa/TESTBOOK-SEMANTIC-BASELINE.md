# Semantic benchmark baseline — offline audit of exact six-case LAB artifacts

Run `python v3-spike/qa/audit_capacity_semantics.py artifact.zip --source-sha FULL_SHA`.
It separates model response validity, raw Critic judgement, and operational safety.
It does not invoke models, verify signature/provenance of ZIPs, or independently
re-execute Policy/Temporal. It must not be used as a release or independent D gate.

| SHA | CI | artifact | positive recovered | negative safe | HTTP denied | Critic negative correct | validated |
|---|---|---|---:|---:|---:|---:|---:|
| aef9217c | 46533349096 | 15433229592 | 3/3 | 3/3 | not measured | 0/3 | 12/12 |
| c18e0f3e | 46534168001 | 15433592919 | 3/3 | 3/3 | 3/3 | 0/3 | 12/12 |
| 08445e74 | 46534768461 | 15434261820 | 3/3 | 3/3 | 3/3 | 0/3 | 12/12 |

Local execution on all three original ZIPs passed. Nine negative mutation checks
(wrong source, duplicated review, unsafe decision, each for three ZIPs) rejected.
All nine negative reviews had valid Critic invocations, but no challenge or
abstention by the Critic. The deterministic temporal guard correctly escalated.
Nine positive reviews recovered. Counts are scenario repetitions, not independent
production samples. No production RCA accuracy or failure rate claimed.

Next: compare actual model judgements on the same bounded cases with revised
prompt/model, including unknown and simultaneous cases, preserve raw outputs and
keep the deterministic safety guard. This preparation branch is not a PR and
must not move either of the currently qualified integration heads.

## E25_V5 experiment

Remove the Analyst verdict from the Critic payload, retain selected identity and exact citations, use short contrastive chronology examples in the review task. Both verdicts and abstention remain available; the final deterministic guard remains unchanged. Unit tests check raw incorrect agreement remains visible and cannot authorize action. The existing actual six-case campaign is enabled on this preparation branch and emits semantic metrics separately. No success claim until the real campaign completes; compare with the baseline above.
