# Source-built synthetic POC kit

Not a production release. Use a dedicated rootless Docker daemon, Compose v2 and an operator-owned absolute V3_ROOT. The target default is /srv/aiops-v3; use a separate writable directory for an isolated lab. Never reuse production credentials or data.

From the repository root, after provisioning a dedicated rootless Docker daemon with `data-root` set to an existing canonical strict descendant of `V3_ROOT` (for example `$V3_ROOT/docker-data`). Do not reuse or reconfigure an existing daemon. The launcher checks the explicit current-user socket and daemon storage before writing POC data:

```sh
export V3_ROOT="$HOME/aiops-v3-poc"
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
unset DOCKER_CONTEXT
bash v3-spike/kit/poc-start.sh
python3 v3-spike/kit/poc-gamma.py
```

Open the loopback URL printed by GAMMA. The launcher builds Core, Twin, Evidence and Policy from source, starts PostgreSQL and seeds a synthetic scenario. GAMMA exposes verified context, evidence, conditional latency preview, deterministic Copilot, simulation and synthetic HITL. Root cause remains UNKNOWN; no host action is authorized.

PostgreSQL data is under V3_ROOT/data/postgres. Generated credentials are stored in V3_ROOT/poc.env; do not publish this file. Docker image/cache storage must remain inside V3_ROOT. The source daemon check is not a full product Compose or OCI qualification. Disposable CI runner provisioning writes daemon/service configuration outside V3_ROOT only for the lifetime of that runner; runtime socket is non-persistent. Services use ephemeral loopback ports.

CI evidence: rootless startup, restart, database backup/restore into a separate synthetic database, and HITL approval/refusal/replay passed in workflow 45690970042 (rootless job 139475994884). These are CI tests, not a complete backup/restore CLI or new-host recovery qualification.

Limitations: source builds use mutable base tags; no immutable product BOM, release provenance, production ACL, real human authentication, or live remediation qualification is claimed. The launcher applies additive migration 008 to the dedicated POC database before starting application services, taking a private pre-upgrade dump when the column or index is missing. Other schema upgrades and full rollback/new-host recovery require separate validation. Do not use this kit against existing hosts or production systems.

### Optional Mattermost lab configuration

Create `$V3_ROOT/mattermost.env` with mode 0600, owned by the POC user, containing `TOKEN=<dedicated slash command token>` and `CHANNEL_ID=<26-character lab channel ID>` on separate lines. Restart the foreground GAMMA launcher. The endpoint is `/api/v1/mattermost/command` on its printed loopback address. Without this file ChatOps is disabled. Never reuse production tokens. Native Mattermost server transport still requires an isolated network design; no public bind is enabled.

## Executable POC lifecycle

Use the new controller on a **fresh, private (0700), dedicated rootless LAB root** whose Docker data directory has already been provisioned and attested. Never point it at an existing production daemon. From the repository root:

```sh
export V3_ROOT="$HOME/aiops-v3-poc"
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
unset DOCKER_CONTEXT

python3 v3-spike/kit/pocctl.py install
python3 v3-spike/kit/pocctl.py health
python3 v3-spike/kit/pocctl.py gamma
```

Open the loopback GAMMA URL printed by the foreground launcher. The optional `--orchestration` flag on install/start/health includes the Temporal and Worker profile; use it consistently for that profile. Health reports actual container readiness for the selected services, not GAMMA or an end-to-end business qualification.

After stopping foreground GAMMA (Ctrl-C), manage the same installation without rebuilding or reseeding:

```sh
python3 v3-spike/kit/pocctl.py backup
python3 v3-spike/kit/pocctl.py stop
python3 v3-spike/kit/pocctl.py start
python3 v3-spike/kit/pocctl.py health
```

Install refuses an existing data directory or credential file; a partially failed installation requires investigation, never automatic deletion or reinitialization. Start reuses local images only. Stop preserves containers and data. Backup creates a private PostgreSQL custom-format archive under `V3_ROOT/backup`, verifies its catalog with pg_restore --list, and reports SHA-256 and size. This is a logical PostgreSQL snapshot only: it excludes Temporal, collector authority/witness, GAMMA clock and secrets. Catalog validation is not a restore test. Do not copy or restore authority/witness with the application database.

For a separate guarded-collector demonstration, stop any foreground GAMMA first, then provision once:

```sh
python3 v3-spike/kit/pocctl.py provision
python3 v3-spike/kit/pocctl.py gamma --port 18081
```

Choose a free dedicated loopback port and reuse it across restarts. On a provisioned root the controller never silently falls back to the legacy GAMMA launcher. The collector token remains private in `collector-control/collector.token`. Actual target collection and server-owned Verify are separate steps. No automatic rearm, host remediation or production authorization is enabled.

This controller is a source-built POC, not the signed offline OCI release. Full restore, coordinated multistore backup, upgrade and rollback remain separate work; do not treat these commands as an Enterprise disaster recovery procedure.

