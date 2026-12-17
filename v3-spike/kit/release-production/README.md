# Production Worker readiness slice (not a production release)

This directory is **not** the nine-service product. It is an isolated,
non-mutating Worker-to-Temporal connectivity slice. It does not install Core,
Evidence, Policy, GAMMA, or a target; no production action is registered.

Build the dedicated image from the repository root and push it to a trusted
registry, then pin its immutable digest in V3_PRODUCTION_WORKER_IMAGE:

```sh
docker build -f app/worker/Dockerfile.production -t registry.example/aiops/worker:review app
docker push registry.example/aiops/worker:review
docker buildx imagetools inspect registry.example/aiops/worker:review
```

Supply V3_PRODUCTION_DEPLOYMENT_ID, V3_PRODUCTION_CORE_URL (HTTPS),
V3_PRODUCTION_TEMPORAL_ADDRESS, V3_PRODUCTION_INTERNAL_TOKEN, and
V3_PRODUCTION_WORKER_IMAGE (digest-pinned) using your secret manager.
Do not reuse V3_LAB_TOKEN. No host port is exposed. Outbound access to the
external Temporal endpoint is required; the Core endpoint is configured but
not contacted by this readiness slice.

```sh
docker compose -f v3-spike/kit/release-production/compose.yml config --quiet
docker compose -f v3-spike/kit/release-production/compose.yml up -d
docker compose -f v3-spike/kit/release-production/compose.yml ps
```

The /health endpoint checks Temporal connectivity only. It reports
execution_enabled=false and workflows_registered=false. This is **not** proof
of remediation, approval, Core readback, or production readiness.
