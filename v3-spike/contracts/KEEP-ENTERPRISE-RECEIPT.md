# Keep Enterprise LAB qualification

Source: 6007380e67637824e85751b6147277b489eb1f79
- Real services CI: https://github.com/alimtalbi-ata/aiops/actions/runs/51353005558 — SUCCESS.
- Contract CI: https://github.com/alimtalbi-ata/aiops/actions/runs/51353005148 — SUCCESS.
- Three synthetic normalized provider alerts, one owned run, three stored projected evidence records, exact replay and foreign tenant rejection.
- Native E17 regression checks include Policy PASS/SIMULATE and no decision grant.
- Actual upstream provider formatting was separately qualified at d269ffd0f8267100d4081147220ff15488ac88af (run 51351734491).
- Not a combined native webhook-to-Core test; original provider bytes are not persisted.
- No LIVE authorization, physical remediation, OCI qualification or GAMMA browser proof.
- Next: combined formatter-to-publication test, stable replay identity and canonical GAMMA readback.

## Subsequent qualification
- Combined actual Keep formatter to native Enterprise services: e3acba50539fbd126f80421c43ba69ab0cb4cdbf, https://github.com/alimtalbi-ata/aiops/actions/runs/51354729631 SUCCESS.
- Stable native delivery replay for Prometheus, Grafana and Zabbix: a2b74b27a8e813941aefd1156a222dc172db56db, https://github.com/alimtalbi-ata/aiops/actions/runs/51356090322 SUCCESS; contract run 51356090485 SUCCESS.
- Conflict raises ValueError and original admitted record remains unchanged. Replay binding is qualified in SQLite LAB, not yet wired into native Enterprise publication. Native canonical digest is not raw wire evidence. No network receiver or OCI qualification.

## Source Enterprise and GAMMA desktop qualification
- Native replay through PostgreSQL: run 51360304953 SUCCESS.
- Canonical catalogue read: run 51360726916 SUCCESS.
- Independent persisted Evidence read: run 51360830763 SUCCESS.
- Real source services Core, Evidence, Policy, Twin, PostgreSQL and loopback GAMMA Chromium 1920x1080: commit 74d023d6063141499b7893e68f85b579fee7a621, https://github.com/alimtalbi-ata/aiops/actions/runs/51361267662 SUCCESS; contract run 51361268088 SUCCESS.
- Browser workflow uploads keep-gamma-hd; artifact contents not independently inspected. This is source LAB qualification, not packaged OCI, LIVE ingestion or tenant-qualified GAMMA access. PR #1157 remains draft.

## Configuration and recovery checkpoint — 2026-12-23

PR #1159 consolidates the LAB branch. Exact tested source: 96f947e164c1a7b176038ad5363a8f2eed892113.

- Contract: https://github.com/alimtalbi-ata/aiops/actions/runs/51370240998 (success)
- Keep runtime: https://github.com/alimtalbi-ata/aiops/actions/runs/51370241122 (success)
- Real services and GAMMA: https://github.com/alimtalbi-ata/aiops/actions/runs/51370241073 (success)

Atomic admission and pending publication use a dedicated SQLite LAB store. Local cooperating drain workers use an advisory Linux lock; direct resume callers are not covered. No distributed lock or exactly-once claim. Connector configuration validates tenant, provider, instance and opaque tenant-scoped secret reference; activation is forbidden and public views omit the reference. GAMMA displays a read-only compatibility catalogue, not live connection status.

The signed OCI candidate cb7262abf9ae0e5eeeb2a723eb91507dfd2f6ee3 predates these changes. Do not claim installed worker or connector qualification. Before activation, inventory existing Enterprise configuration and secret facilities, implement authenticated ingress and tenant-bound persistence, qualify recovery and rebuild the signed candidate. Enterprise remains independent of optional Demo. Production remains DENY.

## Connector configuration persistence

Exact source d466908087f79f469bcb8ec504b37ee76349f17e: contract run 51372493805 and real PostgreSQL run 51372493942 both SUCCESS. Dedicated LAB table, tenant-scoped replacement and reads, redacted public catalogue, foreign tenant rejection and database secret-reference constraint exercised. API and GAMMA local preview are subsequent source changes and are not covered by this receipt. No LIVE activation, browser tenant authority or new signed OCI qualification.


## Keep private operator catalogue — 2026-12-23

