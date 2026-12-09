# E17 named — signed release handoff (disposable LAB only)

## Exact immutable references

- Functional source: `5a3e8c625e87ff3734d4add450c8b44c3f30d6df`, runtime [48407855919](https://github.com/alimtalbi-ata/aiops/actions/runs/48407855919), independent audit [48410012816](https://github.com/alimtalbi-ata/aiops/actions/runs/48410012816), RUN-BD454F1229FFBEA0. Separate from signed producer.
- Signed producer source: `b0cc99568df55d2bbeb26403e9010f0700d33540`, [48410245342](https://github.com/alimtalbi-ata/aiops/actions/runs/48410245342), SUCCESS.
- Original metadata [16339375232](https://github.com/alimtalbi-ata/aiops/actions/runs/48410245342/artifacts/16339375232): 8,889,000 bytes, ZIP SHA-256 `96e4dffcbeb7424879b2f52b99fbae3e352513603a2b0618746bd02c5055e94b`.
- Original OCI [16338965841](https://github.com/alimtalbi-ata/aiops/actions/runs/48410245342/artifacts/16338965841): 3,523,788,936 bytes, ZIP SHA-256 `57acdb908bc9a1ec327d1b39cf82fc899d39aa94ab54089456718fd361b506c2`.
- Signed inner TAR SHA-256 `02234c1ef7b8795250736453cf5763ef77fc89fc3fe041919ea0f83f2df38ce9`.
- Signed BOM SHA-256 `1a84d345dece8e8adf5005b2acbf99fd5ae163f616240da5f186237f247c6fd0`.
- Public DER SHA-256 `11612008ca012990204e9d06fa3413bfd4fec9aac7fcd6c9cc2cbd80376d48cc`.
- Support manifest SHA-256 `9f8ea1cee988c52f30266402f4dfd5b863bac40f939d35e43ea8da869315c4a4`.
- SBOM index SHA-256 `ce6a5d1d6478529bd2c7f4ec9e7ef2b45244aa7c551c48fb96789e55bb896a6a`.
- Receiver exact pins [6e72c621](https://github.com/alimtalbi-ata/aiops/blob/6e72c62191a769cd81372471129542adbd4ddd2d/.github/lab-pins/e17-named-b0cc9956.json); [receiver run 48412494031](https://github.com/alimtalbi-ata/aiops/actions/runs/48412494031).

Metadata rechecked directly: 79 ZIP members, CRC clean, SHA-256 matches GitHub metadata, OpenSSL Ed25519 verification successful against pinned DER, all 41 bundle entries match sealed inventory, BOM, support manifest, assembler and SBOM index digests match signed statement. Producer receipt: named schema, migrations sealed, target context sealed, foreign signature scope rejected, no runtime or cold-install grant.

## Actual signed inventory and qualification boundaries

| Role group | Images from actual signed BOM | Expected receiver evidence |
|---|---|---|
| Base runtime (9) | gamma, core, twin, evidence, policy, worker, temporal, postgres, temporal-postgres | Restored digests, healthy base, no published ports |
| Named E17 target (1) | e17-target | OIDC denial/authorized LAB decision, independent Verify and reconciliation |
| Qualification helpers (3) | capacity-client, enterprise-owner, enterprise-browser | Restore only in this recipe |
| Technical consoles (4) | temporal-ui, prometheus, grafana, alertmanager | Restore only; native E17 demonstration evidence is from prior runtime |
| Business consoles (7) | glpi, glpi-db, n8n, n8n-intake, mattermost, mattermost-db, mattermost-callback | Restore only; do not infer all business profiles started or exercised |

External Keycloak IdP and registry bootstrap are pinned dependencies outside this 24-image BOM. No fully air-gapped installation claim. Signed support contains the standard observability assets and n8n intake workflow, not an independently qualified installation of every native E17 companion. No automatic transfer of the earlier console PASS. No production authorization. No vulnerability-scan claim.

## Acceptance (single receiver run)

1. Exact producer tuple, both ZIP lengths and hashes, separate cold daemon.
2. Signature, complete support manifest, SBOM, original TAR, 24 restored image identities.
3. Render named private topology from sealed base and target context; verify no builds and no published ports.
4. Execute one fresh E17 LAB episode from restored application images, external isolated IdP; refuse anonymous/unauthorized commands before explicit synthetic grant. Verify RECOVERED, native PostgreSQL, Temporal, Core reconciliation.
5. Check receipt `named-signed-cold-functional.json` against receiver daemon, source, BOM, profile and Run; no replay of earlier companion captures. If failure, fix only exact failing gate. If PASS, scope claim to installed named E17, not full business/multidomain qualification.

Current observation: receiver steps 1–5 SUCCESS, restore step 6 in progress; functional step 7 pending. No cold-install PASS yet. Artifacts expire 2026-12-23; retain originals before expiry if needed.
