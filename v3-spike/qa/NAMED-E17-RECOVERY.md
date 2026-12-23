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

## Independent archive verification

Run 51383394929, artifact 17686347288: local Python ZIP CRC clean, 15 entries, SHA256 `6e2f430756805e2d1f8335105eb36d527292e5392577ca539ca8a2dc00c782ff`. Named PG receipt PASS, 20 tables, 150 rows, 10 evidence refs, 2 runs, 52575 backup bytes. Original RUN-170F813879C15106; comparison RUN-09E95654657D501E. Overall workflow FAIL at step 23 (`KeyError: incident_845`); correction 83f96032 awaits CI validation. Temporal and destination API NOT_RUN; atomic recovery false; production false. Archive audit verifies receipt integrity, not an independent physical restore.

## Dedicated persistence campaign

Run [51384797869](https://github.com/alimtalbi-ata/aiops/actions/runs/51384797869) failed before restoration at native n8n owner login (HTTP 404). The dedicated recovery profile now returns after PostgreSQL and Temporal recovery, before optional console journeys (ef6632d4). Workflow 247c74c7 separates the multiconsole verdict; it does not qualify n8n. Physical campaign [51397086899](https://github.com/alimtalbi-ata/aiops/actions/runs/51397086899) was queued at last inspection.

Temporal admission now rejects incomplete PostgreSQL receipts before Compose mutation (d993f735). Five negative subcases are covered by e0cd9242 and contract workflow 1e27115c; [51398557498](https://github.com/alimtalbi-ata/aiops/actions/runs/51398557498) was queued at last inspection. These are implementation claims, not successful execution evidence. Destination API, Learn, atomic multistore recovery and production authorization remain unqualified.
