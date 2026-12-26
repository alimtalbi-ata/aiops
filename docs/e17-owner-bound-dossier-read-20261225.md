# E17 Enterprise owner-bound read primitive — 25 Dec 2026

Branch: `integration/v3-enterprise-keep-learn-20261223`; PR #1162.

## Implemented

`app/portal/e17_authorized_dossier_read.py` adds a **private**, read-only `read_dossier_checked` primitive. It accepts a server-owned `authorize(request, run_id)` callback returning the existing `ReadOutcome` and `ReadScope` and an `read_owner_bound(scope)` callback. The first authorization must be ALLOWED with an exact `ReadScope` for the requested Run. The reader must return exactly `{"scope": ReadScope, "dossier": dict}` with an identical scope. A second authorization must remain ALLOWED with the same exact scope before returning the dossier. All mismatches deny; unavailable grant/reader errors return UNAVAILABLE with no data. No browser-supplied tenant, no shared-bearer Core fallback, no write, no new HTTP route.

`tests/test_e17_authorized_dossier_read.py` contains seven focused tests: exact-scope allow, foreign-tenant denial before read, revocation between checks, changed context, mismatched owner-bound result, reader exception, and grant unavailable. Tests **not yet executed** at this commit.

## Focused local qualification

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach fbde7f92cfac7ce1c55ee228fd71210cbaf123d4
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python -m unittest -v tests/test_e17_authorized_dossier_read.py
```

If `tests` is not a Python package, use `python -m unittest discover -s tests -p test_e17_authorized_dossier_read.py -v` with the same PYTHONPATH. Report exact output and SHA; do not claim PASS before execution.

## Unresolved and non-qualified

The injected callbacks are **not implemented or wired** to a durable, authoritative tenant owner lookup and explicit grant store. The existing `app/portal/acme_run_detail.py` intentionally remains fail-closed at `503 TENANT_ACL_NOT_QUALIFIED`. This helper does not establish atomicity across an external read; production-grade owner-bound storage/transaction and server-side grant revocation are still necessary. No Enterprise OCI, GAMMA route, authenticated Evidence readback, production authorization or CI qualification is claimed from this change. Demo OCI remains separate and unchanged.

## Ubuntu import failure and isolated fix

Operator ran the seven-test discovery at `f51fab7cdc59572703d64e2d78f665691a3e326d` with system `python3`; collection failed before executing tests because importing `e17_read_permission` transitively imported FastAPI/OIDC and `fastapi` was not installed. This is **not** a failed security assertion. Extracted `ReadOutcome`, `ReadScope`, `ReadGrant` and `READ_PERMISSION` into dependency-free `app/portal/e17_read_scope.py`; the original `e17_read_permission.py` re-exports these exact same class objects to preserve its public Python interface. The private dossier helper and its tests now import the lightweight module directly. Focused re-execution pending; no PASS claim yet.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach f77baa4ca3931afeca714fa18c3f2f7f4402229f
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p test_e17_authorized_dossier_read.py -v
```

## Focused Ubuntu qualification — operator output, 25 Dec 2026

Exact checkout: `82728c6fd426424f83d7af37ba86d324a48f0266` (detached HEAD after `git fetch origin`). Command: `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_authorized_dossier_read.py' -v`. Operator-provided terminal output: all seven named tests `ok`; `Ran 7 tests in 0.001s`; `OK`. **Focused local 7/7 PASS**; this does not establish GitHub Actions CI PASS or integration with durable owner/grant lookup, and does not qualify public Run readback, production, or an OCI release.

## Exact-head CI gate

Added `.github/workflows/v3-e17-owner-bound-read.yml` at `ae7793874564c98ce72fe9332a837833b299b7e4`. Its GitHub-hosted Ubuntu job verifies `git rev-parse HEAD == GITHUB_SHA` and runs only the seven isolated security tests with `python3` and no FastAPI installation. It triggers on relevant source/test/workflow changes to the integration branch or PR, plus manual dispatch. This is a **CI configuration commit, not a CI PASS**. Existing Ubuntu 7/7 local PASS remains the only executed proof until a GitHub runner completes.

## Durable exact-scope read-grant ledger — incremental implementation

