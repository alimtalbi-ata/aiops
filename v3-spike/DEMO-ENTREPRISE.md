# AIOps V3 · Recette opérateur et démonstration entreprise

13 décembre 2026 · LAB isolé · pilote privé hors ligne · production interdite

## Décision de développement

Priorité à une prise de poste reproductible, deux dossiers explicables et une décision humaine traçable. Limiter le travail en cours à trois lots. Une personne extérieure à l'équipe doit pouvoir retrouver la preuve de chaque affirmation sans ouvrir un terminal. Les horodatages du conducteur sont des durées de présentation. Les durées de traitement viennent des reçus.

## Ce que les preuves permettent de dire

| Périmètre | Preuve | Limite et décision |
|---|---|---|
| Pilote privé | [Livraison](https://github.com/alimtalbi-ata/aiops-recovery-data/releases/tag/pilot-v3-offline-172f00da-941d9e70) · AIOps 172f00da et NovaShop 941d9e70 | 11 + 8 images prévues. Recontrôler le dernier récepteur et les modèles sur disque avant de promettre le mode hors ligne. |
| Enterprise | [Démarrage](https://github.com/alimtalbi-ata/aiops/actions/runs/49132635389) · b35854e1 · récepteur e6cac73e | 24 images, 13 services techniques et 6 métier. Cinq cibles, huit comparaisons de métriques. GAMMA, Temporal UI et GLPI testés en HTTP, Mattermost par ping, n8n santé et isolation. Aucun incident métier dans cette exécution. |
| NovaShop | [E34](https://github.com/alimtalbi-ata/aiops/actions/runs/49117451819/artifacts/16677069486) · RUN-EB1620BEB14FEF14 | Restauration physique et Verify privé attestés, Core et PostgreSQL RESOLVED. aiops_verify_attested=false. Ne pas attribuer l'attestation privée au moteur générique. |
| GAMMA | [Captures antérieures](https://github.com/alimtalbi-ata/aiops/actions/runs/49127650545) · 3b238b2f | Relecture locale. L'écran RAG et la clôture E34 portent des Run distincts. Refaire les captures du rendu modifié, sans réinjecter la panne. |
| Cache | [E32](https://github.com/alimtalbi-ata/aiops/actions/runs/49002041790/artifacts/16628408685) · RUN-94158055D713B6A4 | Temporal terminé, composant NOT_RECOVERED, Core BLOCKED v4, PostgreSQL concordant, Learn inéligible. |
| Intégration | #1035 fusionnée, #1042 e80d1f4a ouverte vers CENTRAL d4c0baef, #1043 ec770414 ouverte vers #1042 lors de l'audit | Comparer les arbres actuels et les modifications de fraîcheur physique avant intégration. La branche de démonstration part de b35854e1. Aucun verdict transféré. |

## Démonstration 1 · NovaShop en huit minutes

**0–1 min · Responsable e-commerce.** « Une fiche sans photo, description ni vidéo est-elle encore exploitable ? » Sélectionner la fiche du Casque Nova. Étiqueter la relecture LAB dès l'ouverture. Ne pas déduire d'arrêt du paiement, de clients perdus ou de perte de chiffre d'affaires. Dans la version actuelle importer e34/e34.json dans la section de clôture native GAMMA.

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
- **A · GAMMA.** Depuis la file NOC, ouvrir le dossier sans sélecteur de fichier pour l'opérateur. Réserver l'import au préparateur. Filtrer par service et état. Présenter impact, responsable, heure, prochaine action et chronologie. Séparer simulation, direct et archive. Liens vers les seuls objets GLPI, Grafana, Prometheus, n8n, Temporal et base corrélés. Afficher indisponible sinon. Tester effacement, fichier altéré et trois formats desktop. Capturer les étapes utiles avec légende, SHA, Run et instant.
- **D · Recette.** Vérifier hors ligne et provenance indépendamment. Refuser toute confusion entre affichage et action, entre tâches terminées et service rétabli. Qualifier séparément installation, relecture, parcours en direct et reprise après redémarrage.
- **CENTRAL · Répétition.** Un opérateur tiers mène les deux dossiers en onze minutes, puis répond aux questions sur l'impact, la décision, les mesures et la cause. Consigner les hésitations, les ruptures de contexte et les preuves manquantes. Enregistrer la vidéo commentée après validation. Chaque coupe signale un changement de Run. Aucune promotion L4 automatique.
