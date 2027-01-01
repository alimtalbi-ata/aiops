# GAMMA — qualification indépendante des réponses RCA

LAB uniquement · PROD DENY · L4 HOLD · CENTRAL inchangée. Aucun merge ni déploiement.

Référence de départ : 4a2b5506e9a0ad735ee9a70ce71cf40e5e73dd6e. Complément au [plan d'audit](GAMMA-AUDIT-ET-PLAN-LAB-2026-12-28.md), sans remplacer les campagnes existantes. Statut : protocole proposé, non exécuté.

## P0.4 — Corrigé indépendant et séparation des données

Réutiliser enterprise_scenarios, enterprise_activity, enterprise_clock, enterprise_parametric, enterprise_context, ingestion_store, measured_rca, enterprise_observation_correlation et enterprise_legacy_observation_review. Le corrigé est conservé hors des entrées du moteur et du corpus RAG. Un expert valide les cas déterminables et les preuves minimales avant exécution. Séparer par famille causale les jeux de réglage et de qualification ; aucune variante du même incident dans les deux jeux.

| Famille | Symptôme commun | Pistes concurrentes | Contrôle indépendant |
|---|---|---|---|
| Compute | Service lent | CPU, mémoire, stockage | Files CPU, pression mémoire, E/S hôte |
| Réseau | Timeout | Perte WAN, DNS, TLS | Sonde de chemin, second résolveur, négociation TLS |
| Application | HTTP 5xx | Pool, exception, dépendance | Trace de requête et sonde de dépendance |
| SQL | Timeout | Verrou, SAN, pool | Attentes SQL, files de baie, connexions |
| Alimentation | Hôte dégradé | Secteur, UPS, PDU, PSU | Mesures entrée/sortie et état des alimentations |
| Datacenter | Services dégradés | Refroidissement, réseau, énergie | Sondes indépendantes par site |
| SAN | E/S lentes | Fabric, contrôleur, capacité | Mesures hôte et baie, chemins actifs |
| NAS | Accès fichier en échec | Protocole, nœud, droits | Lecture témoin depuis client autorisé |
| S3 | Échec requête | Droits, endpoint, réplication | Lecture témoin, statut HTTP, état de réplication |
| Identité | Accès refusé | Identité, politique, dépendance | Accès témoin et journal de décision |

Pour chaque famille : cas déterminable, signal décisif absent, contradiction, bruit/duplicat, signal périmé, témoin sain, panne indépendante concomitante, et dépendance hors périmètre. Ces huit variantes sont un minimum de conception, pas un résultat de couverture. Ne pas attribuer une cause précise lorsque le contrôle indépendant ne départage pas les pistes.

## P0.5 — Comparaison appariée

A : règles existantes ; B : règles et contexte CMDB/corrélation ; C : B et IA/RAG. Utiliser uniquement les interfaces effectivement disponibles ; si A et B ne sont pas isolables sans modifier les contrats, déclarer la comparaison indisponible plutôt que créer un moteur parallèle. Même run, même fenêtre et mêmes observations pour les trois bras. Enregistrer SHA, graphe, configuration, modèle, références, verdict et raison d'abstention. Aucun événement futur ni document de résolution du même incident.

Mesures : exactitude top-1 ressource ET mécanisme sur cas déterminables ; rappel/précision incident ; abstention correcte sur cas indéterminables ; affirmations non étayées ; validité des références ; exactitude des impacts observés versus potentiels. Publier numérateurs et dénominateurs par famille, et les gains/régressions appariés. Une abstention sur un cas déterminable est un échec. Aucun score global ne doit masquer les erreurs critiques.

## P0.6 — Critères de sortie

- Zéro preuve inventée, rétablissement non vérifié ou indisponibilité critique affirmée sans preuve dans le jeu de qualification.
- Toute régression analysée et transformée en test ciblé avant nouvelle qualification sur jeu indépendant.
- Chromium : retirer puis réintroduire une preuve décisive ; contrôler verdict, chemins, références et isolation entre runs.
- OCI DEMO : conserver le corrigé hors du moteur et des données consultables par IA ; comparer manifestes et digests pour un changement isolé. Ne pas modifier Enterprise pour un scénario seul.
- Publier résultats bruts et limites ; distinguer fixtures, mesures LAB et dossiers réels. Aucun seuil de précision globale fixé avant revue du jeu indépendant.

## Ordre de livraison

1. Inventorier les contrats d'entrée/sortie et préparer les cas avec expert.
2. Implémenter le rejeu indépendant et les contrôles anti-fuite.
3. Exécuter A/B/C si les interfaces et modèles sont disponibles.
4. Corriger les erreurs, rejouer les régressions et qualifier sur un autre jeu.
5. Intégrer le parcours opérateur et les preuves CI/Chromium, puis vérifier le packaging granulaire.

Aucune exécution, validation IA réelle ou qualification matérielle n'est revendiquée par ce document.
