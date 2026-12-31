# Enterprise / DEMO thin OCI contract (LAB)

This is a non-deploying increment beside the existing LAB kit. The Enterprise base
owns persistent services (Core, Twin, Evidence, Policy, Worker, GAMMA, PostgreSQL,
Temporal). The DEMO add-on requires the Enterprise LAB v1 interface and does not
contain those images or replace the existing installation and offline transport.
No production authorization, L4 release, CENTRAL update, or vendor integration is
established by this contract.

## Coverage as audited

* The discovery projection has 78 incident types, including 16 storage-vendor
  reference incident mappings. Discovery is not equivalent to an executable fault.
* E10 has 16 model-generated scenarios (compute, device, application, database,
  identity, network and storage); V2 has 16 guided scenarios; V3 Datacenter has 27
  guided scenarios. All 16 canonical storage reference types now link to guided
  source definitions: six SAN (paths, latency, capacity, controller, replication,
  fabric), five NAS (quota, protocol, node, latency, snapshot), five object
  storage / S3 (capacity, HTTP errors, redundancy, replication, authorization).
  Seven new typed assets and fifteen relationships bind these to Payments or HR
  in the correct site. Every scenario has its own artifact; the storage-guided
  coverage artifact depends on the 16 canonical modules. Vendor platform names
  remain reference mappings, not claims of vendor SDK connectivity or physical
  fault injection. A changed shared seed requalifies its dependent modules.
* NovaShop has ten instrumented LAB scenario definitions including API, Gateway,
  PostgreSQL, Redis and S3 down/latency/missing media. Its existing separate
  qualification workflows remain the authority for observed evidence; this
  package alone does not establish a successful run.
* Facility power/cooling now has six guided scenarios: UPS battery and input power,
  PDU outlet, PSU redundancy, site supply and cooling. The seed contains five
  assets, ten relationships, and the explicit dependency path from Payments via
  ESXi, PSU, PDU and UPS to site supply; cooling is a separate dependency.
  All six use the existing four-signal guided ingestion and readback contract.
  They describe potential exposure only: upstream loss or loss of one redundant
  PSU is not proof of a service outage. Physical acquisition and recovery remain
  unqualified. E14 deterministic profile rosters and historical plan hashes stay
  intact. The facilities coverage artifact depends on the six individually hashed
  scenario modules. Since the shared datacenter seed changed, its dependents need
  requalification, not an Enterprise restart.
* Existing source catalogs are projected, with classification intact. This is
  not a new runtime scenario catalog or a claim that every type is executable.

## Build, inspect and compare

From this directory, in a repository checkout:

```sh
python3 -m unittest -v test_demo_addon
python3 demo_addon.py build /tmp/addon-v1
python3 demo_addon.py verify /tmp/addon-v1
# After a source change, use a different new directory:
python3 demo_addon.py build /tmp/addon-v2
python3 demo_addon.py plan /tmp/addon-v1 /tmp/addon-v2
python3 demo_addon.py plan-bom /path/to/old/image-bom.json /path/to/new/image-bom.json
```

The OCI image-layout index names modules, each with a separate content-addressed
artifact manifest and JSON payload (no bundled third-party executable layers).
Catalog types are grouped by domain; scenario descriptors, seeds, and NovaShop
service references/configs are independently hashed. Dependencies are explicit;
a modified module marks dependent scenarios for requalification without claiming
that Enterprise must restart. An Enterprise BOM diff reports changed exact
image digests separately. Nothing is applied automatically. A separate local LAB configuration store can
activate verified snapshots and restore earlier activated snapshots without
rewriting unchanged OCI objects; runtime update/rollback remains a separate gate.

NovaShop uses the existing Swarm stack, config files, and seed. Common stack
metadata and each service's image reference are separate modules. Standard
upstream images are references only; the owned NovaShop API is also a reference
to an externally built image. The source tag is not an immutable lock.
Resolve the configured repositories using an authorized registry, then supply
a JSON object of all eight keys (api, nginx, postgres, redis, prometheus,
blackbox, s3, grafana) mapped to the matching repository@sha256:digest. The
render command rejects missing keys, mutable tags and substituted repositories:

```sh
python3 demo_addon.py render-novashop /tmp/addon-v2 /path/to/image-lock.json /tmp/novashop-config
```

