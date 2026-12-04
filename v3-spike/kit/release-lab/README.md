# AIOps V3 — immutable laboratory kit

**DISPOSABLE LAB ONLY — NO production or LIVE authorization.**

The assembler consumes the verified nine-image Linux AMD64 OCI BOM from the local disposable registry and produces one build-free Compose file, schema and seed SQL, a file-integrity manifest and the qualification scripts. No credentials, source checkout, Docker socket mount or image layers are included. The only published port is loopback GAMMA 18080. HITL is embedded in GAMMA, not a separately deployed service.

The registry at 127.0.0.1:15080 must still serve the exact manifest digests. The prepared runner must already have rootless Docker, Compose, Python 3 and the dedicated daemon under /tmp/aiops-v3-rootless-ci/docker-data. This package is **not** an offline image archive or a release suitable for a customer's host.

## Independent qualification

The CI assembles once, copies the identical bundle into install-1, install-2 and install-3 under its dedicated root, and invokes install-ci.py with that bundle path and the corresponding slot. The script refuses pre-existing project resources, creates fresh private local credentials, uses a single Compose without builds, verifies all image identities, seeds only the synthetic fixtures, runs the blocked orchestration boundary and GAMMA/HITL checks, verifies the exact PostgreSQL delta, records elapsed time, and removes only its disposable project volumes. The clock includes pull, startup, seeding and runtime checks on a prepared runner, not provisioning Docker or publishing images.

A passing report is evidence for one fresh application/storage installation. Three passes on one prepared daemon are not three independent host or cold-cache installs. The kit does not yet include the E17 target, a distinct HITL image, a running distributed collector, real LLM/tenant ACL qualification, backup/restore or upgrade/rollback. The product Compose contract is unchanged. File hashes detect inconsistency, not malicious replacement of the bundle or registry trust.

## Optional Datacenter inventory

The verified runtime-support tree and assembled bundle now include the two optional modeled CMDB seeds (`poc-seed-expanded.sql` and `poc-seed-datacenter.sql`). The standard installer still loads only the original seed. The isolated cold-runner gate explicitly loads both extensions after the existing E17 checks, checks the GAMMA catalogue, repeats the seeds, restarts services and verifies equality and unchanged business row counts. This qualifies inventory and catalogue portability only, not actual incident publication, AI remediation, customer installation or production authority.


## Optional retained Enterprise historical GAMMA mode

The same GAMMA image can be started in a distinct historical LAB profile with the
existing base Compose file and the additional verified support overlay
`v3-spike/kit/compose.gamma-history-lab.yml`. Default GAMMA remains unchanged.
This profile is **not** a live intervention mode. It is not a new service or image.

Prerequisites: an existing retained private owner volume with
`/enterprise-proxy/enterprise-e2/world.sqlite3` and the per-target journals;
the matching source SHA of that campaign, its original Core credential and
persisted Core/Twin/Evidence stores. Stop the owner and models before switching.
Use only an isolated nonroot LAB deployment; the host mapping stays
`127.0.0.1:18080:18080`. Set `V3_GAMMA_HISTORY_VOLUME` to the already-existing
Docker volume name and `V3_GAMMA_HISTORY_SOURCE_SHA` to the campaign's exact
40-character source revision. Do not initialize, copy or relabel absent journals.
The overlay does not provision state and is not supported with the active
Enterprise proxy Worker overlay. Use the existing guarded installer and ownership
checks, not a second project or a new database. Recreating only GAMMA to switch
profiles is a deployment operation and requires explicit operator approval.
Return to the normal profile by omitting the historical overlay.

Only catalogue, original context, historical dossier and resolution-memory
routes are admitted (the dossier POST is read-only); all other routes are
denied. The Core/Twin/Evidence relay allows GET only; no Policy or model relay.
The existing witness lookup requires SQLite BEGIN IMMEDIATE to exclude
cooperating writers, so the existing owner volume is attached read/write for
locking, not as a physical read-only mount. No publication or action path is
exposed; the original HMAC, receipt, Evidence and witness checks are retained.
This does not protect against a hostile same-UID process or arbitrary direct
access to the underlying internal network. Do not expose beyond the local LAB.
The historical browser recipe shares the same server handler and catalogue
factory. Actual container-mode deployment and profile switching still require
qualification on the exact new OCI candidate; no prior PASS is transferred.
