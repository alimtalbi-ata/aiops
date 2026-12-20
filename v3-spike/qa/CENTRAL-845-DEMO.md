# CENTRAL · File unique #845 · 20 décembre 2026

**HOLD L4 · production DENY.** Scénario de référence inchangé, lenteur du paiement. Aucun replay NAS/vCenter ni reconstruction de l’image dans cette recette. Le récepteur dérive directement du [producteur 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079), source `e4e006cff5cd36828135a31c550b767aaad444d3`. Le SHA de réception est fourni par GitHub et inscrit dans latency-845/report.json. Les [identités complètes](../../.github/lab-pins/full-enterprise-e4e006c.json) sont contrôlées avant le démarrage.

## Provenance

- La [PR #1114](https://github.com/alimtalbi-ata/aiops/pull/1114) suit les diagnostics. Son HEAD `feb94069897c78aeaf8c524d3fb78136be8fd532` est distinct du producteur et du récepteur. La référence de base affichée par la PR vaut `e5f779f3813b9d0a6588f2a406b0d281e022504c`, la branche de base a avancé à `32e5bd9eff25c32b1cd4153f2a91286b11771a1b`.
- Le [refus vCenter](https://github.com/alimtalbi-ata/aiops/actions/runs/50549706450/job/155975813263) est lié au producteur 50548557735, source 7efedfa. Dans le ZIP 17334782692, une seule invocation validée sur deux, aucun verdict Critic validé, NAS historique PASS. Ne pas transférer ces résultats à e4e006c.
- #1097 `ee94c1b2a4595885ed1578f76ef18b17e5a2c91e` et #1099 `cff10019246ecf7c00b67fee1f1a0880aeb2a50a` sont les deux parents du commit `c7aaf427ff55370867acabec8a5579024b364eda`. La base historique de #1099 était `9d8b4f2afb3a79c0004f5926dd7311c53b302fb3`. [Démarrage précédent](https://github.com/alimtalbi-ata/aiops/actions/runs/50489812011) et [navigation #1100](https://github.com/alimtalbi-ata/aiops/actions/runs/50490150882) sur `c4485c7ed4769d5f7d030db975ecbf9b8fc2d1ef` concernent des versions antérieures.
- La [recette précédente](https://github.com/alimtalbi-ata/aiops/actions/runs/50546070246) fournit les contrôles réutilisés. Ne pas réutiliser ses identifiants de Run ni ses captures. CENTRAL reste à `138bb53b75fbc7a50d7a7df72713743ea9f41c6f`.

## Transmission du candidat à D

Dans la CI « CENTRAL 845 signed Enterprise e4e006c desktop », ouvrir l’artefact enterprise-845 du SHA exact. Contrôler chaque étape sur le même Run et la même archive. Un échec ou une absence de preuve reste bloquant.

| Critère | Responsable | Preuve à relire et contrôle suivant |
|---|---|---|
| T1 | C | signed-receipt, receipt, restore, signature. Comparer les deux démons et les 24 images. Qualifier séparément Ubuntu vierge. |
| T2 | C | combined-startup, containers, business-startup. Contrôler services et santé puis migrations. |
| T3 | B | Comparer les compteurs SQL avant et après. Deux métriques prédéfinies 40 et 160 ms, un log et un événement, un seul incident et quatre preuves. Rejouer la déduplication hors installation. |
| T4 | B | Vérifier les quatre références et la critique déterministe. Contrôler ai_runtime_enabled. L’inférence réelle multifamille et le cas sans preuves restent distincts. |
| T5 | A | Six captures Chromium HD, file, diagnostic, citations, Policy, progression et Learn. Les deux derniers contrôles vérifient explicitement l’absence d’action et d’apprentissage. |
| T6 | B et C | DENY opérationnel et lecture de simulation uniquement. Vérifier séparément HITL, anti-rejeu et ACL. |
| T7 | C | Aucun redémarrage ni reprise applicative certifiés par ce test. Prouver la persistance du dossier, de Temporal et de Learn après restauration. |
| T8 | D | Recalculer les SHA-256 des PNG du rapport, recouper avec les logs et la version de réception. Verdict indépendant requis avant toute intégration. |

## Présentation HD

Dans le LAB jetable uniquement, ouvrir la file, créer un seul exemple modélisé et lire Diagnostic. Déplier les identifiants de preuves. Dans Décision, consulter la simulation Policy sans approbation. Dans Vérification, lire le cycle et Learn ensemble, puis ouvrir Learn. Aucune comparaison indépendante ne doit être déduite des deux mesures initiales. Aucun Worker demandé, aucune notification ni action de production.
