# AIOps V3 — Enterprise / Demo architecture contract
Status: user-approved target architecture, 2026-12-20. Implementation and qualification pending.

Enterprise is autonomous. Demo is optional and depends only on versioned Enterprise integration contracts. No reverse dependency.
Enterprise owns Core, Evidence, Twin, Analyst, Critic, RAG, Policy, Worker, Temporal, Verify, Learn, GAMMA, observability, ITSM and orchestration.
Demo owns NovaShop/S3 fixtures, SAN/NAS/datacenter/network simulators, bounded load generators, faults, demo data and benchmarks.

## Acceptance gates
- Enterprise installs and operates without Demo.
- Demo detects installed Enterprise and negotiates API versions and capabilities before connected operation; incompatible or unknown contracts fail closed.
- Separate OCI BOMs, signatures, image namespaces, Compose projects, volumes, configuration and identities.
- Network connections explicitly authorized through versioned interfaces; no direct Enterprise database access or Docker socket.
- Enterprise updates do not require Demo rebuild when contracts remain compatible.
- Demo removal never deletes Enterprise containers, networks, volumes or data.
- Independent qualification receipts plus interoperability tests, including Enterprise-only, compatible connection, incompatible rejection, upgrade and removal.
- Synthetic data is explicitly classified and does not grant production action authority.

## PR 1136 current gaps
Current offline Storage package and addonctl are candidates, not signed OCI. Existing isolated startup is not Enterprise detection or interoperability. No connected installation may be claimed until compatibility and authorization gates pass. Historical GAMMA tests are reference tests, not a deployed UI integration. Capacity overlay that changes Enterprise Policy/Worker must not be installed by Demo.

## Controller integration checkpoint
`democtl check-enterprise` and `install-all --enterprise-contract` reuse the proposed local document validator. The latter requires a compatible document before preflight. This is not discovery, authentication, authorization, or connected interoperability. The proposed synthetic_ingest/evidence_read names must be mapped to actual versioned Enterprise APIs before connected use. Default-branch code searches for these names, openapi, evidence and ingest returned no matches; search coverage is inconclusive, so inspect the pinned Enterprise source and distribution rather than inventing endpoints. Keep LAB-only and production DENY. The sibling san-sim/enterprise_compat.py must be included in the Demo distribution. Require exact SHA CI evidence for the 17 controller tests before qualification.

## Existing Enterprise source interfaces located
Reference: `lab/e17-current-pin-gate-20261220:.github/workflows/v3-poc-source-kit.yml`, jobs config and real-services. Source recipe posts synthetic evidence to `/api/evidence` (Evidence internal port 812), with source, claim, confidence, provenance.run_id, provenance.synthetic=true, payload. GAMMA recipe reads `/api/v1/incident-context?decision=simulate`; existing browser test intercepts `/api/v1/enterprise-search`. Core/Twin/Evidence/Policy health ports 810/811/812/813. These are source recipe observations, not a versioned external API guarantee or signed OCI runtime proof. Reuse existing HTTP contracts after verifying authorization and read semantics; do not copy SQL seeding or direct DB checks into Demo. Do not expose internal ports or create duplicate APIs. Next: inspect actual Evidence handlers and GAMMA context client, then qualify a synthetic run through approved interfaces on a disposable receiver.

## Evidence implementation audit
Inspected `app/evidence/main.py` and `v3-spike/kit/compose.poc-source.yml` on Enterprise reference branch. FastAPI version 2.0.0; POST /api/evidence, GET /api/evidence?run_id=..., GET /api/evidence/{eid}, GET /health and /metrics. General evidence handlers have no explicit token check; do not expose or connect Demo directly until authorized boundary is established. Deduplication is by source + payload hash, not run ID: include unique run identity in synthetic payload as well as provenance to avoid cross-run collisions. Source compose binds Evidence to loopback dynamic port. The authenticated internal E32 cache readback is fixed-scope and not a generic Demo API. `enterprise_context.py` already validates synthetic identities, modeled vs measured telemetry, datacenter scenario scope. Reuse those constraints; no new API or direct DB access. Source inspection only, no runtime proof.

## Storage -> Enterprise real-source interoperability qualification (2026-12-20)

The optional Demo workflow `.github/workflows/v3-demo-lab-addon.yml` now has
`storage-enterprise-core-evidence`. On an isolated GitHub-hosted runner it
starts the existing `compose.poc-source.yml` Enterprise source services, uses
`storage_ingestion_adapter.publish_lab("storage.block.powermax.path-loss", 1, ...)`,
and preserves `demo-storage-enterprise-core-evidence/receipt.json`. This is
**source-services LAB interoperability**, not a cold OCI Enterprise install,
not OCI Demo installation, and not a production authorization.