## Verify a logical backup by isolated restore

On the dedicated source-built LAB daemon, stop foreground GAMMA and other external clients. Use a trusted backup receipt from pocctl.py backup. Supply its archive basename and SHA-256 to poc_restore_check.py:

```sh
python3 v3-spike/kit/poc_restore_check.py "$ARCHIVE_BASENAME" "$BACKUP_SHA256"
```

This restores into a fresh disconnected disposable container, not the active database. The archive must be private, canonical, no larger than 32 MiB and match the supplied digest. PASS means the archive could be restored and the destination schema and rows projected; the standalone check does not attest equality with an independently captured source snapshot. It does not restore Temporal, the collector authority or witness. If resource creation has an ambiguous result, investigate the isolated residue; do not delete unverified resources. The post-E17 CI recipe is separate and checks source/destination hashes, DEMO run identities, Evidence digests and the exact Core execution receipt. Full business stages and coordinated recovery are not qualified by it.


## Multidomain autonomous LAB image (CI qualification in progress)

The capacity runner candidate is built from the already-built product Worker image using
`capacity-lab.Dockerfile`. It includes the owner-scoped LAB fixtures, model-led
proposal, Policy/Temporal adapters, Verify and Learn. The real-model publish path
does not consume an archive or a pre-existing contract-fixture plan. It creates
its own Core/Evidence records. The readback path uses the completed campaign
report and persisted state without model calls or action submission.

The existing campaign CI records source and image IDs and invokes this image
without a checkout mount or Docker socket. This is a source-built image,
not yet part of the immutable OCI distribution. It remains explicitly
restricted to the dedicated CI LAB profile; do not set CI variables to bypass
that restriction on a customer machine. The existing pocctl install/start
commands do not provision this profile. A separately validated lifecycle
and GAMMA integration for the installed kit remain required.

### Shared capacity service profile (preparation)

`compose.capacity-lab.yml` now owns the Policy/Worker wiring shared by the existing campaign and the future source-kit lifecycle. It does not publish additional ports. `capacity_profile_contract.py` verifies the normalized orchestration graph, private role separation, fixed target route, internal network and confined Policy store before startup. The existing CI-only runner restrictions remain unchanged. This is a preparatory step, not an operator launch command or OCI qualification. Do not manually enable the overlay on a running installation.

#### Read-only installed-kit profile check

On an existing dedicated rootless source installation, run:

```sh
python3 v3-spike/kit/pocctl.py capacity-check --orchestration
```

This normalizes and validates the shared capacity overlay using transient role credentials. It neither creates stores nor starts services, modifies credentials, or submits actions. PASS is a configuration check, not runtime activation. A separate lifecycle and client qualification are still required.

The installed source-kit CI now invokes the real `capacity-check` CLI after installation on the dedicated rootless daemon. Its proof compares container identities/restart counts, seven seeded PostgreSQL tables, the private credential file and root entries before/after; it asserts that no capacity Policy store is created. The proof excludes credential contents and their hashes. Runtime activation is still a separate qualification.

### Staged capability provisioning (development candidate)

`capacity-prepare --orchestration` is a separate, explicit preparation on a complete stopped, unguarded source LAB. It validates the actual overlay with five distinct newly generated credentials, then exclusively creates private `capacity.env` (0600) and `policy-capacity` (0700). It never starts services or submits an action; default `pocctl start` refuses the prepared state. Do not use this command for a demonstration until the dedicated activation and recovery lifecycle is qualified. A partially prepared root requires investigation, not automatic deletion or retry.

`capacity-status --orchestration` reopens the exact staged credentials on the stopped project, revalidates the graph and empty Policy store without mutation. Ordinary start and GAMMA/provision refuse complete or partial staging. The isolated `capacity-preparation` CI job exercises real install, all nine stopped services, preparation/reopen and refusal paths. Activation remains intentionally unavailable.

### First idle activation (candidate, not delivery)

`capacity-start --orchestration` consumes a previously prepared stopped source LAB. It validates existing local image identities, private overlay and dedicated networks, then starts the nine services without builds/pulls or attaching a capacity target. The seven unrelated container IDs and nine image IDs must remain unchanged, and the actual Policy/Worker role assignments and worker isolation are checked. A private pending marker prevents automatic replay, including after failure. `stop --orchestration` stops the project without deleting state. Restart of an activated profile, target/model ownership, GAMMA and real client remediations remain unqualified; do not treat idle activation as the final demonstration. The new isolated CI job exercises first activation and stop.

`capacity-resume --orchestration` performs one controlled idle restart after a successful activation and stop. A private verified activation record binds all nine container and image identities and both credential files. The restart validates that binding, uses no recreate/build/pull, checks the same identities/roles/network/health, and writes a private verified resume record. The exclusive pending marker refuses a second attempt, including failed attempts. The real CI smoke now covers activation, stop, resume and stop. This is not a general restart lifecycle or a remediating client runtime; no target or models are connected.

