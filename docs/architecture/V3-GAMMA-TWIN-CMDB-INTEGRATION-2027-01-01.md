# GAMMA Twin CMDB integration bundle (2027-01-01)

## Purpose

This draft integration branch combines the read-only GAMMA CMDB replay and operator review from PR #1207 with the Twin topology/schema adapter from PR #1206. It is intentionally stacked on the exact reviewed #1206 head, not on the old #1194 branch and not on main.

## Pinned inputs

- Twin/CMDB adapter baseline: `32736779e3c74b9f592e2cbaf6b796e9ac684876` (PR #1206).
- GAMMA replay and operator review: `3deda98c173fe95f9cd933a01fc120e8185a53f3` (PR #1207).
- Legacy LAB dependency bundle: `244ae11051af6c2368ca6fa6a56bd3b8ee425cfd` (PR #1194).
- Copilot browser extension remains independently pinned by the workflow to `a2907afcf9b609be548e72b6e448727a86ea4be7`.

## Why the dependency bundle is explicit

The #1207 replay imports `gamma_rag_score`, which imports `test_enterprise_comparison`; that test module imports `blind_enterprise_lab` and `gamma_lab_guides`. The bridge and replay also require the Enterprise graph, correlation, and 27-case Datacenter scenario definitions. Those modules are absent or reduced on the #1206 base, so they are restored from the reviewed #1194 tree rather than importing its entire historical branch.

Files intentionally sourced from #1194:
- `enterprise_context.py`
- `enterprise_correlation.py`
- `enterprise_datacenter_scenarios.py`
- `test_enterprise_comparison.py`
- `blind_enterprise_lab.py`
- `gamma_lab_guides.py`
- `operator.css`
- `datacenter_incident_catalog.py`, `enterprise_legacy_observation_review.py`, `enterprise_observation_correlation.py`, `enterprise_parametric.py`, and `test_enterprise_datacenter_scenarios.py`
- `kit/poc-seed-datacenter.sql` (the expanded Facilities/Storage topology used by the 27-case catalog)

Files sourced from #1207:
- the 9-file #1207 delta, plus `gamma_rag_score.py` and `gamma_scenario_guides.py`.

The #1206 Twin topology contract already enumerates the additional datacenter/facilities/storage node types and directed relations used by the restored scenario graph. The #1207 workflow keeps exact SHA pins and records the checked-out revisions.

## Qualification boundary

This is a synthetic LAB/DEMO replay and a read-only Twin projection. The workflow must remain `DENY`; no causality, source authentication, tenant authorization, trusted Evidence-store resolution, Worker execution, or production authority is established. A passing replay validates deterministic shape/binding consistency only.

## Required review before promotion

1. Confirm all workflow jobs pass on this integration branch's exact head.
2. Review the archived replay output and browser artifact, including all 43 scenario guides, evidence bindings, and the 27 Datacenter / 16 Expanded catalog projections.
3. Confirm no unintended regression in the #1206 topology adapter and its Python-to-Node round trip.
4. Keep LIVE disabled and Worker read-only. Do not merge or deploy as a consequence of this draft integration.

## Archive lookup and in-tab resume — ported from PR #1210

The integrated archive now supports exact, case-insensitive lookup against the 43 scenario IDs, 43 Run IDs, 43 Incident IDs and 172 Evidence IDs (301 references in total). Selecting an Evidence ID opens its owning dossier at the matching phase. Missing, truncated or ambiguous identifiers are rejected without changing the dossier currently displayed.

The report keeps the six most recently visited dossiers and their last selected phase in an in-memory map for the current browser tab only. Reloading the report clears this navigation history. The archive contents remain immutable: no new API, storage write, model call, Worker action or registry mutation is introduced. The browser test exercises lookup by Run, Incident and Evidence, case/whitespace normalization, ambiguity/truncation rejection, phase restoration, the six-entry cap, and reset on reload. The workflow pins the Copilot browser extension to #1198 revision 968e09c2be3037e6052d179844bf00f8e3d7c962, matching the independently tested #1210 update.

Qualification remains synthetic and offline. The #1210 source workflow reported 301 reference lookups, 129 unrelated associations rejected, and three witness decisions read back; these are archive/navigation checks, not source-authentication or tenant-authorization proof.