This renders the existing LAB configuration with exact external references,
including nginx, monitoring, Grafana and seed SQL. It does not resolve digests,
pull, install, run Docker, configure a host or deploy. Existing LAB-only example
credentials and network configuration must not be used in PROD. For components
installed as OS packages in the future, use explicit package/version/repository
references plus text configuration and health probes, never packaged third-party
binaries. No host packages are necessary for this static contract.

Hashes validate content integrity, not publisher identity. This new LAB add-on
does not require a signature for the local build/plan. Existing release signing,
offline OCI byte transport, installer gates and production controls stay unchanged.

## Remaining qualification

A real clean Enterprise installation, configured add-on runtime startup via
resolved upstream registries, per-module update/rollback with persistent state,
all missing physical fault producers (including hardware/power), and end-to-end
Core/Twin/Evidence/Policy/Worker/GAMMA/Chromium read-back are not qualified by
this static contract. Treat them as explicit follow-up gates; never publish
a PASS for those based on the layout tests.

## Activate and roll back the configuration store (LAB only)

The separate installer does not require Docker, apt, root or signatures. It
creates a private store in a new directory, validates the OCI payloads, caches
only missing content-addressed objects, and atomically switches the active index.
A lease on the expected active index prevents stale updates; retained indexes
allow rollback without re-downloading or rewriting unchanged modules.
No application is started and no Enterprise service is modified or restarted.
The store is configuration-only and is not a trusted package registry; use
authorized source layouts and image locks.

```sh
python3 demo_addon_install.py install /tmp/addon-v1 /tmp/addon-store --environment LAB --expected NONE
python3 demo_addon_install.py status /tmp/addon-store
# Copy the active SHA from the status receipt:
python3 demo_addon_install.py install /tmp/addon-v2 /tmp/addon-store --environment LAB --expected "$ACTIVE_V1"
python3 demo_addon_install.py render-active /tmp/addon-store /path/to/image-lock.json /tmp/novashop-config-v2 --expected "$ACTIVE_V2"
python3 demo_addon_install.py rollback /tmp/addon-store "$ACTIVE_V1" --environment LAB --expected "$ACTIVE_V2"
```

All nine existing and five additional installer tests cover immutable module
updates, cached-object reuse, idempotency, stale leases, invalid production
requests, corrupted objects, interruption before the active pointer switch,
rollback, and configuration rendering from the selected snapshot. A change to
one S3 scenario adds two objects (module payload and manifest), marks its
coverage dependency for requalification, and preserves every prior object.
This does not prove installation of external services or application-level
recovery. Retained objects and history are preserved deliberately; automatic
garbage collection is not implemented. The store is intended for a private,
local filesystem supporting atomic rename, fsync and advisory locks.

## Disposable runtime qualification from the active add-on

The new `v3-demo-addon-runtime.yml` workflow uses the same source NovaShop
stack and actual probes, not a second application. On a fresh GitHub-hosted
runner with a local Docker socket it builds the add-on, activates its index,
pulls the seven standard images directly from their configured repositories,
resolves each exact repository digest and verifies its engine identity. Only
the owned API is built from checked-out source and pushed to an ephemeral
loopback registry; this narrowly allowlisted repository is accepted for API
configuration. No upstream image layers are exported or bundled in the add-on.

The disposable fixture starts from the rendered active configuration. Verification
requires all nine services and eleven running tasks with the expected image
identities, healthy Redis and PostgreSQL, S3 media and an idempotent committed
order. The existing Chromium/Grafana capture requires real positive traffic.
Receipts preserve the source SHA, active index and rendered configuration hashes.
This CI test is not a deployment to a persistent environment. It does not qualify
Enterprise service startup, physical hardware faults, Worker execution, or
operational rollback. No remote Docker daemon or self-hosted runner is allowed.

## Persisted measured incident and GAMMA

The disposable runtime workflow additionally interrupts only the exact
digest-bound S3 fixture by setting its replica count to zero. It checks the
unchanged service identity/specification, the three HTTP 503 media responses,
catalogue and order continuity, and restores the original replica count in a
finally block. The recovered media are compared by SHA-256. No AIOps Worker
is invoked, no production action is authorized, and the fixture is removed.