Added `app/portal/e17_read_grant_store.py`: explicit SQLite connection supplied by server runtime, exact primary key `(issuer,audience,subject,tenant,run_id,incident_id,context_sha256,permission)`, default deny for missing grants, explicit trusted-only `grant()`, persistent `revoke()`, and `read()` returning the existing `ReadGrant` type. No automatic grant on login, no HTTP endpoint, no Core shared bearer, and no demo coupling. SQLite is an **isolated reference implementation**; not wired into the production Enterprise PostgreSQL ownership or grant source. An owner-bound transactional read is still missing, and this ledger by itself cannot authorize exposing a Run.

Added `tests/test_e17_read_grant_store.py` with seven focused tests (missing grant, exact grant, foreign tenant/actor, changed context, revoke, invalid expiry, disk reopen), and extended `.github/workflows/v3-e17-owner-bound-read.yml` to execute both focused files on relevant changes. **These seven new tests have not yet been executed**, and GitHub CI PASS is not claimed. Existing seven dossier helper tests previously passed on Ubuntu at `82728c6fd4`.

Focused Ubuntu command after fetching latest branch:

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 6d5a3e1943942625c6e6c7bcc82b8d7f0ea90033
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v
```

## Ubuntu persistent-grant focused qualification — operator evidence

Exact detached checkout: `985142c386a2010d455472d90bacc3b832668bc0`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v`. Seven named tests all `ok`; `Ran 7 tests in 0.019s`, `OK`. **New grant-ledger local 7/7 PASS**. Previous owner-bound dossier helper 7/7 PASS was executed separately at `82728c6fd4`; combined historical focused results 14/14, **not** a single-run full integration qualification. No GitHub CI PASS, PostgreSQL authority, transactional reader, HTTP route or OCI qualification inferred.

## Private composition integration — 25 Dec

Added `app/portal/e17_read_service.py` which composes the existing real `check_read_permission` (lazy-loaded in Enterprise runtime), an explicit `ReadGrantStore.read` and the twice-authorized `read_dossier_checked`. The caller must inject `resolve_scope` and `read_owner_bound`. No new route, default tenant, synthetic ownership, implicit grant or Core bearer fallback. Five new isolated integration tests in `tests/test_e17_read_service.py` exercise a real SQLite grant ledger with an injected permission checker, including revocation *during* the read, wrong-tenant reader response, absent grant and missing resolver. This does **not** exercise actual OIDC or authoritative owner resolver; those remain unqualified. Focused workflow extended to run this test file. New tests and CI **not yet executed**.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach d713b4e5f5d7be8a1fdf1879fb3934de1a8597cd
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_service.py' -v
```

## Ubuntu private E17 composition qualification — operator evidence

Exact checkout `3aee89725eaaac9525fb126915625a652eb7eab5`. Operator ran `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_service.py' -v`; five named tests all `ok`, `Ran 5 tests in 0.002s`, `OK`. **Private composition 5/5 local PASS**. Prior isolated 7/7 dossier read and 7/7 grant ledger passed on separate earlier commits: historical 19/19 focused assertions across three separate runs, not a single combined CI run. The composition test uses injected fake permission/ownership, so OIDC, authoritative tenant ownership, real owner-bound transactional reader, HTTP authorization and production readiness remain **unqualified**.

## Private immutable Run ownership index (25 Dec)

Added `app/portal/e17_run_ownership_store.py`: SQLite exact-key Run ownership table with `run_id` primary key, immutable `(incident_id,tenant,context_sha256)` binding, no implicit owner, and exact incident/Run/context lookup. Trusted `record` cannot transfer ownership; conflicts roll back. Seven negative/persistence tests added in `tests/test_e17_run_ownership_store.py` and focused CI extended. This is **only a private reference store**: no trusted Enterprise ingestion path currently populates it, no production PostgreSQL migration, no authenticated OIDC/tenant binding or public Run readback. A database row provisioned by an untrusted caller would not establish authority; do not connect this index to public routes until trusted provenance and transaction boundaries are qualified. New tests are pending execution.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 04874322d52ee5c4fbe03e006e3b42134b39d867
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_run_ownership_store.py' -v
```

## Ubuntu Run ownership index qualification — operator evidence

Exact checkout `8c7494ce52bf9273892bdb4230cb42e1ebf97441`. Operator ran `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_run_ownership_store.py' -v`; seven named tests all `ok`; `Ran 7 tests in 0.012s`, `OK`. **Ownership index 7/7 local PASS**. Across four separate focused local executions: 7/7 dossier read, 7/7 grant ledger, 5/5 private composition and 7/7 ownership index = historical 26/26, not one CI run. The ownership index remains unpopulated by an authoritative Enterprise ingestion path; no OIDC/HTTP/prod qualification inferred.

