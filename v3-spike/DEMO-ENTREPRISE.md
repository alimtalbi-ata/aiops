# AIOps V3 · Recette opérateur et démonstration entreprise

13 décembre 2026 · LAB isolé · pilote privé hors ligne · production interdite

## Décision de développement

Priorité à une prise de poste reproductible, deux dossiers explicables et une décision humaine traçable. Limiter le travail en cours à trois lots. Une personne extérieure à l'équipe doit pouvoir retrouver la preuve de chaque affirmation sans ouvrir un terminal. Les horodatages du conducteur sont des durées de présentation. Les durées de traitement viennent des reçus.

## Poste NOC livré sur la branche de démonstration

[Qualification Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/49134947821) au commit d07f5b3a · [archive originale 16685385110](https://github.com/alimtalbi-ata/aiops/actions/runs/49134947821/artifacts/16685385110). La version signée du pilote n’a pas été modifiée.

**Accès.** Depuis GAMMA, cliquer sur « Dossiers NOC · Archives » dans la navigation. Pour une présentation sans installation, extraire GAMMA-NOC.html et l’ouvrir dans un navigateur local avec JavaScript activé. Aucun fichier à importer ni service à lancer. Dans les deux cas, vérifier le bandeau « Archives LAB ». La projection locale contient deux dossiers préparés et aucune télémétrie en direct.

**Parcours.** Filtrer les résolus et ouvrir NovaShop. Lire « Impact et relève », examiner « IA et décision », puis relier « Traçabilité » au dossier. Revenir par « File de relève », sélectionner les bloqués et ouvrir le cache. Faire justifier à l'opérateur la différence entre les deux décisions. La proposition de transmission est locale. Réserver les fichiers originaux et la capture Temporal à l’approfondissement technique.

**Contrôle.** Trois formats desktop testés, 1920 × 1080, 1600 × 1000 et 1440 × 900. Le contrôle a refusé la première version pour un débordement à 1440 × 900. Après correction, 21 captures NOC et six captures de relecture, sans dépassement de la fenêtre NOC. Export local contrôlé sous Chromium à 1440 × 900. Aucune requête supplémentaire pendant le parcours. La modification du numéro de Run dans les données exportées est rejetée. Un contrôle d’intégrité interne ne constitue pas une signature. Comparer les empreintes ci-dessous à la source de confiance avant diffusion privée.

| Fichier | SHA-256 |
|---|---|
| GAMMA-NOC.html | `8bb19c55e9febc1c4e2e31284f2c9e51f4cff60bbc7f12c0117e627ca7df6e57` |
| ZIP de qualification | `c3d77fcea55489b193dd01a01a5bb31c7288e146344463ba1e0bd39b8db582fb` |

**Préparation reproductible.** Depuis la racine du dépôt, utiliser les deux ZIP originaux indiqués dans la matrice. Exécuter `python3 v3-spike/qa/gamma_dossiers.py E34.zip E32.zip --out GAMMA-NOC.html`. Le script vérifie les empreintes des ZIP, les identifiants, les mesures et la conformité des champs affichés, puis extrait le même composant que GAMMA. Il ne consulte aucun service. Conserver les originaux avant expiration des artefacts Actions.

**Prochain lot A.** Éviter de refaire les captures identiques. Préparer l’exercice E17 sur ses propres reçus et la répétition chronométrée. Pour un parcours connecté, exiger une source de données distincte de la file d’archives et un état explicite en l’absence de données.

## Relève technique du pilote privé

Le diagnostic du daemon du run 49120505713 est dépassé. La vérification suivante doit porter sur une seule installation avec les modèles. Pour chaque ZIP ci-dessous, l’empreinte des octets téléchargés correspond à celle de GitHub Actions. Cela ne remplace pas la vérification cryptographique de la livraison.

| Campagne sur aiops-recovery-data | Reçu vérifié | Portée |
|---|---|---|
| [Démarrage isolé](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49124028426) · 16681010317 | 19 images, 9 services AIOps sains, 9 services NovaShop et 11 tâches. Catalogue HTTP 200, commande test 201 puis relecture 200, trois médias | 0 route externe, aucun téléchargement amont d’image. Modèles arrêtés, aucun incident injecté. |
| [Restauration à froid](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49130528178) · 16683506013 | RESTORE-RECEIPT.json confirme 8 parties, 2 archives et les deux réponses structurées en 22,407 s cumulées | Mode réseau none. Aucun démarrage du socle. Le fichier interne inference-check.json seul ne qualifie pas la restauration. |
| [Avis IA hors ligne](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49133503248) · 16684302626 | Empreintes des modèles identiques à la restauration. Analyst 3,609 s, Critic 52,578 s. Accord sur C001 | Entrée synthétique distincte de NovaShop. Aucune écriture métier, aucun incident exécuté, aucune autorisation. |

**Prochaine vérification C et D.** Rechercher d’abord une exécution commune plus récente. Si elle manque, réutiliser les procédures qui ont réussi sur un seul récepteur sans liaison externe. Prouver la présence des modèles par leurs empreintes, la santé des services et une lecture IA sans écriture sur ce même récepteur. Conserver un identifiant commun d’installation, les phases, les horodatages et les mesures de ressources. En cas d’échec, indiquer la première dépendance indisponible. Ne pas déclencher de remédiation pour enregistrer une vidéo. Le démarrage et le conseil IA sur le même hôte ne suffiront pas à démontrer une remédiation complète en direct.

## Ce que les preuves permettent de dire

| Périmètre | Preuve | Limite et décision |
|---|---|---|
| Pilote privé | [Livraison](https://github.com/alimtalbi-ata/aiops-recovery-data/releases/tag/pilot-v3-offline-172f00da-941d9e70) · AIOps 172f00da et NovaShop 941d9e70 | 11 + 8 images prévues. Démarrage et IA isolés vérifiés séparément. Essai commun encore à prouver. |
| Enterprise | [Démarrage](https://github.com/alimtalbi-ata/aiops/actions/runs/49132635389) · b35854e1 · récepteur e6cac73e | 24 images, 13 services techniques et 6 métier. Cinq cibles, huit comparaisons de métriques. GAMMA, Temporal UI et GLPI testés en HTTP, Mattermost par ping, n8n santé et isolation. Aucun incident métier dans cette exécution. |
| NovaShop | [E34](https://github.com/alimtalbi-ata/aiops/actions/runs/49117451819/artifacts/16677069486) · RUN-EB1620BEB14FEF14 | Restauration physique et Verify privé attestés, Core et PostgreSQL RESOLVED. aiops_verify_attested=false. Ne pas attribuer l'attestation privée au moteur générique. |
| GAMMA | [Captures antérieures](https://github.com/alimtalbi-ata/aiops/actions/runs/49127650545) · 3b238b2f | Relecture locale. L'écran RAG et la clôture E34 portent des Run distincts. Ces vues sont antérieures au nouveau poste NOC. |
| Cache | [E32](https://github.com/alimtalbi-ata/aiops/actions/runs/49002041790/artifacts/16628408685) · RUN-94158055D713B6A4 | Temporal terminé, composant NOT_RECOVERED, Core BLOCKED v4, PostgreSQL concordant, Learn inéligible. |
| Intégration | #1035 fusionnée, #1042 e80d1f4a ouverte vers CENTRAL d4c0baef, #1043 ec770414 ouverte vers #1042 lors de l'audit | Comparer les arbres actuels et les modifications de fraîcheur physique avant intégration. La branche de démonstration part de b35854e1. Aucun verdict transféré. |

## Démonstration 1 · NovaShop en huit minutes

**0–1 min · Responsable e-commerce.** « Une fiche sans photo, description ni vidéo est-elle encore exploitable ? » Sélectionner la fiche du Casque Nova. Étiqueter la relecture LAB dès l'ouverture. Ne pas déduire d'arrêt du paiement, de clients perdus ou de perte de chiffre d'affaires. Ouvrir NovaShop dans la file de relève. Le préparateur peut aussi vérifier e34/e34.json dans la section de clôture native.

**1–2 min · Opératrice NOC.** Montrer les trois ressources du produit 1. Chaque requête passe de 200 à 503. Ouvrir les clés objet et la cible NODE-CI-ENT-NOVASHOP-S3. L'observation porte sur ces sondes. La dépendance commune est une hypothèse explicative. La cause initiale reste UNKNOWN.

**2–4 min · Analyste.** Ouvrir les reçus de revue. Analyst Qwen 0.5B en 2,72 s, Critic 7B en 42,07 s. Montrer les deux validations et expliquer ce qu'elles bornent. Le délai des modèles ne mesure ni la durée d'indisponibilité ni le MTTR. Si le présentateur ouvre le RAG, annoncer le changement de Run et revenir au dossier E34 avant la décision.

**4–5 min · Exploitation.** Montrer l'admission LAB consommée, limitée à une tentative, et la cible. Temporal a enregistré onze événements. SERVICE_UPDATE_ACCEPTED atteste la prise en compte de la demande. Attendre la vérification physique avant de conclure. La décision opérationnelle demeure DENY.

**5–7 min · Contrôle métier.** Comparer les trois retours 200 et les empreintes des contenus avec l'état initial. Lire les cinq vérifications privées, dont la commande test de 79,90 € rejouée, le catalogue et le témoin persistant. Le montant est celui de la fixture. Ne pas le présenter comme revenu récupéré.

**7–8 min · Responsable incident.** Relire CREATED v1 → RUNNING → RESOLVED v3 dans Core et PostgreSQL, puis le cas Learn LAB. Réponse au métier proposée « Les trois médias contrôlés répondent à nouveau et le contrôle de commande a réussi. L'origine de l'interruption reste à examiner. » Ne pas envoyer de message ni prétendre qu'un ticket existe sans reçu associé.

## Démonstration 2 · Le piège de la tâche terminée en trois minutes

1. Ouvrir la capture Temporal de l'archive E32. Demander si COMPLETED suffit à clore l'incident.
2. Montrer trois fenêtres de cinq essais, 5/5, 0/5 puis 0/5. Aucune interpolation. Consulter le verdict Core et le rapprochement PostgreSQL.
3. Maintenir BLOCKED, ne pas capitaliser un succès. Proposer une escalade à l'astreinte cache avec Run, dernière fenêtre et action tentée. Marquer le ticket comme à créer tant que GLPI ne confirme pas son identifiant. Aucune seconde action automatique.

## Démonstration 3 · Décision humaine E17 à qualifier

Présenter le changement à risque, l'étendue, l'expiration et le retour arrière. Montrer l'identité et le rôle de l'approbateur. Refuser sur un dossier et prouver l'absence d'effet. Sur un autre dossier admissible, vérifier autorisation, tentative unique et mesure indépendante. Expiration ou changement de cible doit invalider l'accord. Ne pas simuler un clic sur une archive. Garder hors du conducteur validé jusqu'aux preuves.

## Lots et critères de sortie

- **C · Installation.** Dernier récepteur privé, machine vierge, inventaire signé et modèles locaux vérifiés par empreinte. Prévol sans téléchargement, Docker rootless, volumes, santé, arrêt et reprise, conservation des dossiers et retour arrière documenté. Afficher la dépendance absente avant toute action. D vérifie sur les originaux.
- **B · Incident.** Fournir un index de lecture tenant, incident, Run, Evidence, décision, workflow, vérification et dossier Learn. Préserver le Run de comparaison séparé. Refuser les jointures étrangères. Chaque indicateur a une unité, un intervalle, une source et un état indisponible. Maintenir les distinctions entre candidature, action acceptée, effet et reprise.
- **A · GAMMA.** L’accès direct aux deux archives et le filtre par état sont qualifiés. Pour les données en direct, ajouter le filtre par service. Présenter impact, responsable, heure, prochaine action et chronologie. Séparer simulation, direct et archive. Liens vers les seuls objets GLPI, Grafana, Prometheus, n8n, Temporal et base corrélés. Afficher indisponible sinon. Tester effacement, fichier altéré et trois formats desktop. Capturer les étapes utiles avec légende, SHA, Run et instant.
- **D · Recette.** Vérifier hors ligne et provenance indépendamment. Refuser toute confusion entre affichage et action, entre tâches terminées et service rétabli. Qualifier séparément installation, relecture, parcours en direct et reprise après redémarrage.
- **CENTRAL · Répétition.** Un opérateur tiers mène les deux dossiers en onze minutes, puis répond aux questions sur l'impact, la décision, les mesures et la cause. Consigner les hésitations, les ruptures de contexte et les preuves manquantes. Enregistrer la vidéo commentée après validation. Chaque coupe signale un changement de Run. Aucune promotion L4 automatique.
