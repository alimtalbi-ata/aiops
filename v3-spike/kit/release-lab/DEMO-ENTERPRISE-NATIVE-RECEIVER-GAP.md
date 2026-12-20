# Enterprise + Demo — signed receiver qualification audit (20 Dec 2026)

## Identity binding: corrected source-level finding

The reusable historical module `full-enterprise-cold-oci.py` defaults to source `b812ad4b...` and run `48168782921`. **Those defaults do not describe the actual signed OCI selected by the Demo transport.** The workflow `.github/workflows/v3-demo-enterprise-transport.yml` pins `.github/lab-pins/full-enterprise-7001b19.json`, verifies the signed support and OCI images, then explicitly sets `cold.SOURCE`, `cold.PRODUCER_RUN`, `cold.BRANCH`, and `combined.SOURCE` from the authenticated pin before calling `combined.main()`. It also passes `source=pins["source_sha"]` into `cold.readback()`.

The native campaign `demo_native_evidence.py` independently requires source `7001b19b20faf8d466a1f1eeb09244a623874723`, run `50532633100`, hosted LAB branch and non-root process. **There is no established source mismatch in this workflow** if the verified pin has that tuple. The earlier mismatch assertion was based on module defaults without accounting for the workflow's explicit runtime override; it must not be used as a CI-failure diagnosis.

## Still-unqualified installed behavior

The combined callback requires native `POST /api/v1/ingest/create`, `GET /api/v1/incident-context/dynamic`, and `GET /api/v1/enterprise-discovery` on the **installed signed GAMMA**. The first two are checked by `publish_campaign` and `readback_campaign`; discovery is read before and after the Demo install/remove callback. Their success is not established by reading the Python source. The controller and transport CI must execute and publish their receipts.

## Admission and acceptance

1. Preserve exact signed source, producer run, receiver daemon, BOM, archive, and public-key identity; do not bypass the pin or the native campaign LAB guard.
2. On the signed receiver, create eight modeled native Runs and 32 Evidence, and read back their identities and hashes before and after Demo install/remove.
3. Independently assert unchanged Enterprise containers, start times, healthy states, SQL Run inventory, bounded Evidence hashes, discovery response and GAMMA availability.
4. Publish separate native Evidence, Enterprise functional continuity and Demo resource-removal receipts; do not promote source-level inspection to a PASS.
5. Keep `production_authorized=false` and physical recovery unqualified.

Historical Demo workflow `50683394506` completed 5/5 PASS, but did not prove signed Enterprise + Demo functional coexistence.
