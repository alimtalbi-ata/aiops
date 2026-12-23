# Named E17 recovery LAB

Baseline receiver: `42fbc3a8b87539f456ac6100481e14028db5002e`. Signed Enterprise producer: `628ff586c1acfba02b197a5f92c9bfa1ce9cb930`, run `51316178003`.

Reuse `named_e17_runtime_ci.py`, `named_e17_native_readback.py`, `e17_pg_restore.py` and `e17_temporal_restore.py`. Recovery must be explicitly opted in after native reconciliation and console captures, before teardown. Preserve existing historical admission guards. New admission must bind exact branch, producer, hosted rootless daemon, private root and project; no protected hosts or ports.

Acceptance gates (all NOT_RUN on this branch):

- Named episode and comparison run, owned Evidence, verified action receipt and native reconciliation.
- Stop all application writers; restore the complete named application schema into a fresh isolated volume; compare row and schema fingerprints and native episode readback.
- Stop Temporal server before snapshot; restore persistence and visibility databases; compare logical schemas and row fingerprints.
- Read restored history with the pinned SDK image, without starting an activity worker; compare exact canonical native projection.
- Reject wrong backup digest and nonempty destination; clean all owned resources before publishing PASS.

The existing historical Temporal reader accepts a different report/probe interface. Do not fabricate historical receipts or bypass the application quiescence gate. No claim of atomic multi-store recovery, Learn recovery, destination API recovery or production authorization. L4 HOLD / production DENY.

## Implementation and campaign tracking — 2026-12-23

- PostgreSQL runtime hook: `4d755bf9`.
- Native Temporal restore adapter: `f6fb2837`; runtime hook: `9067a8e2`.
- Recovery console guard: `83f96032`.
- Dual restore workflow: `b6d7f54d`.
- PostgreSQL-only campaign: [51383394929](https://github.com/alimtalbi-ata/aiops/actions/runs/51383394929), previously queued.
- Dual restore campaign: [51384797869](https://github.com/alimtalbi-ata/aiops/actions/runs/51384797869), pending at observation.

Neither physical restore is qualified by this implementation record. No atomic multi-store recovery, destination API, Learn or production authorization is claimed.
