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
image digests separately. Nothing is applied automatically, and rollback means
retaining the previous layout/lock for a separately qualified update procedure.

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
