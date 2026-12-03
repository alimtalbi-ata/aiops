# Enterprise LAB candidate — convergence handoff, 2026-12-03

This is a PO evidence handoff, not a D verdict, a merge authorization, or production qualification. Do not copy PASS across SHAs.

## Immutable tuple

- CENTRAL base: `ef8dc21b052416f2e1fdc9e5dba449b464505fe4`
- Candidate: `da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b`
- Candidate tree: `ff48c228243c8b5216dbfd798c87789e5aaf4278`
- Parent: `4cae46d2eb59934b32b53770b10aed044c71f3d1`
- PO branch baseline: `fed8ca2a568f17e5d056da4511fd265fcb6179e6`
- Comparison: candidate +166/-0 versus CENTRAL (111 changed files); +15/-0 versus PO baseline (24 changed files); +132/-0 versus PR #1035 head (88 changed files).
- PR #1035 stays OPEN on head `4a2386612e308a734980e552fe27de1b11e00afd`, base as above, synthetic merge `bd9c4bd59e762a65184ebc07844cdc13efe40d1f`. Its existing HOLD is not superseded by this document.

## Exact evidence

- [Contract run 47217456321](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456321): 118/118 PASS.
- [Enterprise producer 144650606778](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/job/144650606778): SUCCESS.
- [Enterprise consumer 144656505817](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/job/144656505817): SUCCESS, 13-image cold installation plus complete six-episode runtime and desktop.
- [Legacy 11-image cold-install 144656505777](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/job/144656505777): IN_PROGRESS at publication check. Do not treat workflow aggregate as SUCCESS yet.
- [Signed distribution 15781106658](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/artifacts/15781106658), [cold receipts and 72 captures 15781277336](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/artifacts/15781277336), [verified support 15780556061](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/artifacts/15780556061).
- [Original ZIP preservation 15782400163](https://github.com/alimtalbi-ata/aiops/actions/runs/47219789084/artifacts/15782400163): original 13-image payload, signed distribution and support retained until 2027-01-02T22:41:52Z. Outer archive digest sha256:6c994bdf3bf07fa0c42059385a2b1f95d0ada0f5f6f76c1a610182c0879e5f4a.

The two adjacent JSON files are the actual local receipt audit and trust inputs (Git blob identities verified before publication). Local re-execution in ordinary Python and Python -O reproduced identical bytes; audit SHA256 bee7bef66c64eea024e57e4325252b54009a78c8cc1796abead874e34d250ef4. Trust file SHA256 5b1d27cc206c0b93889266a0adceecb249dc3047deee35916ab6a052277317d3. Expected signing key comes from CI job logs, not solely from the archive.

## Acceptance and next decisions

- A: use exact 72 desktop captures, 24 Run/viewport pairs, distinguish measured historical recovery from Core lifecycle. No mobile requirement.
- B: reuse six qualified positive/negative vCenter/NAS/network episodes; extend scenarios separately (ESX, OpenStack, SAN/NAS/object, LB/firewall), preserve policy refusal and freshness. These are bounded synthetic proxy targets, not live vendor systems.
- D: verify candidate tuple and ancestor relationship; verify ZIP hashes, key from logs, signature, BOM/manifest/config, support, owner/browser cold identity, 6 episodes/12 runs/42 evidence/12 IA calls, 6 histories, 3 positive Learn references and 3 negative absences, restart 8 services/19 database digests, 72 captures and no host source binds, no new action/inference on replay. Check final legacy job and existing PR HOLD independently. Record scope and explicit GO/HOLD for exact tuple; PO receipt review is not the independent D decision.
- C: after explicit D verdict and agreed integration route only, recheck base/head/tree, conflicts and required checks; retain original evidence. No direct update of CENTRAL by PO, no bypass, no use of #1035 PASS as candidate PASS. If base or resulting commit changes, requalify exact result. Do not create a competing integration PR without CENTRAL coordination.
- CENTRAL: decide single convergence train; do not broaden an existing PR silently. Record decision on #845/#1023.

## Explicit non-claims

LAB demonstration: PASS for Enterprise job on exact source. Raw database/Temporal history and OCI blobs not independently audited locally; independent Worker identity and causality not attested; models fetched separately; durable product trust root and CVE scan not qualified. The 2490 SPDX package entries are not a vulnerability assessment. Atomic multistore recovery not claimed. L4 HOLD; production DENY. The old 9a43911f failed GAMMA permission path is not a PASS. The corrected SHA is the only full Enterprise cold runtime PASS in this handoff.