## Canonical E17 context ↔ persistent ownership adapter

Added `app/portal/e17_owner_resolver.py` which requires a trusted `snapshot(run_id)` yielding the canonical `(incident,run,lab_action,digest)` and the explicit `RunOwnershipStore`. It performs an exact incident+Run+digest lookup and rechecks the full canonical snapshot before returning a server-owned context. No browser tenant, default tenant or fallback. Six isolated tests added in `tests/test_e17_owner_resolver.py`, CI path filter and command extended. **Not yet executed**. This adapter does not wire into the live OIDC route or the real `ScopedSubmission` owner pipeline; it is an integration seam only. Trusted provisioning, PostgreSQL migration, transactional owner-bound read and production qualifications remain open.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 71a1b7c4193a6fa3cc60502a85b685d67c623d34
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_resolver.py' -v
```

## Ubuntu canonical owner resolver qualification — operator evidence

Exact checkout `df557a038b399efd2bb0a46b1d3bd1de1a7f2e82`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_resolver.py' -v`; six named tests all `ok`, `Ran 6 tests in 0.002s`, `OK`. **Canonical owner resolver 6/6 local PASS**. Historical focused local results total 32/32 across five separate executions, not a single combined CI run. Still no qualified authoritative Enterprise ingestion/provisioning, OIDC or HTTP Run reader.

## Revocation hardening — 25 Dec

Review found that `ReadGrantStore.grant()` previously used `ON CONFLICT DO UPDATE ... revoked=0`, allowing a later provisioning call to resurrect a revoked exact-scope grant. Changed conflict update to extend expiry **only when existing `revoked=0`**; a revoked row is terminal for that exact identity/tenant/Run/incident/context tuple. Added `test_revoked_scope_cannot_be_regranted`; focused ledger suite now has eight tests. SQL conflict semantics separately smoke-checked using Python's built-in SQLite (revoked row stayed revoked), **not** a substitute for repository test execution. Production regrant policy requires a new explicitly versioned context/grant, not silent resurrection. No OIDC/HTTP route changes.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 385f5720c1f25d70c6b356a62047c6f3a8a3763b
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v
```

## Ubuntu terminal revocation qualification — operator evidence

Exact checkout `708d90b03a473624fb46618bc70e76d7c2d29364`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v`; eight named tests all `ok`, `Ran 8 tests in 0.019s`, `OK`. The new `test_revoked_scope_cannot_be_regranted` passed. Current focused E17 suites contain 33 distinct tests (7 dossier read + 8 ledger + 5 composition + 7 ownership + 6 resolver), validated across separate local executions; no combined CI/Enterprise qualification inferred. The real authoritative provisioning and HTTP/OIDC ownership integration remain pending.

## Cross-component E17 owner-to-grant contract

Added `tests/test_e17_owner_read_integration.py` (six cases) connecting real SQLite `RunOwnershipStore`, `owner_bound_context`, real `ReadGrantStore`, and `read_e17_dossier` in one execution. It covers missing grant, exact owner+grant, changed canonical context, foreign tenant grant, revocation during owner-bound read, and attempted regrant after revocation. A deliberately **fake** checker stands in for OIDC to keep this a private integration contract, not Enterprise authentication evidence. CI path filter and focused command updated. Tests **not yet executed**; do not claim PASS. Real trusted Enterprise ingestion, OIDC, transactional data reader and public HTTP route remain unqualified.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 6c4651f5af08843e7ab2b4ad85fc8ba678a8e3a2
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_read_integration.py' -v
```

## Ubuntu E17 cross-component integration — operator evidence

Exact checkout `910c399cd8a0c693d680a1ac4c9b1f83cf98d418`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_read_integration.py' -v`; all six named tests `ok`; `Ran 6 tests in 0.004s`, `OK`. **Cross-component private integration 6/6 local PASS**. Six focused suites now account for 39 distinct locally passing tests across separate runs (7+8+5+7+6+6). Not a single combined CI run; injected permission checker does not qualify real OIDC, authoritative Enterprise ownership provisioning, HTTP authorization or transactional owner-bound read.

## Canonical snapshot type hardening

