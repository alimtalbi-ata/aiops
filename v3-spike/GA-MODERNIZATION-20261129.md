# GA dependency modernization — 2026-11-29

Baseline: e666f6554ab132b6a16cffc3d5c60ce26de97411. This is a staged migration, not a qualification result. GA means vendor-published stable release (not beta/RC/nightly), with compatible supported dependencies and immutable SHA/digest locks. No floating latest tags in delivered images; no override to hide a deprecation warning.

## Verified upstream stable targets

| Component | Observed baseline | Latest stable target checked 2026-11-29 | Evidence / qualification |
|---|---|---|---|
| actions/checkout | v4, including 11bd71901bbe5b1630ceea73d27597364c9af683 | v7.0.1 / 3d3c42e5aac5ba805825da76410c181273ba90b1 | action.yml node24; checkout permissions and pull_request_target change review |
| actions/upload-artifact | v4 | v7.0.2 / cf430e030ddbb5b0abf93d22962f4752f3646cd9 | action.yml node24; artifact download, retention, names and archive integrity |
| actions/download-artifact | inventory pending | v8.0.2 / 9000827ccba6bdab643e8b6fd33ac0654aef8333 | action.yml node24; only replace where actually used |
| actions/setup-python | inventory pending | v7.1.0 / 6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 | action.yml node24; only replace where actually used |
| PostgreSQL | postgres:16-alpine (source compose) | 19.0 (GA 2026-11-19) | must qualify Temporal support, extensions, schema, upgrade/restore; otherwise documented newest compatible GA, latest patch |
| Temporal server | 1.29.7 | 1.32.2 | schema migration, replay, SDK, persistence support matrix |
| Temporal UI | 2.56.4 | verification pending | verify official release and server compatibility |
| Playwright Python | 1.51.0 | 1.65.2 | align all pins, Chromium and browser base image; exact desktop evidence |
| Python | inventory pending | 3.15.2 | verify wheel availability and application/SDK compatibility |
| Ollama | digest 1514372d3cef7387b6202b253e761d820e00e44b28f268aad5029389d0479e99; version unresolved | 0.40.19 | resolve OCI amd64 digest, model manifests, E28 inference and abstention |
| Other runtime/transitive dependencies | inventory pending | verify upstream GA | full SBOM, SDKs, base images, SQLite, OS, drivers, collectors, frontend, CI and security tooling |

Official sources:
- https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/
- https://github.com/actions/checkout/releases/tag/v7.0.1
- https://github.com/actions/upload-artifact/releases/tag/v7.0.2
- https://github.com/actions/download-artifact/releases/tag/v8.0.2
- https://github.com/actions/setup-python/releases/tag/v7.1.0
- https://www.postgresql.org/support/versioning/
- https://github.com/temporalio/temporal/releases/tag/v1.32.2
- https://github.com/microsoft/playwright-python/releases/tag/v1.65.2
- https://www.python.org/downloads/release/python-3152/
- https://github.com/ollama/ollama/releases/tag/v0.40.19

## Work packages
1. CENTRAL/C: inventory all workflow files, composite actions and SHA pins; remove all Node20 action manifests; qualify on hosted Linux runner. This candidate changes only source-kit checkout/upload actions.
2. C: produce actual component inventory and version/digest matrix from source/OCI/BOM/installed containers; verify compatible latest GA tags and immutable digests. Separate CI migration from storage/runtime upgrade; never overwrite existing PostgreSQL volumes with a different major.
3. B: qualify SDKs, Python, Ollama/models, data contracts, real inference, abstention and Evidence provenance. No model promotion by release recency alone.
4. A: upgrade Playwright and browser dependencies as a coherent unit; real desktop 1440x1000 and 1920x1080 screenshots, no mobile scope.
5. D: independently verify cold install, upgrade from previous schema, restore, replay, E17 two measured verdicts, E28, artifact integrity, vulnerability scan and known exceptions. No transferred PASS.
6. C alone merges on exact reviewed SHA; keep current frozen candidates and active CI unchanged. Maintain version exceptions with reason, owner, evidence and review date. Do not equate latest stable with supported compatibility; no production authorization.

This inventory is deliberately partial until full repository/BOM inspection. No runtime version changes or new qualification are claimed here.