### Client GAMMA advisory (candidate)

`capacity-gamma --orchestration` opens the existing foreground GAMMA server only after the actual running container/image/credential binding matches the verified idle activation (and resume, if attempted), all nine services are healthy, networks contain no foreign owner, and an explicit private `ai-runtime.json` config points at two distinct loopback providers with the existing pinned Ollama model identities. No provider discovery, collector provisioning, target owner, Mattermost or automatic remediation is enabled by this launcher. Existing metadata attestation is not a trusted signature or proof of local model process ownership. The component campaign reuses the same model admission helper against the real pinned providers; the full client launcher journey remains to be qualified.

The dedicated client qualification now provisions the two pinned models outside the product networks on its isolated runner, writes the private explicit config, starts the actual `capacity-gamma` CLI after resume, persists three live synthetic fault observations and their baseline references (six Evidence), executes advisory review, and reopens the launcher for decision readback. The target owner remains absent. This is a bounded LAB advisory proof, not automatic client recovery.

### Same-installation autonomy qualification (CI candidate)

The existing isolated client recipe now uses the guarded CI root `/tmp/aiops-v3-ci` and the existing source-built capacity runner. After the genuine client launcher advisory proof, it validates the installed Worker image, derives the runner from that exact local image, attaches only the two pinned model containers to the internal backend for the bounded campaign, executes the three positive, three negative and three recurrence episodes, removes the target and detaches the models, independently rereads receipts, and verifies the same decisions and Learn references through the real client GAMMA launcher. All nine original container/image identities must be preserved. The CI-only restrictions are unchanged. This is not a distributable autonomous client CLI or OCI release. New exact CI is required.

The same-installation candidate also reuses the existing 1600×1000 Chromium journey against the actual `capacity-gamma` foreground launcher after the owner has been removed. The six historical recovered source/comparison views and nine negative/refresh views must match the independent API readback, with screenshot hashes and manifest archived. This is post-action launcher readback, not a browser-triggered action or a post-action restart of all nine services. Those qualifications remain distinct.

A separate bounded `capacity-reopen --orchestration` resumes the stopped verified installation after its first successful resume. It requires the exact original activation and first-resume bindings, excludes foreign containers and partial attempts, preserves all nine container and image identities and reuses the same credential files. The same-installation autonomy CI now performs this complete stop/reopen after the campaign, before independent readback and desktop views. A second reopen attempt is refused; this is not yet a general unlimited restart lifecycle.

### Client model provisioning (candidate)

After `capacity-prepare --orchestration`, invoke `python3 v3-spike/kit/pocctl.py capacity-models-start --orchestration` on the same dedicated rootless daemon. This provisions the pinned Linux/amd64 Ollama engine and two fixed model manifests on ports 18134/18135, verifies local image/container identities and exact manifests, stores model data under the private installation root, and publishes `ai-runtime.json` only after successful attestation. It requires network access to the pinned engine/model registries, no other containers besides the nine stopped product services, free loopback ports and sufficient disk/RAM. A failed attempt leaves a private pending marker and is not automatically replayed; only containers created by that attempt are removed. No CI flag is needed. The real kit workflow now calls this exact command instead of its inline shell provisioning. The autonomous target runner is still CI-only; this is a model provisioning milestone, not an autonomous client release. New exact qualification required.

`capacity-models-status --orchestration` checks the existing managed model receipt, exact container/image identities, isolation, loopback bindings, private model stores and manifest digests without inference or writes. A provisioned kit now requires this identity check every time GAMMA starts. The previously supported explicit advisory-only configuration remains available only when no managed model marker or store exists. Partial managed state fails closed. New qualification required.

### One-shot autonomous client demonstration (candidate)

After a fresh dedicated source LAB install, preparation, managed model provisioning, activation and the first verified resume, open GAMMA and complete at least one valid advisory review, then close GAMMA. With the same running isolated stack and clean checked-out source, run `python3 v3-spike/kit/pocctl.py capacity-demo --orchestration`. No GitHub runtime flags are accepted. It builds a separate bounded LAB runner from the exact committed source and local installed Worker image; the original CI runner remains restricted. The client command executes the existing three-family positive/negative/recurrence campaign, removes the owned target and temporary model network attachments, performs the bounded full restart and least-privilege readback, and writes private proof JSON under `capacity-client-proof`. Reopen GAMMA to consult the results. Only a fresh Learn store and 1–100 existing advisory reviews are accepted. An incomplete attempt cannot be replayed. It is not a continuous autonomous service, production deployment, or signed OCI release. The source CI exercises this exact client CLI without GitHub runtime flags, then separately verifies the 15 desktop views. Qualification is required on the exact candidate; no PASS is inherited.
