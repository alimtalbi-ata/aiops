# Historical reuse inventory
Do not import whole legacy branches. Compare each exact source against CENTRAL and #1013; classify PRESENT, PORT, SUPERSEDED or REJECTED, with tests. No qualification inherited automatically.

- #362 — fix(twin): isolated ACME-TEST SAN graph 019 and fail-closed sourced impact; state=closed; merged=true; source=dc005534aedcdb23cd5c19b4e9c930c1428d4478. Review for selective reuse.
- #901 — V3 E4 technical enterprise inventory, dependency impact and scoped Workbench; state=closed; merged=true; source=8610431f9795f257782408cac9f4847b6fd4a46c. Review for selective reuse.
- #910 — V3 E13 sixteen diagnostic challenge cases and conservative triage; state=closed; merged=true; source=98a9ca9def22b2746414d5cb8629203bc70e0fd7. Review for selective reuse.
- #907 — V3 E10 diverse enterprise incident campaign: 16 cases across seven domains; state=closed; merged=true; source=178ef0194ecc996c93d51a24475e363d2936e809. Review for selective reuse.
- #900 — V3 E3 measured multiasset incidents, scoped Twin and Workbench readback; state=closed; merged=true; source=f81c8cf88d4708da68e70ac45535fdf903b97d67. Review for selective reuse.
- #883 — V3 dynamic Core incident → Evidence → Twin → Copilot; state=closed; merged=true; source=c8ddf635e5235a7989bf6380a56a5e01a6d1ec19. Review for selective reuse.
- #915 — [V3][B] Temporal windows and typed Twin dependency candidates; state=closed; merged=true; source=c9deadf302f4881e3e383b4bc3b6ea0d8aec0917. Review for selective reuse.

Open references: #843 historical collection, #715 Twin, #794 edge proof, #785 signal proof, #822 UX, #767/#789 correlation, #729 AI negative tests, #830 demo. Owner CENTRAL coordinates A UX, B data/AI, C runtime, D independent tests. Search closed PRs before authoring parallel components.

## File-level comparison
- #50: `app/portal/acme_impact_read_model.py` historical blob 07e345de81812d0847c6f7983ec23e8627a03604; current 07e345de81812d0847c6f7983ec23e8627a03604; PRESENT_IDENTICAL.
- #362: `app/twin/acme_sandbox.py` historical blob 2691cb2716122c5b84346ecc014fc2d997801f0b; current not retrieved; PORT_REVIEW.
- #824: `app/portal/acme_run_journey_projection.py` historical blob b2ae43b3cf63d2205b0da7309627b95988c7561b; current not retrieved; PORT_REVIEW.
