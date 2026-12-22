# Refonte UI AIOps V3 — spécification d'intégration GAMMA

**Date :** 2026-12-20 · **Statut :** plan de refonte à implémenter et qualifier · **Propriétaire fonctionnel :** UI/GAMMA (équipe A).  
**Architecture impérative :** [ADR Enterprise OCI autonome / Demo OCI optionnelle](../../docs/architecture/ADR-OCI-ENTERPRISE-DEMO-BOUNDARY.md) (PR #1137). Ce lien devient valide après intégration de l'ADR ; en attendant, suivre la PR.

## Objectif produit

Transformer la console actuelle en **poste de conduite d'incidents d'entreprise** : en moins de 10 secondes l'opérateur identifie l'impact, l'état de la chaîne AIOps, la recommandation IA et l'action réellement effectuée. L'interface n'invente aucune preuve et ne convertit jamais un scénario modélisé en mesure physique.

## État de départ et non-régression

- UI canonique examinée : `v3-spike/vertical/operator.html` sur `lab/e17-current-pin-gate-20261220`. Elle contient déjà une navigation latérale, une synthèse opérateur, les KPI, un parcours, un catalogue, une revue IA et des lectures E17.
- Navigations et reçus historiques à **réutiliser**, non réécrire : #1082/#1083/#1085/#1087, #1119/#1120/#1121, #1122, #1124/#1126/#1128, #1133.
- Tests navigateur existants : `v3-spike/kit/poc-e17-gamma-browser.py` ; conserver les IDs et sélecteurs E17, les preuves Run/Evidence, le refus UNKNOWN/DENY, le rejet des réponses périmées et l'absence de requêtes mutantes pendant les consultations.
- Le menu expert doit rester replié par défaut ; les commandes Démo/Reset restent hors du tiroir (régression corrigée #1133).
- Ne pas introduire de dépendance à Demo dans Enterprise ; si Demo absente, masquer/désactiver les scénarios Demo sans affecter l'interface incident du cœur.

## Architecture de navigation cible

1. **Vue NOC / Aujourd'hui** : bandeau santé du cœur, incidents actifs, priorité et impact, fraîcheur des données, statut des modèles ; clic vers incident.
2. **Incidents** : file filtrable (sévérité, service, statut, source, âge), un incident sélectionné = une identité Run canonique.
3. **Investigation** : chronologie corrélée Monitoring → Evidence → Twin → Analyst/Critic → Policy ; hypothèses hiérarchisées avec liens vers preuves.
4. **Décision et action** : recommandation, niveau de confiance et désaccord Critic, justification de Policy, statut HITL, action refusée/proposée/exécutée, tentative Worker/Temporal.
5. **Verify et Learn** : avant/après, résultat indépendant RECOVERED/NOT_RECOVERED/UNKNOWN, leçon RAG/wiki avec statut d'éligibilité.
6. **Observabilité** : liens vers Grafana, Prometheus, Temporal, ITSM, orchestration ; accès explicite aux portails, sans prétendre qu'un lien prouve leur disponibilité.
7. **Scénarios (optionnels)** : catalogue Demo uniquement si l'adaptateur et la capacité Demo sont détectés ; séparation visuelle nette des données synthétiques.

## Hiérarchie de la page Incident

- **Ligne 1 — Situation** : titre métier, sévérité, service impacté, clients affectés **uniquement si mesurés**, état réel de l'incident, horodatage de dernière preuve.
- **Ligne 2 — Pourquoi** : symptôme observé ; hypothèse principale ; causes alternatives ; résultat Analyst vs Critic ; preuves accessibles en un clic.
- **Ligne 3 — Ce que fait AIOps** : progression Detect → Ingest → Correlate → Diagnose → Decide → Remediate → Verify → Learn ; état par étape (non démarré, en cours, attesté, refusé, inconnu).
- **Ligne 4 — Intervention** : proposition, décision Policy, validation humaine si requise, exécution et reçus ; jamais de bouton dangereux sans contrôle serveur.
- **Ligne 5 — Résultat** : métriques avant/après et provenance, résultat Verify, capitalisation Learn et limites.

## Système visuel

- Desktop prioritaire 1920×1080 ; contrôle à 1600×1000 et 1440×900 ; aucune colonne ou bouton essentiel masqué.
- Grille principale 12 colonnes, navigation latérale stable, bandeau de contexte, panneaux avec titres courts et une seule action primaire par zone.
- Utiliser des couleurs sémantiques cohérentes : critique, avertissement, succès **attesté**, inconnu/neutre ; toujours doubler la couleur par un libellé et une icône.
- Typographie lisible : corps >=14 px, actions >=44 px, contraste AA, focus visible, navigation clavier et régions `aria-live` pour les changements d'état.
- Les cartes NOC ne doivent pas afficher de KPI fictifs : `UNKNOWN` + cause d'absence si la donnée manque.
- Les données simulées, les observations physiques, les règles et les sorties IA doivent porter des badges textuels distincts.
- Les reçus techniques longs, JSON et SHA sont accessibles dans un tiroir expert **sans bloquer** le parcours métier.
- Vocabulaire français orienté utilisateur : « Impact », « Hypothèse », « Vérification », « Action proposée », « Résultat mesuré », plutôt que des codes internes sans contexte.

## Données et contrat UI

Chaque vue doit porter au minimum `incident_id`, `run_id`, `source_sha`, `observed_at`, `evidence_ids`, `classification` (PHYSICAL/MEASURED/SIMULATED/RULE/AI/UNKNOWN), `authority` et `verification_status` quand disponibles. Ne pas inventer les champs absents : créer un adaptateur de projection en lecture seule et afficher `UNKNOWN` lorsque le backend ne fournit pas la donnée.

L'UI ne doit pas :
- appeler une API mutante lors de la sélection ou de l'ouverture d'un dossier ;
- réutiliser un reçu d'un autre Run ;
- afficher un ancien résultat après changement d'incident ;
- présenter la sortie Analyst/Critic comme une action exécutée ;
- assimiler la disponibilité d'un scrape Prometheus à la santé d'un service.

## Incréments prioritaires (pas de réécriture globale)

| Lot | Delta attendu | Critère de sortie |
| --- | --- | --- |
| UI-01 | Vue NOC de synthèse + priorité/impact/fraîcheur | 1 capture native 1920×1080 et aucune donnée inventée |
| UI-02 | Dossier incident unique, identité Run stable, navigation chronologie | pas de preuve étrangère ou périmée |
| UI-03 | Investigation IA explicable avec Analyst/Critic/RAG et abstention | distinction hypothèse/preuve/mesure |
| UI-04 | Décision → action → Verify → Learn | reçus traçables, refus visibles, aucune action implicite |
| UI-05 | Intégration observabilité et portails | liens testés, états « indisponible » explicites |
| UI-06 | Entrée Demo facultative et adaptateur | Enterprise UI fonctionne Demo absente ; retrait Demo sans régression |

## Qualification minimale

- Rejouer uniquement les tests Chromium liés aux sélecteurs touchés ; préserver la recette E17 existante.
- Captures **natives**, liées à `source_sha` et `run_id`, à 1920×1080 puis contrôle 1440×900.
- Tester au moins : incident RECOVERED, NOT_RECOVERED, UNKNOWN, réponse périmée, absence de Demo et modèle indisponible.
- Comparer le HTML/CSS/JS réellement livré dans l'OCI Enterprise signé à la source validée. Un succès du test source seul ne qualifie pas la console installée.
- Aucune CI, capture ni qualification n'est revendiquée par ce document de conception.

## Coordination

L'équipe A reste propriétaire des correctifs GAMMA actifs. Avant toute modification de `operator.html`, comparer le SHA et les PR en cours pour éviter les conflits ; intégrer par lots minimaux sur la lignée canonique. L'agent tiers #1136 ne modifie pas GAMMA Enterprise pour installer Demo. CENTRAL arbitre les convergences ; D qualifie les captures et l'OCI finale.

## Convergence LAB

Imported from #1138 at 6ecdd10 onto Enterprise 7b3b9c0. Browser harness imported; operator.html integration and signed OCI qualification remain pending. Historical PASS is not qualification of this branch. Production DENY.