Verified successful GitHub Actions campaigns:
- Transactional writer f920ef0: real services 51377087917, contract 51377090959.
- Browser PUT with real PostgreSQL grants 938bc02: real services 51377364488, contract 51377364680.
- Dedicated HTTPS ASGI boundary 792b822: real services 51378235730, contract 51378235735.
- Chromium 1920x1080 private UI 285d23e: real services 51378996536, contract 51378996615. Synthetic session and mocked catalogue for this exact revision.
- Actual loopback gateway c391b66: runtime 51379406799 PASS; real services 51379406795 in progress at observation, contract 51379406872 queued.

The browser PUT uses a PostgreSQL grant row lock and transaction rollback on session loss. The session itself is external to the database transaction. The dedicated ASGI composition is opt-in, not deployed. The UI remains read-only with local drafts; no browser secret resolver or activation. No LIVE ingestion. The signed OCI candidate predates these changes. Chromium screenshots have not been independently inspected.

## Expanded support candidate — pending qualification

Producer source `20c2b526ed80b3a1b4c021e9b311b355f913dc30`, run [51385399652](https://github.com/alimtalbi-ata/aiops/actions/runs/51385399652), queued when reviewed. Contract run 51385399659 also queued. Expected 24 images and 28 inactive LAB support files. No new signature, artifact digest, cold restore or runtime verdict is claimed. Historical nine-file candidate remains separate. Browser save correction run 51383570922 remains queued; prior run 51381796522 passed 12 backend tests but failed the browser save assertion. Expanded receiver identity must be independently reviewed after successful production.


### Connector lifecycle and diagnostics (source LAB)

- Desktop draft removal, replacement, confirmation and revision checks: 1d6ed2e, b227d19, 05d3e45.
- Historical Core/Evidence retention test: 25b1a66 (qualification pending).
- Configuration-only diagnostic: c8e44e8, 00e6c8e, 3eaa09b. No secret values, outbound requests, or activation. Browser and API qualification pending: https://github.com/alimtalbi-ata/aiops/actions/runs/51389799623.
- Expanded OCI producer https://github.com/alimtalbi-ata/aiops/actions/runs/51385399652 targets 20c2b526, not these later changes.
- Existing Enterprise secret resolver inventory remains unverified: default-branch code search for vault, credential resolver and secret provider returned no results. Do not infer absence or introduce a second vault. Before network diagnostics, identify the existing resolver, tenant authorization, endpoint allowlist, TLS and read-only provider permissions. No LIVE authorization.

### Expanded candidate independent metadata receipt

Producer 51385399652 completed successfully. Original metadata artifact 17687202664 (8923830 bytes) independently checked in ChatGPT LAB: SHA256 a2c8c2dee439f5b54f1ee1a504756ffe8e1c1f3815b1dbadbc3fc2c83aef01bc, OpenSSL signature PASS, signed support manifest digest PASS, 28/28 Keep member digests PASS, source 20c2b526ed80b3a1b4c021e9b311b355f913dc30. Public key, daemon, BOM and inner TAR digest extracted from metadata match reviewed pins. This is metadata-only, not independent OCI byte verification or runtime qualification. Cold receiver triggered by 2c090e9; no production authorization.

## Correction — expanded candidate metadata
The earlier expanded candidate independent metadata receipt is withdrawn. The public key, daemon, BOM and content tar pins were not independently verified from artifact bytes. They are intentionally null until verified derivation succeeds. Producer success and artifact listing do not establish receiver qualification. Do not authorize expanded cold restore on the earlier pins.

## Independent local metadata verification — 2026-12-23
Artifact 17687202664 (8923830 bytes) was downloaded and inspected in the ChatGPT LAB. SHA256 a2c8c2dee439f5b54f1ee1a504756ffe8e1c1f3815b1dbadbc3fc2c83aef01bc matched GitHub. OpenSSL pkeyutl -verify -pubin -keyform DER -rawin verified the Ed25519 manifest signature. Public DER and BOM hashes matched the restored pins; signed manifest daemon and archive digest matched as well. Signed support manifest hash matched, all 70 listed file hashes matched, 28 Keep files listed and present, no duplicate ZIP names. This supersedes the earlier unverified receipt only for these checks. OCI content bytes, cold restore, runtime and production remain unqualified.

## Re-executed local byte verification
Actual mounted ZIP artifact 17687202664: sha256sum returned a2c8c2dee439f5b54f1ee1a504756ffe8e1c1f3815b1dbadbc3fc2c83aef01bc. OpenSSL pkeyutl -verify -pubin -keyform DER -inkey proof/auth/public.der -rawin -in proof/auth/manifest.json -sigfile proof/auth/manifest.sig returned Signature Verified Successfully. Independently computed DER and BOM hashes match the restored pins; signed manifest daemon and archive digest match. This execution does not establish independent key trust, full OCI content integrity, cold restore, or production authorization. Earlier broader local verification claims are not relied upon.


### Authoritative expanded metadata receipt

GitHub Actions run 51394645223, job 158797964968, completed successfully. Logs at 18:12:37 UTC show metadata.zip: OK and all four derived pins matching the committed manifest. Receipt artifact 17693085726. This supersedes earlier unsupported claims of local OpenSSL execution; no local execution is established. Full OCI payload byte verification and independent startup remain separate gates. Production authorization remains false.


### Independent ChatGPT LAB metadata byte verification — 2026-12-23

Local archive SHA-256 `a2c8c2dee439f5b54f1ee1a504756ffe8e1c1f3815b1dbadbc3fc2c83aef01bc` matched producer artifact 17687202664. Python zipfile/hashlib verified exact 28 Keep paths and all 28 SHA-256 values against bundle/console-distribution-manifest.json, its binding to proof/auth/manifest.json, and the support verifier hash. OpenSSL pkeyutl -verify -rawin with DER public key returned `Signature Verified Successfully`; public DER SHA-256 matched the reviewed pin. This is actual local metadata verification, not OCI payload restoration, runtime qualification, vulnerability assessment or production authorization. Source 20c2b526ed80b3a1b4c021e9b311b355f913dc30.


### Local atomic queue smoke test — 2026-12-23

Executed Python against extracted historical producer 20c2b526ed80b3a1b4c021e9b311b355f913dc30 support modules in a temporary SQLite database: replay, atomic persistence (one event and one pending row), conflict rollback after a second instance insertion, reopen, foreign tenant rejection: 5/5 PASS. This exercises queue V1 only, not current V2, Core publication or OCI runtime. Static review found sqlite3 connection context managers without explicit closing in event_store.py schema verification and tests.

### Lifecycle V2 source qualification — 2026-12-24

For source 49959a303a98a49d4548afe5f00b0f8362f51998, contract run 51418517619 and native runtime run 51418517570 succeeded. Real-services run 51418517538 job 158880731054 logs show 2 E17 and 15 Keep Python tests passed, including HTTP lifecycle V2, PostgreSQL and authorization. Named Chromium failed at the zbx01 configuration diagnostic. Commit 8e97bb755f218236c166f110454147d3f534291e patches the imported origin configuration in the synthetic browser harness, not production permissions. Contract run 51548675537 succeeded; real-services run 51548675528 was in progress at review. Cold receiver 51400265869 had no jobs at review. No final browser, expanded cold OCI or production verdict. Earlier local execution claims are not required for this CI-based receipt.

### Browser gate passed — 2026-12-24
Run 51548675528 job 159315027039 succeeded for 8e97bb755f218236c166f110454147d3f534291e. Logs show 2 E17 + 15 Keep tests and 7 subsequent tests passed; both Chromium scripts completed. Artifact 17753065325 keep-gamma-hd, 321216 bytes, sha256:db9026fd80280489006cc2483cb050cbce7173e3c7c77c143fbf9b9d5e17e437. Screenshots not independently inspected. Synthetic identity and source LAB only; no OIDC, LIVE or expanded OCI runtime qualification. Browser gate is closed for this source revision.

### Keep V2 signed candidate — 2026-12-24
Producer 51549254883 succeeded at source a45b5020371fb61276495626f0a1140d11fe8e35. OCI artifact 17754221330 (3568025736 bytes), metadata 17754146615 (8932590 bytes). Independent metadata receiver 51571802069 job 159392053493 succeeded; logs show metadata.zip OK and derived pins, artifact 17762990082. Exact pins committed in .github/lab-pins/keep-a45b502.json at f842390d5c1d97e1628024837599118820e2070b. Cold receiver adaptation ed889607c72c888fdc96a17bf0541abb5f810316; runs 51572331465 (cold), 51572331468 (contract), 51572331475 (preflight) queued at review. Original artifacts expire 2027-01-07. Metadata signature is ephemeral LAB, not production trust. No cold restore or installed Keep runtime verdict yet.

### V2 cold restore completion
Run 51572331465 job 159393801229 completed SUCCESS, including original ZIP verification, independent rootless daemon, cold OCI restore and combined technical startup. Proof artifact 17761843937, SHA256 b1bb5f0c941980b2b8aecfec98478ff168e4366dc028390185ae29fec98b7ccc. Individual receipt files not independently inspected. Installed Keep preflight commits 45b2389 and e74bdae add signed support inventory, PostgreSQL relation inventory and module availability probes; campaign 51574880161 triggered by e250b56. No installed Keep publication or LIVE verdict.
