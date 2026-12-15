# AIOPS V3 Enterprise — conduite de démonstration NovaShop / GAMMA (LAB)

> **Document opérateur, non preuve d'exécution.** Candidat parent : `361058477d4cd302c6f1c1d88a3ac10ea7e48c93` (PR #1048), empilé sur #1047. Ce guide n'autorise ni admission LAB, ni déploiement production. `production_authorized=false`.

## Objectif et récit utilisateur (8–10 minutes)

Le service client de NovaShop signale que les images produits se chargent lentement ou échouent pendant une campagne commerciale. L'opérateur NOC constate une dégradation côté stockage objet S3, distingue l'impact client de la cause encore incertaine, confronte les signaux du Twin et les observations Core/Evidence, puis montre la décision Policy et la vérification après action. **Ne jamais annoncer une remédiation exécutée si le reçu Worker/Temporal du Run présenté n'en atteste pas.**

| Minute | Ce que montre l'opérateur | Preuve attendue / garde-fou |
|---|---|---|
| 0–1 | Page NovaShop, parcours utilisateur, produit et médias S3 | Montrer le symptôme réel du banc LAB ; pas de panne inventée à l'écran. |
| 1–2 | Vue GAMMA NOC : gravité, service affecté, Run et chronologie | Identifiants Run cohérents entre les vues. |
| 2–3 | Twin : NovaShop → service objet → dépendances | Distinguer topologie simulée et métriques réellement collectées. |
| 3–4 | Evidence/Core : observations horodatées, fraîcheur et corrélation | Vérifier l'origine et l'âge des observations ; refuser les preuves étrangères/périmées. |
| 4–5 | Analyst / Critic : hypothèses, désaccord, latence, abstention | Nommer les modèles et afficher UNKNOWN si la RCA n'est pas prouvée. |
| 5–6 | Policy / HITL : action proposée, autorisée ou refusée | Aucun accès production ; montrer DENY sans le maquiller en réussite. |
| 6–7 | Worker / Temporal : tentative et résultat **si reçus présents** | Ne pas inférer l'exécution à partir d'un bouton ou d'un statut UI. |
| 7–8 | Verify : avant/après, restauration du service et observations | Comparer les mêmes ressources et le même Run ; pas de RECOVERED sans mesures. |
| 8–9 | Learn / dossiers NOC : historique, récidive, décision finale | Learn seulement avec reçu éligible ; distinguer archivage et apprentissage. |
| 9–10 | Bilan : MTTR mesuré, impact, preuves, limites, HOLD LAB | Exposer clairement les écarts et l'absence d'admission indépendante. |

## Sélection du Run

Utiliser **un seul Run réellement présent** dans les preuves du kit installé et relever : identifiant, SHA du candidat, heure de collecte, identité de la source, Evidence, décision Policy, reçus Worker/Temporal, Verify, Learn, et chemins des captures. Les runs `RUN-46242DD8A6AB1768` et `RUN-844335CE9B65ACCB` sont cités dans #1047 comme recettes S3 **DENY** : ne pas les présenter comme des remédiations réussies.

## Réemploi des acquis — ne pas relancer par défaut

- PR #1047 : GAMMA NOC, fraîcheur S3, kit installé et captures ; consulter les preuves liées dans la description de la PR. L4 non qualifié.
- PR #1048 : tests négatifs sur identité source absente et Evidence étrangère, CI `49632961731`, `49632961804`, `49632961780` SUCCESS au SHA parent.
- Artefact `capacity-preparation-proof` ID `16925725805` : consulter les originaux plutôt que régénérer des images.
- La revue GitHub `6359441086` est COMMENTED, **pas** APPROVED. Issue de revue D : #1049.

## Conditions d'arrêt

Arrêter le récit d'exécution et basculer en « preuves insuffisantes / HOLD » si le Run affiché diffère du Run des reçus, si une preuve est absente/étrangère/périmée, si l'identité de la source est inconnue, si la décision Policy est DENY, ou si le reçu Worker/Temporal manque. Le public doit voir la raison du refus et l'étape atteinte, sans écran de succès synthétique.

## Critères d'acceptation de la démonstration

1. Parcours NovaShop → GAMMA → Twin → Evidence → IA → Policy → Worker/Temporal (si exécuté) → Verify → Learn (si éligible) navigable sur bureau 1920×1080 et 1440×900.
2. Captures reliées au même Run, au SHA et aux médias originaux ; séparation visible entre simulation, mesure réelle, IA et action.
3. Démonstration du refus de clôture pour identité manquante / Evidence étrangère.
4. Rapport final : ce qui a été réellement mesuré, ce qui a été refusé, ce qui reste UNKNOWN, et état d'admission LAB.
5. Aucune affirmation d'installation V4 ou d'admission indépendante sans preuve externe ; `production_authorized=false`.

Ce document est un **script de présentation**, pas une certification de bout en bout. La recette D indépendante et l'ancre de confiance hors enveloppe restent séparées.
