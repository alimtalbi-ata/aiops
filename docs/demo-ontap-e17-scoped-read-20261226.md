# Optional Demo | ONTAP observations in a private E17 dossier

26 December 2026 · [PR #1176](https://github.com/alimtalbi-ata/aiops/pull/1176) builds on [#1173](https://github.com/alimtalbi-ata/aiops/pull/1173) at `759a3927edbe5ccc22e1a27e26e4526331d0050f`.

## Read path

A server may attach a synthetic `storage.block.ontap.path-loss` play to an existing E17 dossier. In the verified example, active paths go from 2 to 1 to 2. A path returning to service establishes neither business recovery nor the cause of the incident.

1. An independent server authority must already own the Run-to-tenant, incident and canonical context binding. It must provision the E17 read grant separately. Never derive either from a browser upload or a service credential.
2. The trusted provisioner initializes a dedicated private SQLite database with `ObservedPlayStore.initialize()`. Its `record` method takes a full server scope, the ownership store, original receipt, independently retained play digest and the ordered list of acknowledgements from a previously verified source exchange. For `publish_observed_sources_once` this list is `exchange["acknowledgements"]`. Attaching does not publish, grant access or admit an incident.
3. One immutable play is allowed per Run. Exact replay is idempotent. Explicit actor links are required. Open the attachment database in read-only mode for serving. Protect this database as private source material. A digest check alone cannot establish its origin.
4. The private host calls `read_ontap_dossier(request, run_id, scoped=scoped, owners=owners, grant_store=grants, plays=plays, adapter=adapter)`. E17 resolves the session, owner, grant and canonical context before and after the callback. The attachment lookup matches issuer, audience, subject, tenant, Run, incident and context fingerprint in one query.
5. The separate Evidence service identity is checked by the receiver. The callback compares three GET results with the stored Evidence IDs and the original validated packets. Only an allowed result carries the bounded incident, phase, revision, identifiers, packet digests and simulator symptoms. No source bytes, access tokens or user identity enter the projection.

The viewer grant and service credential have distinct purposes. A changed context or grant revoked during the read suppresses the response. The two permission checks do not form a distributed transaction. Source hashes are independent of canonical E17 payload hashes.

## Verified scope

[Code b6fa068043](https://github.com/alimtalbi-ata/aiops/commit/b6fa0680431e1e60b17e9bb67bceb1066d63ba65) · [GitHub Actions 51932781092, job 160565365210](https://github.com/alimtalbi-ata/aiops/actions/runs/51932781092/job/160565365210) · **19 passed, zero skipped**. The job printed `ONTAP_E17_SIGNED_SESSION_POSTGRES_READ_PASS`. Nine runtime tests exercise signed fixture login and portal session, three exercise the E17 composition, and seven cover the reader contract.

The job seeds a disposable PostgreSQL 16 instance from the receiver migrations, then reads as a separate login with the `aiops_observed_reader` role. The real FastAPI router runs in process with test service tokens. Coverage includes attachment restart, no grant or wrong tenant before I/O, missing actor link despite a grant, a foreign service identity, changed packets or IDs, conflicting attachment, context drift and revocation during the last GET. The runtime tests check that no Policy or submission call occurs.

The local 19/19 check uses a read-only SQLite receiver fixture. To reproduce it, place three checkouts under a common directory.

| Checkout | Revision |
| --- | --- |
| demo | `b6fa0680431e1e60b17e9bb67bceb1066d63ba65` |
| e17 | `23be6901d7cc45c687a287efdb2ea385797c50bf` from #1162 |
| receiver | `3154f39948172947d8bcae33abb981bcc6f05613` from #1168 |

```bash
set -eu
root="$PWD"
python3.12 -m venv "$root/.venv-ontap"
python="$root/.venv-ontap/bin/python"
"$python" -m pip install fastapi==0.116.1 httpx==0.28.1 cryptography==46.0.5
export PYTHONPATH="$root/e17/app:$root/e17/v3-spike/vertical:$root/e17/tests:$root/receiver/app:$root/receiver/app/evidence"
unset DEMO_E17_TEST_POSTGRES
cd "$root/demo/v3-spike/kit/san-sim"
"$python" -m unittest -v qualify_observed_e17_runtime test_observed_e17_composition test_observed_e17_dossier
```

The [CI workflow](../.github/workflows/v3-demo-ontap-e17-read.yml) contains the separate disposable PostgreSQL procedure. Never seed the installed Enterprise database with these fixtures.

## Deployment boundary

The standalone Demo image, Compose stack and Enterprise services remain unchanged. No public route, remote IdP, live ingestion, installed GAMMA readback, AI diagnosis or remediation was exercised. The test provisioner creates synthetic bindings and acknowledgements. The next integration step is to feed the store from an authoritative server exchange for an independently owned Run, then qualify an authenticated read on the installed services with a separate revocation check.