The existing `v3-spike/vertical/core_ingest.py:create_and_persist` implements
Core incident/run creation, authenticated canonical run readback, Evidence
persistence, **independent Evidence HTTP readback with payload/provenance/hash
comparison**, and server-owned Policy `SIMULATE/OBSERVE` audit. Reuse this
chain rather than duplicating ingestion. `storage_ingestion_adapter.py`
validates the 42 modeled scenarios and the returned canonical incident
digest, 4 distinct Evidence references and safety classification. The
`test_storage_ingestion_adapter.py` suite covers 84 distinct
scenario/tick incident identities and foreign/forged receipt rejection.

Qualification is **PENDING until the exact job and its artifact pass**. Even
on PASS, this proves only one PowerMax modeled signal batch against a
disposable Enterprise source receiver. It does not prove a physical SAN
failure, signed OCI receiver, full 42-scenario connected coverage, GAMMA
display, Verify/Learn, tenant ACL, or an authenticated generic Evidence API.
The publisher is an explicit opt-in LAB function and is not exposed as an
automatic Demo startup action. Enterprise remains installable without Demo.

Next acceptance steps, without retesting already qualified components:
1. Inspect the exact `storage-enterprise-core-evidence` job log and archived
   run/evidence receipt. Fix only an observed failure.
2. On the same disposable receiver, verify the run appears through the
   existing GAMMA/NOC authenticated read interface; preserve its response
   tied to the same run ID, without inventing a new endpoint.
3. Qualify an independently signed Enterprise cold receiver and optional
   Demo OCI connection/removal before claiming OCI interoperability.


### Native GAMMA modeled selection (LAB only)

The existing `vertical/http_demo.py` POST `/api/v1/ingest/create` accepts exactly
`campaign`, `scenario_id`, and `tick` for modeled selections. It regenerates
signals using Enterprise's simulation clock, validates a single resource against
Twin, then calls `create_and_persist`. The request requires JSON, matching
loopback Origin and a body of 1–4096 bytes. Origin is not authentication.

Demo's `prepare_selections` is offline only. Its source digest identifies the
input campaign, not the regenerated Enterprise payload: simulation timestamps
may differ. A future isolated integration test must independently read back
the persisted run and Evidence and verify scenario, tick, resource and synthetic
scope. No automatic retry of writes; no live service or production admission.
Enterprise remains independent of Demo.


### Reuse existing real-service qualification

Use `kit/poc-expanded-cmdb-smoke.py publish datacenter` and its readback mode
from the existing source POC workflow as the reference, not a duplicate
persistence engine. It checks 52 nodes, 90 edges, eight distinct runs and
32 distinct Evidence IDs, scenario bindings, historical correlation and
eight GAMMA context readbacks. Its deliberate replay tests are not automatic
retries after ambiguous failures. Publication uses create_and_persist directly,
not the native GAMMA POST route. Source-built qualification does not prove
signed OCI interoperability. Preserve the existing hosted-runner and loopback
guards. Require exact commit and successful run evidence before claiming PASS.


### Datacenter LAB bridge — exact CI qualification (2026-12-20)

The optional `release-lab/demo_canonical_ingest.py:publish_lab_batches` accepts
the existing validated eight-batch campaign and an **injected trusted publisher**.
It does not create an Enterprise client, mutate Enterprise, retry writes, or
assert independent readback. It stops on invalid responses, duplicate Run or
Incident IDs, or an ambiguous transport failure. It returns
`independent_readback_qualified: false` and
`gamma_browser_readback_qualified: false`.

GitHub Actions controller run
https://github.com/alimtalbi-ata/aiops/actions/runs/50682725411
completed SUCCESS on commit
`d177a7f86871db3baaf28ea63bcd2981c930588c`.
This is **fixture-based bridge qualification only**, not eight live submissions.
Earlier full Demo five-job qualification:
https://github.com/alimtalbi-ata/aiops/actions/runs/50681975140
at `710cf416c56f60ff852f75da1411e9777ba65df5`.
Later commits must not inherit that full package qualification automatically.

Before adding another end-to-end harness, reuse and inspect
`kit/poc-expanded-cmdb-smoke.py publish datacenter`: it already implements
eight source-service Run publications, 32 Evidence IDs and GAMMA context
readback. The remaining product-level gap is **signed Enterprise OCI cold
receiver + independently installed optional Demo OCI + browser-visible
GAMMA/NOC confirmation tied to the same Run IDs**, not another mocked
campaign or another standalone source POC.


### Qualified source baseline for OCI convergence

Source push SHA `527527e57e2939e0dfd51dc81650c9222136ac16`,
run 50682806753, job 156392002808: real-services SUCCESS, including
Datacenter durable readback and combined inventory (24 runs, 96 Evidence).
Artifact 17388862682 (expanded CMDB), SHA256
`c6aa6daf75a2e7f3eb600f82bac8afc44eee062934566c1548375dd7a6ee1c2c`
is the GitHub-reported archive digest; contents not independently inspected.
This is a source baseline, not OCI qualification.

