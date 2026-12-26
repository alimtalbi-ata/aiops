# GAMMA LAB — fallback RAG (#1178)

Only POST /api/v1/enterprise-correlation/ai-review via AdvisoryRuntime.execute.
Dependency, preaction, modeled and historical readback paths are unchanged.
No automatic inference. Policy remains DENY.

Use a non-root LAB container with the branch sources, including the three dgx_*.py modules.
Verify network isolation, DNS and the exact installed model IDs from GAMMA before enabling.
No downloads. The two existing Ollama services use Qwen models despite the branch name.

- llm-analyst:11434 serves qwen2.5:0.5b-instruct
- llm-critic:11434 serves qwen2.5:7b-instruct

Set AIOPS_V3_GAMMA_CONTAINER_LAB=1, AIOPS_V3_GAMMA_DGX_LAB=1 and
AIOPS_V3_GAMMA_DGX_FALLBACK_LAB=1 at startup. The last flag defaults to 0.
Remove it and restart GAMMA to return to the previous DGX-only behavior.
Keep the updated ledger reader for routed records.

Each role waits at most 60 s for DGX and 120 s for its backup.
A two-role review can take up to 360 s plus application overhead.
The runtime shares one breaker across roles and reviews. Three consecutive primary failures
open it for 60 s, then one probe is allowed. Restart resets this in-memory state.
Caller deadlines discard late responses without cancelling remote work.
Invalid content stops the review. Critic challenges and abstentions are final.

Read the persisted review by review_id. Each role records the final configured model.
For backup responses dgx_attempt contains the unavailable primary receipt or null
if the breaker skipped DGX. CALLER_DEADLINE_OR_BUSY leaves request count, size and
latency unknown. Telemetry counts routing attempts including busy slots, not confirmed
network deliveries. Identity is not attested.

Local LAB check from v3-spike/vertical on 2026-12-26

    python3 -m unittest discover -s tests -p 'test_dgx_*.py' -v

20 tests passed, including SQLite readback, both roles, shared breaker, Critic
challenge, abstention, invalid verdict, dual timeout, delayed response and opt-out.
Model HTTP responses and historical inputs were simulated. Live inference, DNS,
container packaging and a real incident remain unverified.

## Live preflight from the server checkout

From v3-spike/vertical run python3 dgx_gamma_probe.py. This sends four synthetic
inference requests from v3-lab-enterprise-gamma-1 via rootless Docker, one per
DGX role and one per backup. Allow about seven minutes. The probe streams
checkout validators over stdin without installing files or restarting services.
No incident content is sent to models. The catalogue count is informational.
The fixed Critic input tests its schema independently of the Analyst result.
This is not a live workflow or a Learn qualification.

- Exit 0 means four valid responses (including abstentions), matching checked
  files and flags, enabled runtime and readable catalogue.
- Exit 1 from the probe means at least one provider check failed. A gaierror
  points to DNS resolution in the container. Docker failures can also exit 1.
- Exit 2 means all model checks passed but runtime checks were incomplete.
  DIFFERENT compares deployed file bytes to this checkout, not running Python
  bytecode. Inspect differences before changing the deployment.

Server tests reported by operator at 47b43db05f passed 20/20.
Local tests with simulated HTTP and DNS passed 22/22 including probe checks.

## Trial with the active LAB catalogue

Operator output at f2018ba08e showed valid DGX Analyst/Critic responses
(1.92/1.43 s) and backup Analyst/Critic responses (4.49/45.17 s). The installed
runtime was disabled, three routing modules missing or unreadable and the
catalogue empty. These measurements are independent synthetic requests.

From v3-spike/vertical on the Docker host run

    python3 dgx_gamma_trial.py --publish

This starts a temporary non-root container with the running GAMMA image ID,
the checkout mounted read-only and GAMMA's network namespace. It publishes
no ports and mounts neither the server audit volume nor the Docker socket.
It uses the existing HTTP API and does not change GAMMA's startup flags.

After topology preview, --publish creates missing DISK_FULL and DB_LOCK DEMO
incidents, Runs and Evidence through GAMMA's regular ingestion path. They
remain visible in the shared LAB catalogue. The two writes are separate.
If interrupted, inspect the printed stage and catalogue. Existing incident IDs
are reused. A partial write with missing Evidence will fail verification.
Omit --publish for read-only reuse of the two existing Runs.

