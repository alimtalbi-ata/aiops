# Qualification multidomaine GAMMA — registre de continuité

Date : 2026-12-19. Scope LAB uniquement. L4 HOLD, production DENY.

## Sources et périmètres

- Producteur OCI signé : 19b752ae6429ca9b847b78ce6b30865d3e87e235, run [50346794493](https://github.com/alimtalbi-ata/aiops/actions/runs/50346794493).
- Transport et démarrage Enterprise : [50504736914](https://github.com/alimtalbi-ata/aiops/actions/runs/50504736914), SUCCESS sur 0cb6ca31. Ne prouve pas une campagne métier.
- GAMMA source : [50504640518](https://github.com/alimtalbi-ata/aiops/actions/runs/50504640518), quatre jobs actifs SUCCESS sur a6fa7d6f.
- Catalogue : enterprise_incident_portfolio.py (72 types de référence), enterprise_catalog_v2.py (16 générateurs), enterprise_datacenter_scenarios.py (8 générateurs). Les périmètres ne s'additionnent pas.
- E10 [#907](https://github.com/alimtalbi-ata/aiops/pull/907), E12 [#909](https://github.com/alimtalbi-ata/aiops/pull/909), E14 [#911](https://github.com/alimtalbi-ata/aiops/pull/911), campagne indépendante [#940](https://github.com/alimtalbi-ata/aiops/pull/940) (produit NOT_QUALIFIED).

## Matrice des générateurs existants

Chaque ligne est MODEL_GENERATED dans le producteur source. Une résolution documentée ne vaut pas autorisation ni preuve d'exécution. La qualification physique individuelle sur le package Enterprise signé est NON_ETABLIE pour toutes les lignes.

| Campagne | Identifiant | Signal | Nominal → incident |
|---|---|---|---|
| V2 | K8S_CAPACITY | unschedulable_pods | 0 → 8 |
| V2 | POD_CRASH_LOOP | restart_count_delta | 0 → 12 |
| V2 | REGISTRY_PULL_FAILURE | pull_error_rate | 0 → 65 % |
| V2 | DNS_FAILURE | dns_failure_rate | 0 → 70 % |
| V2 | LB_UNHEALTHY | healthy_backends | 4 → 0 |
| V2 | FIREWALL_DENIAL | blocked_request_rate | 1 → 80 % |
| V2 | TLS_EXPIRY | remaining_validity_days | 90 → 0 |
| V2 | CACHE_EVICTION | eviction_rate | 2 → 900/min |
| V2 | BROKER_BACKLOG | consumer_lag | 20 → 12000 |
| V2 | BACKUP_FAILURE | failed_backup_jobs | 0 → 3 |
| V2 | OBJECT_STORAGE_ERRORS | request_error_rate | 0 → 55 % |
| V2 | VPN_TUNNEL_LOSS | tunnel_availability | 100 → 0 % |
| V2 | CACHE_CONNECTION_FAILURE | connection_failure_rate | 0 → 75 % |
| V2 | BROKER_CONSUMER_FAILURE | active_consumers | 4 → 0 |
| V2 | DNS_HIGH_LATENCY | resolution_latency_ms | 5 → 400 ms |
| V2 | POD_MEMORY_PRESSURE | memory_utilization | 35 → 98 % |
| V3 Datacenter | ESXI_HOST_DOWN | host_health | 1 → 0 |
| V3 Datacenter | NOVA_COMPUTE_DOWN | service_health | 1 → 0 |
| V3 Datacenter | NEUTRON_NETWORK_FAILURE | probe_loss_pct | 0 → 100 % |
| V3 Datacenter | SAN_MULTIPATH_DEGRADED | active_paths | 4 → 1 |
| V3 Datacenter | NAS_QUOTA_EXHAUSTION | quota_free_bytes | 1073741824 → 0 |
| V3 Datacenter | LB_SATURATION | active_connections | 120 → 10000 |
| V3 Datacenter | FIREWALL_SESSION_FULL | session_utilization_pct | 25 → 100 % |
| V3 Datacenter | OBJECT_CAPACITY | usable_bytes | 10737418240 → 0 |

## Preuves complémentaires, non équivalentes

- [#1018](https://github.com/alimtalbi-ata/aiops/pull/1018) : trois workflows Temporal réels, CPU proxy borné, quota logique et pool SQLite simulé; plan advisory fixture, pas décision modèle.
- [#1060](https://github.com/alimtalbi-ata/aiops/pull/1060) : NovaShop S3 physique sur candidat historique distinct; ne qualifie pas OBJECT_STORAGE_ERRORS ou OBJECT_CAPACITY sur Enterprise.
- [#1107](https://github.com/alimtalbi-ata/aiops/pull/1107) : deux accès catalogue et test Chromium 1920x1080 sur 908ca631; CI en cours au relevé. Test ESXi avec publication doublée.

## Critères de qualification par scénario

1. Identité catalogue et asset Twin exacts; signal, unité, baseline et provenance vérifiés.
2. Création explicite LAB, Run et Evidence persistés, rejet des entrées inconnues, aucune action implicite.
3. Pour une qualification mesurée : observation indépendante fraîche et ground truth distincte des données générées.
4. Pour une qualification physique : cible isolée, Policy et Worker autorisés uniquement dans le LAB, Verify indépendant, preuve Learn et restauration si applicable.
5. Conserver SHA, run/job, artefact, résultat et limites. Ne jamais transférer une preuve entre candidats sans vérification.

Priorité : tester les 24 parcours modélisés puis sélectionner les adaptateurs mesurés existants; ne pas réinventer les générateurs. Aucune autorisation de production.

## Journal de qualification — 2026-12-19

- 7eb8a54a : [50506995310](https://github.com/alimtalbi-ata/aiops/actions/runs/50506995310), étape des 24 générateurs et bindings Twin SUCCESS ; navigateur encore en cours au relevé.
- 908ca631 : [50506824767](https://github.com/alimtalbi-ata/aiops/actions/runs/50506824767), real-services SUCCESS (V2 et DNS mesuré).
- 38e64fc9 : réactivation du mode Datacenter existant, [50507102109](https://github.com/alimtalbi-ata/aiops/actions/runs/50507102109) en attente.
- 7aa76365 : gate agrégé, [50507184362](https://github.com/alimtalbi-ata/aiops/actions/runs/50507184362) en attente. Critères : 24 Run/incident/scénario distincts, 96 Evidence distinctes, SHA commun, zéro Worker, production DENY. Reçu attendu : expanded-cmdb/multidomain-inventory.json.

Aucune preuve physique nouvelle. Les résultats des SHA précédents ne sont pas transférés au dernier candidat. Ne pas relancer une campagne identique uniquement pour obtenir un nouveau statut.


### Existing signed appliance campaign integration

The original producer `19b752ae6429ca9b847b78ce6b30865d3e87e235` ships 13 technical images, four LAB appliances and seven business images. The signed support includes `enterprise_oci_campaign.sh`, `compose.enterprise-proxy-lab.yml` and `compose.gamma-history-lab.yml`.

The historical campaign supports `historical-six` and `unified-two`. Its Console receiver path requires a distinct 17-image receipt, 13 stopped containers and a specific historical branch. The Full Enterprise cold receiver instead attests 24 images and zero application containers at import. Do not fabricate a Console receipt, change the historical branch guard, or treat an admission receipt as an executed campaign.

Receiver-side integration gates:
1. Admit the original signed Full Enterprise tuple and independently verify local image identities.
2. Verify the four appliance identities and signed recipe digests (commits 79e6a666 and 57a61a17).
3. Introduce a separate explicit Full Enterprise campaign profile; preserve the historical profile unchanged.
4. Reuse the owner, browser and Worker campaign commands with a fresh isolated project, no host ports for the owner, no source mounts and no image rebuild.
5. Keep active owner and retained GAMMA history mutually exclusive. Bind each campaign receipt to the exact source, daemon and run.
6. Only expose verified scenario results in GAMMA; distinguish modeled catalogue entries from observed LAB incidents.

Status: admission implemented, runtime qualification pending; campaign profile and operator launch not implemented. Production remains DENY.


### Qualified signed GAMMA readback — 2026-12-19

- Exact receiver commit: `8dd8c381d8618389645ee063986d001c48670f8e`.
- [OCI run 50507500297](https://github.com/alimtalbi-ata/aiops/actions/runs/50507500297): SUCCESS, 24 signed images imported, technical/business startup and read-only 72-type/24-scenario discovery gate passed.
- [Receipt artifact 17318057581](https://github.com/alimtalbi-ata/aiops/actions/runs/50507500297/artifacts/17318057581), 17122 bytes, GitHub-declared SHA256 `d3687a51eca8531981520b0db54bf50fd2dc6e72d8df61e7316a85c983fface4`, expires 2026-12-26 16:03:17 UTC. Not independently downloaded or rehashed.
- [Aggregate source run 50507184362](https://github.com/alimtalbi-ata/aiops/actions/runs/50507184362): real-services, config and rootless SUCCESS; capacity-preparation pending at observation. The combined inventory step passed 24 distinct scenario/run/incident IDs and 96 distinct evidence IDs across the two modeled reports. Not a physical fault campaign.
- Later appliance admission and campaign inventory commits are not covered by the signed readback success. Production DENY.

### Source qualification completion

Run 50507184362 now reports SUCCESS for all four active jobs: config, real-services, rootless and capacity-preparation (155843248870). The latter completed the installed-runtime GAMMA autonomous LAB exercise. E21/E25/E28 were skipped, not qualified. This evidence is scoped to the run's original commit, not subsequent desktop or OCI inventory changes. Production DENY.

### Browser regression qualification

- Run [50530570743](https://github.com/alimtalbi-ata/aiops/actions/runs/50530570743), job 155915906644, commit `3caa5766bdda8abc5e0f1bfee28aa56bf72820d2`: SUCCESS, synthetic GAMMA browser suite. This does not qualify subsequent commits or installed physical campaign execution.
- Physical campaign runs 50530336174 and 50530571052: no jobs visible at this checkpoint. No physical verdict.
- Production remains DENY.


## 2026-12-19 — Enterprise appliance Verify regression

- Original signed producer `19b752ae6429ca9b847b78ce6b30865d3e87e235`: campaigns [50531171608](https://github.com/alimtalbi-ata/aiops/actions/runs/50531171608) and [50532206488](https://github.com/alimtalbi-ata/aiops/actions/runs/50532206488) both failed: vCenter ADMISSION ValueError, NAS VERIFY ImportError; four validated model calls, one Temporal history, one Worker receipt, zero completed cases. No Learn or production qualification.
- NAS source defect: journal imports missing `recovery_verify.verify_enterprise_proxy_fixture`. Exact historical implementation restored from `v3-spike/po-shared-runtime-20261204`, blob `c9440ec53ae5118697a1b17c6fb55361e67e35b7`, commit `3b6c629` in [PR 1111](https://github.com/alimtalbi-ata/aiops/pull/1111). Static contract test `a26ab2d`, CI integration `530f145`.
- New signed producer [50532633100](https://github.com/alimtalbi-ata/aiops/actions/runs/50532633100), source `7001b19`, pending. Source POC [50533356243](https://github.com/alimtalbi-ata/aiops/actions/runs/50533356243), pending. Do not transfer earlier runtime proof to this source.
- Failure report collector failed on original receiver; explicit historical UID 1000:1000 and volume existence check added on receiver branch `c5e7d84`; [50533533112](https://github.com/alimtalbi-ata/aiops/actions/runs/50533533112) pending. vCenter root cause remains unconfirmed; freshness hypothesis only. No deadline relaxation or Policy bypass.
- Exit gate: independent cold import of new signed candidate, both positive and negative measured outcomes, persisted comparison and Learn evidence, installed GAMMA readback. L4 HOLD; production DENY.


### Corrected producer and independent receiver

- Producer [50532633100](https://github.com/alimtalbi-ata/aiops/actions/runs/50532633100) SUCCESS, exact source `7001b19b20faf8d466a1f1eeb09244a623874723`. Signed producer only; runtime and production not qualified.
- Reviewed candidate pins `.github/lab-pins/full-enterprise-7001b19.json` (`9d1f4bf`), strict producer admission `d616256`, receiver workflow `cb8c3b6`. Artifacts 17328226301 and 17328481544 expire 2027-01-02. Preserve original bytes before expiry.
- Source POC [50533356243](https://github.com/alimtalbi-ata/aiops/actions/runs/50533356243): config (including Verify contract test), real-services and rootless PASS; capacity-preparation pending at observation. E21/E25/E28 skipped.
- Independent receiver [50534627502](https://github.com/alimtalbi-ata/aiops/actions/runs/50534627502): inventory and recipe tests and producer metadata PASS; ZIP download pending at observation.
- Old producer repeat [50533533112](https://github.com/alimtalbi-ata/aiops/actions/runs/50533533112) FAIL, same NAS and vCenter failure classes; supplemental collector still fails. Artifact 17328950197. Do not retry old distribution merely to repeat this result.
- Admission phase instrumentation `a329793` is source-only and not in the signed `7001b19` package. No runtime proof transfer. L4 HOLD / production DENY.


### Source qualification completed

[50533356243](https://github.com/alimtalbi-ata/aiops/actions/runs/50533356243): all four active jobs PASS, including capacity-preparation (155924635913). E21/E25/E28 skipped. Quality [50534627481](https://github.com/alimtalbi-ata/aiops/actions/runs/50534627481): all three jobs PASS. Independent corrected OCI receiver 50534627502: cold import still in progress at observation. The signed candidate's historical-six contract covers VCENTER_API_DOWN, NAS_PROTOCOL_UNAVAILABLE and NETWORK_PACKET_LOSS, each RECOVERED and NOT_RECOVERED; unified-two is a strict subset. No extended campaign executed yet on this candidate. Proxy LAB only; no physical equipment or production qualification. L4 HOLD / production DENY.


### Corrected candidate cold transport milestone

Receiver [50534627502](https://github.com/alimtalbi-ata/aiops/actions/runs/50534627502), job 155928606959: original ZIP verification, signed manifest/support, isolated rootless daemon and independent import/readback of all 24 signed images completed successfully. This is a transport milestone, not campaign qualification. The runtime campaign and final artifact remain separate gates. Do not infer NAS recovery or vCenter admission success from image admission.


### Receiver failure-report correction and concurrency incident

Commit `b675752` reuses the signed recipe's existing private report export before EXIT cleanup. The receiver reads the bounded file with O_NOFOLLOW, validates identity, and exports only allowlisted summary fields; the original failure is re-raised. No signed bundle modification. Runtime validation pending.

The push cancelled receiver 50534627502 after successful 24-image readback but before campaign completion. Replacement receiver [50535609575](https://github.com/alimtalbi-ata/aiops/actions/runs/50535609575) and quality [50535609699](https://github.com/alimtalbi-ata/aiops/actions/runs/50535609699) started. Avoid further workflow-triggering commits on this branch while the replacement runs; use isolated development branches. No campaign success claimed.


### Independent diagnostic regression suite

Branch `fix/enterprise-receiver-diagnostics-tests-20261219` isolates receiver development from the running OCI campaign. `d492bca` extracts the bounded summary reader; `c1bee53` adds seven regression tests; `7049dd0` adds a five-minute Ubuntu unit workflow without OCI downloads. [50535974604](https://github.com/alimtalbi-ata/aiops/actions/runs/50535974604) SUCCESS, seven tests covering field filtering, missing file, symlink, oversized report, invalid JSON, wrong source and production authorization. These are unit tests, not runtime proof. Receiver 50535609575 remained active during this work. L4 HOLD / production DENY.


### Diagnostic follow-up and replacement receiver

`d3876dd` adds original exception preservation when the diagnostic report is missing. [50536254029](https://github.com/alimtalbi-ata/aiops/actions/runs/50536254029) SUCCESS (8 tests); [50536254044](https://github.com/alimtalbi-ata/aiops/actions/runs/50536254044) all three quality jobs PASS. Draft [PR 1114](https://github.com/alimtalbi-ata/aiops/pull/1114) comparison at creation: five ahead, zero behind, four files; mergeable false unexplained. Replacement receiver [50535609575](https://github.com/alimtalbi-ata/aiops/actions/runs/50535609575) completed cold import/readback of all 24 images, Enterprise execution in progress. Do not merge until the active receiver completes. No physical recovery or production proof.