For OCI acceptance, reuse signed Enterprise and Demo distributions, verify
their independent trust roots and image inventories, start Enterprise alone,
then install Demo in separate projects. Use the supported application APIs
for synthetic publication and readback; do not transplant source-only SQL
seeding or source Compose port discovery into the installer. Compare the
scenario coverage and durable identities, not timestamp-dependent hashes
across unrelated campaigns. Stop/remove Demo without volumes deletion and
recheck Enterprise health and previously persisted Evidence. Record exact
distribution digests, commit, run, and artifacts. No production authorization.


### Exact qualification checkpoint — 20 December 2026

The optional Demo workflow run
https://github.com/alimtalbi-ata/aiops/actions/runs/50683394506
completed **5/5 jobs SUCCESS** at branch commit
`902dd2235fb15a5c56865d0d42cae77997a3d414`:
`package`, `receiver`, `novashop-isolated`,
`storage-gamma-contract`, and `storage-enterprise-core-evidence`.
The receiver verifies its Demo package independently; the NovaShop job
exercises the isolated physical LAB campaigns; the Storage interop job
uses disposable Enterprise **source** services. These are three distinct
proof scopes, not a single signed Enterprise+Demo installation.

Source workflow https://github.com/alimtalbi-ata/aiops/actions/runs/50683394508
has confirmed `config` and `real-services` SUCCESS. `rootless` and
`capacity-preparation` were still in progress at this checkpoint; do not
inherit the previous run's PASS for these jobs on the new commit.
Earlier source run https://github.com/alimtalbi-ata/aiops/actions/runs/50682806753
confirmed `config`, `real-services`, and `rootless` SUCCESS, with
`capacity-preparation` still pending at last observation.

**Remaining release gate, not covered by the five-job Demo PASS:** independently
verify the signed Enterprise cold receiver; start it alone, then install the
optional signed Demo receiver without replacing any Enterprise image,
configuration, project, volume, or identity. Capture the same canonical
Run/Evidence IDs through the authorized Enterprise API and actual GAMMA/NOC
browser, then stop/remove Demo without deleting volumes and verify Enterprise
health and the same persisted records. Preserve exact SHA, producer and
receiver job IDs, distribution digests, screenshots, and failed/abstained
checks. Do not equate fixture screenshots with installed runtime readback.


### Historical evidence references (not combined OCI acceptance)

- Demo run 50683394506, source 902dd2235fb15a5c56865d0d42cae77997a3d414: all five jobs SUCCESS.
- Storage offline candidate artifact 17389545689, archive SHA256 6b02c37962f235478c25efcc44d3344974e11b713b806d621e1d8766fb23a912.
- Enterprise GAMMA transport receipt artifact 17329102882, run 50535609575, source b6757527d7724b33d97d6333f75f46e321f63768, archive SHA256 7d0e444bc99e903f81aee0b1e45f9afdd57a7a9050a2eece85fd85eddddfc6ae.
- Archive digests are provider metadata, not independent content verification.
- The transport receipt is not an Enterprise image distribution. Do not substitute it for the signed distribution or its independent trust root.


### Existing Enterprise distribution admission

Reuse .github/lab-pins/full-enterprise-7001b19.json (Git blob
63c83a8758363e64c3d88e9a886b4fc0240f4ce4, identical on the historical
receiver b6757527 and Demo branch at inspection). Producer run 50532633100.
Use the existing full_enterprise_producer_pins.verify_qualified_gamma_oci
gate before staging or importing. The two archives expire on 2027-01-02;
do not bypass expiry or replace the pinned key with a bundle-supplied key.
This reference is not a new signature verification or runtime result.

### Native GAMMA Evidence qualification boundary

Reuse release-lab/installed_latency_845.py as the existing browser contract reference: 1920x1080, one synthetic incident, four unique Evidence IDs and payload hashes, native dynamic context, simulated policy, no dispatch or measured Learn. Its exact source e4e006cff5cd36828135a31c550b767aaad444d3 and producer 50549280079 guards must not be bypassed to claim qualification of the different 7001b19 Enterprise distribution. First verify the signed installed API contract for that producer. A separate LAB campaign must retain the exact run/incident and four Evidence ID/hash pairs, read them back after Demo removal, and reject any production or action authorization. Existing resource-only continuity and bounded SQL fingerprints are not substitutes for this nonempty API proof.

Exact source inspection at 7001b19b20faf8d466a1f1eeb09244a623874723, v3-spike/vertical/http_demo.py: POST /api/v1/ingest/create accepts exactly campaign, scenario_id, tick for modeled selection, selects existing V2/V3 libraries, validates the graph and one enterprise root, then calls create_and_persist. GET /api/v1/incident-context/dynamic?run_id=... invokes dynamic_context with verified signals and returns core, context, copilot and optional enterprise_context, production_authorized=false. This confirms source-level API compatibility only, not the installed signed image or live endpoint. Use native selection rather than raw signal reconstruction; verify graph admission and exact Evidence identities on actual installed runtime before claiming PASS.