The actual Prometheus observation is published using existing Core/Evidence
ingestion with Policy DENY, then independently read after service restart.
The NovaShop read-only context maps the exact event to the canonical four
Twin nodes (S3 and three media capabilities, not orders), compares complete
signal and Evidence hashes, and displays the actual metric in GAMMA. The
read-only endpoint alone opts in to this mapping: existing simulation,
execution and admission contracts are not widened. A real Chromium test
asserts the measured value, threshold, Run and Evidence binding, potential
scope, and absence of browser writes. This is a new pending qualification,
not evidence of an actual datacenter hardware fault or production outage.

### Redis continuity and incident isolation

The same disposable runtime supports a separate Redis replica-count test
with a strict image/service/specification fence. Prometheus must observe Redis
unavailable while PostgreSQL remains healthy. The catalogue must remain
available, a new order must commit, an existing order must replay, and the
new order must replay after Redis restoration. A failed measurement restores
the exact service in the finally block without issuing an incident receipt.
The observation is published using an independent Run and Evidence record.
Redis exposes only the catalogue as a potential capability. Chromium switches
between the S3 and Redis dossiers and rejects cross-Run evidence contamination.
No Worker or production action is authorized.

### PostgreSQL outage and business recovery

The runtime workflow adds a separate PostgreSQL campaign. It checks the
digest-bound service ID, entire service specification and exact persistent
database volume before changing only the replica count. The campaign requires
fresh Prometheus observations before, during and after the interruption.
Redis and S3 must remain healthy. A warm catalogue may continue to respond
until its cache expires; the campaign waits for the database-specific
HTTP 503 from the catalogue and requires the order endpoint to reject creation
and replay with its database-specific HTTP 503. Gateway-only errors do not
count as business evidence. Three S3 media must remain available and retain
the same byte hashes throughout.

Restoration preserves the volume. The original order must replay with the
same identity, the rejected order must commit exactly once after recovery,
and its subsequent replay must retain that identity. Failure restores the
exact service without issuing a successful observation receipt. The database
observation has its own Run, Evidence and Twin context (database, catalogue
and orders). Chromium switches to both other incidents and back to the
database context without writing or mixing evidence. Runtime and Chromium
qualification must pass on the disposable hosted runner before claiming
this scenario is qualified; this is not a production or physical datacenter
qualification. No Worker is invoked and Policy remains DENY.

### Gateway availability and isolation

A fourth runtime campaign changes only the exact disposable Nginx service
from two replicas to zero and restores both in a finally block. The gateway
Prometheus blackbox probe must fail while independent API replica probes
and PostgreSQL, Redis and S3 observations remain healthy. All five external
business routes (catalogue, order replay, image, text and video) must be
unreachable or return a gateway-only HTTP 502/503/504. Application-originated
errors do not qualify. Transport failures are recorded without inventing an
HTTP status. After restoration the prior order must retain its identity, a
new order must commit and replay, and the media bytes must match. The
gateway event is bound to an independent persisted Run and Evidence record;
the Twin exposes five potential capabilities, not a backend outage. Chromium
switches between all four dossiers without mixing evidence or making writes.
Qualification remains pending until the disposable CI passes; no production
or physical network fault is established by this campaign.

### Partial API capacity loss

The disposable runtime additionally reduces the exact NovaShop API service
from two replicas to one, never to zero. Actual task and running container
identity are checked alongside the digest-bound service specification.
Prometheus must observe one of two expected healthy API replicas while the
gateway, PostgreSQL, Redis and S3 remain healthy independently. All five
business routes must remain available at the reduced capacity after
convergence; both a new order and a prior-order replay must succeed.
The original survivor must remain, both replicas must return, and one new
task identity must be observed. Media hashes and order identities must
remain unchanged across restoration. The independent persisted Run shows
measured replica capacity (not a total outage) and potential capability
exposure in GAMMA, with a two-segment capacity visual and isolated selection
across five incidents. This tests single-node Swarm replica recovery, not
physical host failure or a production action. Runtime and Chromium
qualification are gated by the hosted CI.

### S3 latency while media remain available

