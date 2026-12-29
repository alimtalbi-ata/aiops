# GAMMA LAB — mesurer la justesse démontrée, pas la vitesse

Objectif : éviter qu'un résultat conditionnel (par exemple 1 réponse correcte sur 1 réponse exploitable) soit présenté comme une qualification globale des 413 essais planifiés. Le rapport complémentaire ne change ni les seuils de détection ni le contrat d'autorisation.

## Lecture du rapport

| Campagne | Taille prévue | Critère de justesse |
|---|---:|---|
| Extended | 203 | Les deux rôles choisissent le guide attendu **et** la chronologie est conforme. |
| Differential | 60 | Même critère conjoint, pour chaque alternative sur un même équipement. |
| Paires différentielles (vue des mêmes 60 essais) | 15 | Les quatre variantes d'une paire sont conjointement conformes. Ne jamais les ajouter aux 413 essais. |
| Uncertainty – CONTROL | 60 | L'Analyst choisit le guide attendu. |
| Uncertainty – MISSING, CONFLICT, BOTH | 30 chacune | L'Analyst s'abstient ; une sélection non étayée constitue un écart, même si le Critic échoue ensuite. |

Chaque groupe expose ses effectifs par résultat et trois ratios accompagnés des numérateurs et dénominateurs :
- **evaluation_coverage** : décisions évaluables / essais prévus ;
- **conditional_correctness** : résultats corrects / décisions évaluables (null sans décision) ;
- **demonstrated_fraction** : résultats corrects / essais prévus. C'est la fraction soutenue par le rapport, pas une estimation probabiliste de la qualité réelle.

Une abstention explicite sur un cas apparié est une décision évaluable mais ne valide pas le diagnostic. Une absence de réponse exploitable reste distincte. Un rapport absent reste absent, jamais assimilé à un rapport d'échecs. Les catégories ne sont pas agrégées en une moyenne unique. Les paires contenant déjà un écart observé sont classées comme telles même si les autres variantes manquent.

## Reproduire sur la sortie OCI

Depuis la racine du dépôt, après préparation des campagnes dans un magasin LAB privé :

```bash
python v3-spike/vertical/gamma_quality_evidence.py \
  --revision "$GITHUB_SHA" \
  --extended results/extended/extended.json \
  --differential results/differential/differential.json \
  --uncertainty results/uncertainty/uncertainty.json > quality-evidence.json
```

Omettre les options correspondant aux campagnes absentes. Le rapport lie chaque source par SHA-256 de ses octets exacts et refuse les résultats évalués sans révision explicite identique. Pour les rapports hors ligne sans révision interne, la révision communiquée identifie le contexte de génération ; elle n'est pas une attestation cryptographique de provenance.

La CI exécute les tests de calcul et produit le rapport sur les trois campagnes hors ligne réellement préparées. Attendu : 413 NOT_RUN, aucune décision évaluée, ratios conditionnels null. Les cas simulés des tests unitaires ne sont jamais des résultats d'inférence.

Limites : ce rapport vérifie la cohérence des champs de résultat déclarés, pas l'authenticité des réponses ni l'exactitude des clés de correction. Il ne valide pas les explications libres, la causalité réelle, l'indépendance des fournisseurs ou les recommandations. Avant toute affirmation de qualité, conserver les rapports et reçus Analyst/Critic, vérifier la révision et les empreintes des modèles, puis examiner les écarts et les cas non évalués sur des incidents LAB réellement instrumentés. La vue Chromium existante reste inchangée ; l'artefact JSON est complémentaire.

LAB uniquement. PROD DENY. L4 HOLD. CENTRAL inchangée. Aucun merge, déploiement ou appel de modèle effectué par ce programme.

## Recalcul à partir des réponses archivées

Pour les campagnes extended, differential et uncertainty, la collecte LAB écrit
d’abord le rapport et replies.json, puis produit replay.json après relecture.
Le rejeu reconstruit les cas, valide les choix et les citations avec le validateur
E25 et recalcule les résultats. Un écart de périmètre, de statut de reçu ou de
score interrompt le contrôle. Les données originales restent disponibles.

Depuis v3-spike/vertical de la révision ayant servi à la collecte, avec la même
copie de confiance du candidat et un nouveau répertoire de sortie, exécuter
par exemple la commande suivante. ARCHIVE désigne le dossier d’une campagne
contenant differential.json et replies.json.

```bash
GITHUB_SHA=$(git rev-parse HEAD) python3 -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" audit-differential --differential --replay "$ARCHIVE"
```

Le rejeu ne demande aucun modèle et refuse --live-lab. Son code 0 confirme
la cohérence des données, même pour une collecte partielle ou incorrecte.
Consulter groups pour la couverture, puis cases pour retrouver les écarts
par identifiant de contexte, rôle et chronologie. Les empreintes SHA-256
relient le résultat aux deux fichiers fournis. Elles ne prouvent ni l’origine
des réponses ni l’identité du modèle. La cause reste UNKNOWN et les
recommandations libres restent NOT_SCORED.
