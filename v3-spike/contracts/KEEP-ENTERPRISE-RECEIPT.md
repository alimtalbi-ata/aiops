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