The sixth incident uses the existing bounded TCP latency proxy on the
disposable stack, with the fixed 800 ms first-response delay. Only the API
service S3 endpoint changes, from the direct S3 endpoint to that proxy and
back in a finally block; exact service identity, image, replica count and all
other service configuration are preserved. Each rollout requires two actual
running digest-bound API tasks. Prometheus measures the S3 dependency probe
duration above 0.5 seconds, while the independent S3 availability, API,
gateway, database and cache observations must remain healthy. All three media
routes must return HTTP 200 and their byte hashes must be identical across
phases. Each measured public-media duration must exceed 650 ms during the
incident and decrease by at least 300 ms after restoration (also compared
with the baseline). Catalogue and order continuity, including idempotent
replay, are required. The exact S3 latency event is persisted independently
from the S3 outage; GAMMA displays its measured milliseconds and threshold.
The archive retains before/during/after observations and media durations.
This is isolated application-to-storage latency, not physical network or
datacenter qualification, and remains pending until CI and Chromium pass.

### API traffic above the operating threshold

A seventh campaign generates bounded read-only catalogue HTTP requests on the
disposable loopback gateway only. Twelve pacing workers target at most 60
requests per second, for at most 90 seconds and 5,400 attempts; all pacing
workers stop in a finally block. The independent Prometheus one-minute API
request rate must cross 40 requests/s, and return to at most 5 requests/s
after the workload stops. At least 99 percent of the load attempts must
succeed, with a successful average rate of at least 40 requests/s. All five
business routes remain available at the measured high load, a new order and
an existing order replay succeed, and identical media and order identities
are verified across phases. Both API task IDs and the entire digest-bound
service specification remain unchanged, and the independently observed
gateway, API replicas, database, cache and storage remain healthy. GAMMA
shows the actual request rate and threshold of its own persisted Run and
Evidence; it does not equate high traffic with saturation, latency or outage.
No Docker mutation is required by this campaign. Runtime qualification awaits
the disposable hosted CI and Chromium readback.

## Kubernetes · compatibilité avec Enterprise GAMMA

Depuis la racine des sources DEMO, définir STORE sur le magasin LAB, ENTERPRISE
sur le répertoire des sources Enterprise et ACTIVE sur le digest du reçu
d’installation. Le contrôle est en lecture seule.

```bash
python3 v3-spike/kit/release-lab/demo_addon_install.py sre-active "$STORE" "$ENTERPRISE" --expected "$ACTIVE"
```

Le contrôle compare le catalogue V2 et les deux fichiers SQL des deux dépôts.
Il vérifie ensuite les contenus actifs de seed-base, seed-expanded,
scenario-k8s-capacity et scenario-pod-crash-loop sous verrou. Le lien Twin
POD-PAY → K8S-PAR indique une dépendance, sans établir de causalité.
Une mise à jour S3 peut modifier le digest global sans modifier ces quatre
modules. Utiliser alors le nouveau reçu. Si un contenu diverge, le contrôle
échoue sans changer la sélection. Revenir au digest vérifié avec rollback
puis répéter le contrôle. Aucun redémarrage Enterprise n’est demandé.

La CI conserve sre-active.json et enterprise-revision.txt avec le reçu.
Elle rejoue séparément le test Kubernetes de la révision Enterprise épinglée
dans le workflow, avec fournisseurs IA simulés et relecture SQLite. Ce contrôle
ne démarre ni cluster, ni modèle, ni application et ne qualifie pas un déploiement.

## GAMMA NOC and local recording on an installed snapshot

The LAB release adds 47 independently addressed resources (nine Grafana JSON
boards, 37 reference PNGs and the browser copilot source) and one gamma-studio
contract to the 102 existing modules. The contract binds the HTML, CSS and guide
containing the recorder to the matching Enterprise checkout. A single board
change requalifies its own module and gamma-studio. It does not replace the
other dashboards or restart Enterprise. The add-on excludes application images,
private recordings and user marker files.

Run from v3-spike/kit/release-lab after installing the matching layout. Use the
active digest from the installation receipt and a private absolute store path.

```sh
export GAMMA_OCI_STORE=/tmp/addon-store
export GAMMA_OCI_ACTIVE="$ACTIVE_V2"
python3 demo_addon_install.py gamma-active "$GAMMA_OCI_STORE" --expected "$GAMMA_OCI_ACTIVE"
export GAMMA_OCI_UI=LAB_OFFLINE GAMMA_OCI_NOC=1
cd ../../vertical
python3 http_demo.py
```

