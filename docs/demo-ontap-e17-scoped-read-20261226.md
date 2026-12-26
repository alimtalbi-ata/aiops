# Optional Demo | ONTAP observations in a private E17 dossier

26 December 2026 · [PR #1176](https://github.com/alimtalbi-ata/aiops/pull/1176) builds on [#1173](https://github.com/alimtalbi-ata/aiops/pull/1173) at `759a3927edbe5ccc22e1a27e26e4526331d0050f`.

## Standalone OCI walkthrough

After starting the optional service, open [Demo home](http://127.0.0.1:18773/launch) and select **Jouer la perte de chemin ONTAP**. The direct URL is [the ONTAP scenario](http://127.0.0.1:18773/ontap). The initial card shows both paths. **Couper le chemin A** simulates loss of A while B stays active. **Restaurer le chemin A** restores redundancy. Replay starts a fresh sequence. Reset clears the history at any step.

The page uses the existing SAN array model and the same phase card renderer as the private GAMMA panel. It supplies local path counts and model labels only. The standalone container exposes neither a private E17 endpoint nor Evidence credentials. A configured GAMMA origin remains an outbound link. Only the authenticated host can supply the private reader described below.

From a checkout of this revision, rebuild only the optional service. The command replaces that service on its loopback port and does not recreate Enterprise.

```bash
cd "$(git rev-parse --show-toplevel)"
docker compose -f v3-spike/kit/san-sim/compose.ontap-demo-optional.yml up --build -d --wait --wait-timeout 60 ontap-demo-optional
curl -fsS http://127.0.0.1:18773/healthz
```

The expected health state remains `OPTIONAL_DEMO_ONLY` with `enterprise_connected=false`. A browser on another computer needs a tunnel to the Docker host's loopback interface.

[Code 4dec519a8f](https://github.com/alimtalbi-ata/aiops/commit/4dec519a8f0d2f303a6b2213f42902eb57c41df1) · [Standalone OCI validation](https://github.com/alimtalbi-ata/aiops/actions/runs/51935026956) passed nine HTTP tests, Compose startup, reversible cockpit navigation and Chromium at 1920×1080, 1600×1000 and 1440×900. [Nine screenshots](https://github.com/alimtalbi-ata/aiops/actions/runs/51935026956/artifacts/17906518797) cover the standalone path diagram, storage catalog and timeline. [Private GAMMA regression](https://github.com/alimtalbi-ata/aiops/actions/runs/51935026988) passed 24 suite checks and one Chromium test against the shared renderer. Both runs used synthetic inputs.

### Expanded SAN and NAS playback

Open [the optional catalog](http://127.0.0.1:18773/storage), choose a scenario and select **Agrandir le scénario**. The selected profile, filters and current phase are preserved. **Étape précédente** moves back a phase. **Retour au catalogue** or Escape returns to the list. Reset and replay remove later observations. Selecting a different scenario starts at its own baseline.

Each card presents a model measurement with its unit and context. Bars share a scale across visible phases. Where the scale exceeds the configured threshold or RPO, a white mark shows that target. The scale updates as measurements appear. The table retains the other signals.

| Example search | Demonstration |
| --- | --- |
| `FlashBlade quota` | Free quota goes from 35 GiB to 0 GiB to 25 GiB. Restored headroom differs from baseline. |
| `PowerMax replication-link` | Lag goes from 30 s to 1,800 s and stays there during catch-up even after the link returns. It finishes at 30 s, below the 300 s objective. |
| `PowerScale nfs-unavailable` | NFS is unavailable during the incident while SMB stays available. |

These are synthetic transitions shared across model profiles. They do not measure vendor equipment or business availability. The earlier Ubuntu browser report below predates this extension.

[Code 68c6e0cf33](https://github.com/alimtalbi-ata/aiops/commit/68c6e0cf33097abeab19d66b45c3fb8133a9eb2a) · [OCI CI 51936185797](https://github.com/alimtalbi-ata/aiops/actions/runs/51936185797/job/160576139594) passed. Chromium exercised all 42 scenarios including 18 catch-up phases at 1920×1080. FlashBlade quota and PowerMax replication-link checks also ran at 1600×1000 and 1440×900. [15 screenshots](https://github.com/alimtalbi-ata/aiops/actions/runs/51936185797/artifacts/17907377758) include six new SAN and NAS captures. No installed Enterprise connection was used.

### Expanded catalog startup and browser verification on Ubuntu, 26 December 2026

Following the multi-vendor update instructions, the operator reported a 2.4 s image build and a healthy optional container after 15.8 s. This verifies the Compose health check. The output does not establish a deployed Git SHA or image digest. The operator subsequently regenerated the synthetic bundle and ran `qualify_optional_ontap_oci_chromium.py` against the installed Demo.

- `STORAGE_EXPANDED_42_SCENARIOS_18_CATCHUPS_PASS` confirms all 42 scenarios at 1920×1080, including 18 catch-up phases.
- `OPTIONAL_OCI_HTTP_CHROMIUM_PASS` covers the desktop flow at 1920×1080, 1600×1000 and 1440×900, including the expanded FlashBlade quota and PowerMax replication-link examples at each resolution.

The reported timeline HTML SHA-256 was `2c8edd4c48fce0399494f47343e18711ff352839c3280274505f787eeda4217d`. The inputs were synthetic. The result explicitly reports `enterprise_connected=false` and `gamma_integration_qualified=false`. This operator report is independent of CI.

### Earlier Ubuntu operator report, 26 December 2026

Following the standalone upgrade instructions, Docker Compose reported both steps successful. Image build took 2.7 seconds and the optional container reached `Healthy` in 15.8 seconds. This confirms startup and the configured internal health check. The subsequent host HTTP check returned `OPTIONAL_DEMO_ONLY` with `enterprise_connected=false`.

After generating the synthetic bundle, the operator ran `qualify_optional_ontap_oci_chromium.py` against the installed service. The reported result was **OPTIONAL_OCI_HTTP_CHROMIUM_PASS** at 1920×1080, 1600×1000 and 1440×900. This is separate from the CI run above.

The reported timeline SHA-256 was `2c8edd4c48fce0399494f47343e18711ff352839c3280274505f787eeda4217d`. It identifies the timeline HTML only. The test did not infer the deployed Git revision or image digest. The inputs were synthetic, Enterprise remained disconnected and the result explicitly reported `gamma_integration_qualified=false`.

## Read path

A server may attach a synthetic `storage.block.ontap.path-loss` play to an existing E17 dossier. In the verified example, active paths go from 2 to 1 to 2. A path returning to service establishes neither business recovery nor the cause of the incident.

1. An independent server authority must already own the Run-to-tenant, incident and canonical context binding. It must provision the E17 read grant separately. Never derive either from a browser upload or a service credential.
2. The trusted provisioner initializes a dedicated private SQLite database with `ObservedPlayStore.initialize()`. Supply the entire retained `publish_observed_sources_once` result to `record_exchange` alongside the original receipt and an independently retained play digest. Attaching does not publish, grant access or admit an incident.
3. One immutable play is allowed per Run. Exact replay is idempotent. Explicit actor links are required. Open the attachment database in read-only mode for serving. Protect this database as private source material. A digest check alone cannot establish its origin.
4. The private host calls `read_ontap_dossier(request, run_id, scoped=scoped, owners=owners, grant_store=grants, plays=plays, adapter=adapter)`. E17 resolves the session, owner, grant and canonical context before and after the callback. The attachment lookup matches issuer, audience, subject, tenant, Run, incident and context fingerprint in one query.
5. The separate Evidence service identity is checked by the receiver. The callback compares three GET results with the stored Evidence IDs and the original validated packets. Only an allowed result carries the bounded incident, phase, revision, identifiers, packet digests and simulator symptoms. No source bytes, access tokens or user identity enter the projection.

The viewer grant and service credential have distinct purposes. A changed context or grant revoked during the read suppresses the response. The two permission checks do not form a distributed transaction. Source hashes are independent of canonical E17 payload hashes.

## Provision from a retained exchange

Run this only in a trusted server process. Both the receipt and exchange must come from the server's own archive for the independently authorized Run. The reader needs a separate short-lived service identity scoped by the receiver. Never take the actor, grant, service token, Run ownership or expected play digest from a browser.

```python
plays.record_exchange(
    scope, owners=owners, receipt=original_play, expected_sha256=retained_play_digest,
    exchange=retained_exchange, adapter=evidence_reader,
)
```

The provisioner verifies the owner, the LAB play, the prior readback and all three acknowledgements. A fresh GET for each phase checks the server's Evidence ID and packet bytes. A second owner check runs before the play and viewer link are committed in one SQLite transaction. No database write lock spans the GETs. Serving a later dossier still requires a separate E17 viewer grant and fresh reads.

On a failed verification, keep the same original play, digest and exchange. Once the failure is resolved, repeat only `record_exchange`. An interrupted GET causes no new binding. A failed viewer insert rolls back both rows, including in SQLite autocommit mode. A conflicting existing binding is preserved. Never retry an uncertain publication or invent missing acknowledgements. If the exchange itself is incomplete, reconcile with the source service before provisioning. The lower-level offline `record` method is reserved for a trusted provisioner that already verified the IDs independently.

## Captured ONTAP play in the integrated LAB check

The PostgreSQL run now starts the repository's SAN simulator and mock storage API on internal Docker networks. It uses `storage_play.py` and the ephemeral observer to capture three original packets for `storage.block.ontap.path-loss`. The simulator Run is distinct from the Core Run. The job computes the file hash at capture time, stops the simulator services and retains the receipt only in runner temporary storage. It never uploads the raw packet file or Docker secrets.

The private provisioner can open the retained file in binary mode and call `load_ontap_capture(stream, file_sha256=retained_file_hash)`. The hash must be supplied by the trusted capture process. The loader bounds the input, checks the exact file bytes and validates the original packet identities, path counts, observer target and completed phases. It returns the receipt and canonical play digest expected by `record_exchange`. File and canonical hashes serve different purposes. Neither authenticates the source, grants viewer access or authorizes publication.

In the integrated job the same captured file feeds the existing one-shot Evidence publisher, the E17 attachment tests and the private GAMMA test. A missing capture fails the PostgreSQL check. The local SQLite tests retain a deterministic fixture. The CI exercise uses a disposable, provisioned Run and a signed in-process Evidence router. It establishes no installed connection, generic incident admission, live tenant authority, AI diagnosis or physical I/O. Only ONTAP block path loss uses this path. The other catalog scenarios remain local simulations.

[Code d4777e2ca5](https://github.com/alimtalbi-ata/aiops/commit/d4777e2ca5aac274cf4f6c7b90fe60678c9a805c) · [CI 51937249082](https://github.com/alimtalbi-ata/aiops/actions/runs/51937249082/job/160579508493) passed 10 controller tests, 26 capture, reader and E17 tests, and one Chromium test at three sizes. The SAN simulator produced a fresh synthetic ONTAP capture. The signed Evidence exchange inserted three packets and read all three back before writer login was disabled. The GAMMA panel displayed the receiver's three IDs and suppressed the next read after revocation. [Screenshots](https://github.com/alimtalbi-ata/aiops/actions/runs/51937249082/artifacts/17908375140).

Capture file SHA-256 for this run was `82fc15356a8f1e26b9f677309eb7778675e18ebcedeb9c1bdbe8cbe305e58fe1`. Fresh simulator identities and timestamps change it on every execution.

The [first capture](https://github.com/alimtalbi-ata/aiops/actions/runs/51936928875) stopped during the first phase. A [diagnostic run](https://github.com/alimtalbi-ata/aiops/actions/runs/51937106450) confirmed Node could start but still failed. The offline overlay explicitly resets the observer build definition. Compose built only the simulator and mock API. The job now builds `Dockerfile.observer` under the exact local image tag and checks it before starting the play. The controller and its tests are unchanged from the original branch. Each attempt used a fresh disposable stack.

## Earlier verification with a fixed play

[Code ecd123146b](https://github.com/alimtalbi-ata/aiops/commit/ecd123146b876650fbda52bff052386700ad7e97) · [GitHub Actions 51933508746, job 160567683069](https://github.com/alimtalbi-ata/aiops/actions/runs/51933508746/job/160567683069) · **24 passed, zero skipped**. This extends the [19-test pre-seeded baseline](https://github.com/alimtalbi-ata/aiops/actions/runs/51932781092/job/160565365210). That check had 14 runtime, three composition and seven reader tests.

The isolated PostgreSQL 16 job uses the pinned receiver migrations. Setup provisions an owned synthetic Run and two logins. In a separate process the existing publisher sends exactly three signed POSTs through the in-process FastAPI router. Each response must report a new insert. Three GETs confirm the packet bytes. The job checks the table holds exactly three rows and disables login for the writer before running the attachment and E17 tests. The reader process receives only the read-only database URL. The two log markers are `ONTAP_EVIDENCE_THREE_COMMITS_THREE_GETS_PASS` and `ONTAP_E17_SIGNED_SESSION_POSTGRES_READ_PASS`.

Tests cover wrong tenant, actor or service identity, skipped or altered phases, mismatched server IDs, interrupted reads, idempotent attachment, loss of ownership, transaction rollback, reopening the attachment database read-only, scope changes and grant revocation during a read. No Policy call, action submission or pending approval is expected.

The local 24/24 check uses a disposable SQLite receiver with the same in-process router and separate connections for writes and reads. To reproduce it, place three checkouts under a common directory.

| Checkout | Revision |
| --- | --- |
| demo | `ecd123146b876650fbda52bff052386700ad7e97` |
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

## Optional GAMMA panel

The optional view reuses the Run field in GAMMA's E17 verification section. Select the incident Run and press **Lire les observations**. The three cards show the baseline, path loss and return of redundancy with the corresponding Evidence identifiers. They leave the existing Verify verdict untouched. Changing the selection clears the cards. A new read immediately removes previous results. Failed, denied or malformed responses show a generic unavailable message. A grant change takes effect on the next read. There is no live push invalidation.

The host loads `gamma_observed_e17.js` after the GAMMA operator and calls `mountGammaOntap(read)` exactly once. The trusted host supplies an asynchronous `read(run)` callback. Its server side must call `gamma_ontap_panel(request, run, scoped=scoped, owners=owners, grant_store=grants, plays=plays, adapter=adapter)` from `gamma_observed_e17.py` with the current authenticated request. The browser only supplies the Run. The returned allowlist contains a schema identifier, Run, incident, phase, revision, path counts and Evidence IDs. No bearer, raw packet or tenant selection enters this interface.

The qualification loads the original GAMMA operator from [#1175](https://github.com/alimtalbi-ata/aiops/pull/1175) at `62557da6791ed31dd8b57400529b5711b2b12edf` (blob `8bb7d6cadefacd17baea264ed23af9fcbca57446`). Playwright supplies a process-local bridge to the signed test session. Browser network requests are intercepted. The test checks the three generated Evidence IDs and path counts at 1920×1080, 1600×1000 and 1440×900, clears the Run and revokes the grant. The next click must return no cards and cause no additional Evidence GET. This is a private LAB composition. The installed host still needs an authenticated transport, session lifecycle handling and no-store responses. No public route or dependency was added to the standalone image.

[GAMMA code cbaeecea91](https://github.com/alimtalbi-ata/aiops/commit/cbaeecea913f4552367ceb24b9cc1cf04ac5fe75) · [CI 51934166966](https://github.com/alimtalbi-ata/aiops/actions/runs/51934166966/job/160569775560) passed 24 PostgreSQL-backed suite checks and one Chromium test across three desktop sizes. [Panel screenshots](https://github.com/alimtalbi-ata/aiops/actions/runs/51934166966/artifacts/17905549966) have 14-day retention.

## Deployment boundary

Only the standalone image serves the new local scenario. Enterprise services remain unchanged. No public E17 route, remote IdP, live ingestion, installed GAMMA readback, AI diagnosis or remediation was exercised. The receiver generates Evidence IDs and acknowledgements. The integrated job now obtains the play from the running simulator. Service identity, signed portal login, owner and viewer grant remain controlled LAB fixtures. The remaining deployment step is to source the retained exchange and authority records from an installed server, then verify the private read and grant revocation before exposing any projection to GAMMA.