The candidate reviews the returned history using a fresh clock and temporary
SQLite ledger. It verifies both the receipt and decision before exit. No prior
Learn data is loaded. A valid Critic challenge stays DISPUTED. An Analyst
abstention stops the trial before Critic. The ledger disappears on exit.
This does not activate AI in the live UI or claim remediation or Learn success.

24 local tests passed with simulated HTTP services, real scenario generators,
historical correlation, RAG and SQLite. Live Docker trial pending.

## Direct rootless LAB installation

The operator observed HTTP 503 at preview on the old container before any
publication. The underlying exception was absent from the client trace.
The live path now sends a fixed pair selector. GAMMA regenerates the canonical
batches and validates them against Twin before ingestion.

From v3-spike/vertical use python3 gamma_dgx_install.py install.
This briefly interrupts GAMMA. The installer uses Docker directly and keeps
the old Compose container stopped under the suffix -before-dgx. Avoid
Compose reconciliation until restoring it. The replacement reuses the image,
private networks, audit volume, loopback port and internal token. It mounts
committed Python sources from ~/.local/share/aiops-gamma-dgx read-only.
It is a LAB override outside the original image, not a signed deployment.
Custom Compose labels, aliases and service overrides are not replicated.

Startup failure triggers restoration. Once the AI status and catalogue
respond, publication failures leave the new runtime active and print bounded
relay diagnostics. Use python3 gamma_dgx_install.py publish to resume.
The review now uses the server AI endpoint and persisted decision readback.
Both DEMO incidents and the audit records persist across rollback.

Use python3 gamma_dgx_install.py restore to return to the previous container.
Older readers may not recognize the new fallback receipts.
No live installation was performed by the author.

## Integrate Twin after GAMMA activation

At 68d2124562 the operator reported enabled AI, Core and Twin HTTP 200,
then enterprise_context.py line 135 rejecting the graph before publication.
That condition covers missing mandatory nodes or more than 100 scoped nodes.

Run python3 gamma_dgx_install.py integrate on the rootless LAB host.
This host-only command reads GAMMA's Twin relay. For a missing base topology
it applies only the Twin inserts from the pinned kit/poc-seed.sql in a single
transaction to the named LAB postgres service. Existing IDs are preserved.
Type, edge identity or capacity conflicts abort the transaction. No fixture
incident or fixture Run is imported. The topology persists independently
of later HTTP publication and AI review. A complete topology skips SQL.
An oversized graph stops without deletion. The live review then uses the
active GAMMA service and its existing audit volume, without a restart.

## Operator evidence, 2026-12-26

GAMMA 68d2124562 and host integration 94a80627b7. Operator output showed
0 to 34 scoped Twin nodes and 51 edges inserted. Preview, ingestion, catalogue,
history, model review and persisted decision readback completed.

- DISK_FULL — RUN-810B5F456924D622
- DB_LOCK — RUN-6E6A59E17DBB29A1
- AI-74669bc24914488da1a04d588c9dc2cd
- Receipt ecc533269ea423810cea5ed49486043df44537ee3684e263ba1630eb38c03742
- Primary Nemotron Analyst SELECT_CANDIDATE 2571.371 ms
- Primary Nemotron Critic AGREE_CANDIDATE 2060.973 ms

CANDIDATE_ONLY with DENY. The observed sequence supports investigation.
No cause, remediation, recovery, new Learn entry or live failover is established.

In GAMMA, open AI invocation telemetry, enter the two Run IDs, choose
Read persisted measures and select the decision. For host-only readback use

    python3 gamma_dgx_install.py readback --review-id AI-74669bc24914488da1a04d588c9dc2cd

Omitting --review-id selects the latest exact pair. This command uses only
catalogue, telemetry and decision APIs. It does not create incidents or
invoke providers. The integrate and publish commands request a fresh review.

## Desktop readback upgrade

Run python3 gamma_dgx_install.py upgrade on the already activated LAB host.
Only GAMMA is replaced. Its previous container remains stopped for restore.
The mounted operator.html is the branch version. The existing audit volume,
image and loopback port are reused. Upgrade does not publish or run inference.

Open a catalogue incident to read the latest stored review for that Run.
The server verifies the entire Run set against the current DEMO catalogue
and checks the recorded decision, incident references and hashes. The UI
discards late responses when the selection changes. The model names,
review ID and receipt appear under Modèles, Runs et reçu. The display is
historical and never grants authority or asserts a remediation.
Use python3 gamma_dgx_install.py restore to undo the last replacement.