Open the loopback address printed by the server. With this profile the server
loads verified resources from the active store and rejects a missing, stale or
incompatible revision. It never substitutes loose NOC files. After an update
or rollback, relaunch this LAB listener with the matching checkout and active
digest. The existing qualification campaigns also require GAMMA_OCI_CANDIDATE
as documented in GAMMA-OCI-QUALIFICATION.md.

The readback receipt checks byte identity, host compatibility and dashboard
identities. It grants no runtime or production authorization. The Chromium
qualification builds and installs a disposable layout, deletes that layout,
then checks S3, Redis, vCenter, historical decisions and local replay through
the installed snapshot. Recording requires consent and stays in the browser.

### Compare a recorded incident with the active LAB diagnosis

1. Open a generated Run or choose **Scénarios joués · NovaShop**, select a
   recovery report and use **Vérifier dans Core**. Inspect the three phases
   and the catalogue and order probes. Missing smoke data remains unscored.
2. In **Bilan d’exécution**, export the JSON after loading the relevant
   evidence and optional video. To review it later, open the active dossier
   and select **Comparer ce rejeu avec un bilan** or use the reference field
   directly. Choose one previous gamma.execution.v1 file (256 KiB maximum).
3. Reopen the video and marker JSON separately in the recorder. Matching
   Run, incident, video digest and marker count link the video to its review.
   Markers only seek within the clip. Local files are not authenticated.

The table compares recorded controls, potential Twin nodes, recovery values
and available analyst/critic opinions. A changed opinion alone does not
establish a regression. Different evidence, bindings or node sets permit
descriptive comparison only across Runs of the same scenario. For a single
Run, mismatched evidence or binding is rejected. Missing or unscored controls
do not count as improvements. Switching dossiers clears the reference.
The reference stays in memory and never feeds the active export, Core or
the generator. Playback neither injects another fault nor invokes a model.

### Follow one incident in the GAMMA studio

Use **Nouveau scénario ou dossier enregistré**. The selector lists the two
latency scenarios and adds validated Twin scenarios after catalogue loading.
Import CMDB readback or NovaShop recovery reports using the existing source
buttons. The selector then lists the loaded Runs, including both reports
when comparing NovaShop campaigns. Clearing a source removes its choices.

Selecting an option does not send a request. **Lancer en LAB** invokes the
existing generator. **Relire dans Core** reads the selected Run and checks
the archive against its evidence. A failed read never triggers a new launch.
Local reports remain unauthenticated.

The active Run appears above the six shortcuts. Check its ID before reading
the proofs, business probes, potential Twin exposure, diagnostic opinions,
optional video and execution review. Missing probes remain unmeasured.
Opening a shortcut never calls a model or starts a capture. Recording still
requires consent and the browser tab picker. Export the review before
switching Runs. PROD DENY and L4 HOLD remain in effect.

### Read the diagnostic assessment

**Diagnostic** opens the current execution review. The JSON export includes
`diagnosis` (`gamma.diagnosis.v1`). The assessment is recomputed from the
active Run. An imported comparison file cannot grade the current dossier.

- The seven criteria cover scenario identity, symptoms, potential Twin
  dependencies, business probes, the SRE check, abstention without signals
  and observed recovery. They remain separate from root-cause confirmation.
- The CMDB report grades 43 scenarios. Each needs two roles on the full
  input and the same two on masked input. Full answers must cite the required
  signals and select the expected check. Masked answers must abstain.
  The studio joins results by Run, scenario and binding digest. Correctness
  uses assessed answers as denominator. Coverage includes all four slots.
- NovaShop compares the recorded trigger with the collector profile and
  checks the Twin root, dependent capabilities and relation types. Recovery
  requires the validated three-phase report and a successful order replay.
  Displaying an SRE recommendation does not establish that it was followed.
- Any contradiction gives MISMATCH. Without one, missing criteria give
  INCOMPLETE or NOT_EVALUATED if nothing was assessed. MATCH requires every
  criterion in the corresponding group. A complete CMDB answer set can
  therefore coexist with an incomplete operational assessment.

No new inference or action is performed. Local files are not authenticated.
Run `node check_gamma_qualification.cjs --diagnosis-only` from the vertical
directory to compare the ten Twin profiles with the Python collector.