Review found that `owner_bound_context` validated the snapshot's tuple length and Run match but did not reject malformed `lab_action` types before returning a server-owned context. Added exact string/format checks for Run, incident, digest, and a nonempty string action before owner lookup. Two focused negative tests added (dictionary action, bytes digest); owner resolver suite now has eight tests **pending execution**. This does not make the prototype an authoritative Enterprise resolver: `_live_session` still binds explicitly to unqualified LAB identities and no trusted ingestion provisioning exists. Public Run route remains fail-closed.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach a61cfab9c4d515e06f052bc210342cd0d0ba8b37
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_resolver.py' -v
```

## Ubuntu canonical snapshot hardening — operator evidence

Exact checkout `e6b4842c58a17852dd0cf9883c0043aa5bd5b36a`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_owner_resolver.py' -v`; eight named tests all `ok`; `Ran 8 tests in 0.003s`, `OK`. Both new malformed action and digest type tests passed. Six focused suites now account for 41 distinct locally passing tests (7 dossier + 8 grants + 5 composition + 7 ownership + 8 resolver + 6 integration), across separate runs. Not combined CI, OIDC, trusted Enterprise ingestion, or production qualification.

## CI dependency trigger gap — fixed

The E17 focused workflow previously triggered on its own helper modules/tests but **not** on upstream identity binding, OIDC identity/session, or the canonical `ScopedSubmission` context implementation. Added these upstream source paths to both push and PR path filters so security contract checks are scheduled when those dependencies change. This is a workflow-only change: the existing 41 locally observed distinct tests remain historical evidence, **not** an observed GitHub Actions PASS. The focused tests mock the OIDC checker in composition and cannot qualify real authentication. Do not equate path-trigger coverage with runtime/production qualification.

## Persistent grant input validation

The persistent E17 grant ledger previously accepted any nonempty strings for Run, incident, digest, subject, issuer, audience and tenant. Hardened the store's key validation with exact canonical Run/incident/digest patterns and maximum lengths on identity fields. Two negative regression tests added for malformed Run/digest and oversized subject/tenant. **Pending Ubuntu execution**, so prior 41 local PASS remain the last observed count; expected grant suite 10 tests. This is still a private SQLite prototype, not an Enterprise-authoritative ACL or qualified HTTP read.

```sh
cd ~/aiops-work/aiops
git fetch origin
git switch --detach 4199f3c8ab2f2be93bafca428b418b01fd625498
PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v
```

## Ubuntu persistent grant validation — operator evidence

Exact checkout `18fbd4355fefeb400547d4e121704fc600120285`. Operator executed `PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical" python3 -m unittest discover -s tests -p 'test_e17_read_grant_store.py' -v`; all ten tests `ok`; `Ran 10 tests in 0.020s`, `OK`. New malformed identifier and oversized identity regression tests both passed. Six focused suites now account for 43 distinct locally passing tests (7 dossier + 10 grants + 5 composition + 7 ownership + 8 resolver + 6 integration) across separate executions. No combined GitHub Actions PASS, real OIDC, authoritative Enterprise ownership provisioning, or production qualification inferred.

## Private canonical runtime composition

Added `persisted_owner_resolver(scoped, owners)` to the real identity binding module (commit `132e25ede73e4b29d1e836edf750576c31ac75a9`), using actual `ScopedSubmission._context(check_policy=False)` and the existing exact digest owner adapter. Added `read_e17_from_scoped_submission` (commit `4e830e2cac41e74f4bc6294719d012c84221da95`) as a private entry point using the actual permission checker, without an injectable checker or tenant resolver. No HTTP caller, trusted provisioning, transactional dossier source or real OIDC execution has been added. New composition remains untested; previous 43 local tests are historical evidence only. Next qualification must exercise real session and canonical context, not another fake checker.

## Private read with signed LAB session and canonical target

The stored owner resolver previously rejected the dictionary returned by
`ScopedSubmission._context()`. A plain string used in early tests never
represented a valid target. Resolve the same three fields as the approval
gate via `DurableApprovalGate.action_scope` and copy them before the second
snapshot. A changed target, wrong tenant, missing grant, changed evidence,
revocation or logged-out session must prevent disclosure.

From the repository root with FastAPI, httpx and cryptography installed:

```sh
export PYTHONPATH="$PWD/app:$PWD/v3-spike/vertical:$PWD/tests"
python3 -m unittest -v test_e17_scoped_read_runtime test_e17_identity_binding
```

The test provider replaces the external code exchange. The signed assertion,
server session cookie, private permission checker, context calculation,
SQLite owner and grant checks all execute. Tests explicitly seed ownership
and grants. Reading never calls Policy, creates an approval or posts to a
worker. This does not qualify an external IdP, production ACL, live ingestion
or a public dossier route. No Demo module is required.
