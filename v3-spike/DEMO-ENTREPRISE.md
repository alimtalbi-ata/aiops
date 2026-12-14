# AIOps V3 · Recette opérateur et démonstration entreprise

13 décembre 2026 · LAB isolé · pilote privé hors ligne · production interdite

## Décision de développement

Priorité à une prise de poste reproductible, trois dossiers explicables et une décision humaine traçable. Limiter le travail en cours à trois lots. Une personne extérieure à l'équipe doit pouvoir retrouver la preuve de chaque affirmation sans ouvrir un terminal. Les horodatages du conducteur sont des durées de présentation. Les durées de traitement viennent des reçus.

## Candidat de convergence P0 · 13 décembre

**Point d’entrée de la recette.** [Branche de travail au commit `960728fb`](https://github.com/alimtalbi-ata/aiops/tree/960728fbfea3ffc1fb5326a7d69ebeef438d96cb) de [la PR #1047](https://github.com/alimtalbi-ata/aiops/pull/1047), dont la base est #1046. Le portail conserve le triage et les décisions. Il ouvre les deux dossiers d’archives dans une fenêtre séparée. Les vérifications suivantes concernent le LAB. Aucune fusion CENTRAL, modification de la distribution signée ou autorisation de production.

| Lot | Décision et preuve | Limite de la preuve |
|---|---|---|
| 01 · Assemblage | #1042 `e80d1f4a` → #1044 `07912268` → #1045 `d4de04e9` → #1046 `68ff1a99` → #1047. Conserver LICENSE de CENTRAL `138bb53b`. [Depuis `9c29a182`](https://github.com/alimtalbi-ata/aiops/commit/9c29a182840f35f2ee0c1a89d4742ae05331882a), reprendre les six fichiers S3 de publication, revue, admission et tests après comparaison de leurs bases. | [#1043](https://github.com/alimtalbi-ata/aiops/pull/1043) diverge de #1042 de 59 commits contre 5 au point comparé. Les autres modifications de cette branche restent à examiner séparément. |
| 01 · Poste NOC | [Relecture Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/49149407524/artifacts/16690764102) à `960728fb`. Fenêtre d’archives et export repris de `589ea6df`. 21 captures NOC et 3 de relecture, aux trois dimensions desktop. Conserver une troisième campagne ouverte, consulter E34 puis E32, revenir au Run initial. | Zéro requête supplémentaire pendant le parcours. Altération rejetée. L’export GAMMA-NOC.html conserve l’empreinte `8bb19c55e9febc1c4e2e31284f2c9e51f4cff60bbc7f12c0117e627ca7df6e57`. Les dossiers historiques ne représentent pas la panne du lot 03. |
| 02 · Décisions | [Échec de départ](https://github.com/alimtalbi-ata/aiops/actions/runs/49144666610/artifacts/16689632486). La revue `AI-12eca1bb241e4e9f821a5d98dceed625` était présente dans le reçu. La reproduction du rendu avec les deux identifiants de Run ajoutait le verdict au nom attendu. Garder `Read decision <ID>` et associer le verdict visible par `aria-describedby`. | [17 contrôles GAMMA](https://github.com/alimtalbi-ata/aiops/actions/runs/49149407560) à `960728fb`, dont clic exact, refus du Run étranger et effacement sur absence de reçu. Sélecteur et délai de lecture inchangés. |
| 02 · Kit source | [Recette installée](https://github.com/alimtalbi-ata/aiops/actions/runs/49149882099/artifacts/16691308217) sur le commit temporaire `0e39f027` de #1047. [Aucun fichier différent du candidat](https://github.com/alimtalbi-ata/aiops/compare/960728fbfea3ffc1fb5326a7d69ebeef438d96cb...0e39f027006c1eb5c9cdaa80a0f3b27ef6600668). 15 vues GAMMA, 3 récidives, 7 transitions et 18 empreintes de captures vérifiées. | Trois rétablissements et trois escalades dans la campagne de capacité CPU, disque et connexions à la base. Relecture après redémarrage. `l4_ready=false`. Les expériences E21, E25 et E28 étaient exclues de ce lancement. |
| 03 · Mesure S3 | [Panne isolée à `960728fb`](https://github.com/alimtalbi-ata/aiops/actions/runs/49149407596/artifacts/16690373533) après 18 tests. Run `RUN-46242DD8A6AB1768`. Collectes minimales S3 et PostgreSQL à `18:52:11,786` et `18:52:16,786` UTC. Première lecture à `18:52:12`. Quatre relectures intermédiaires écartées. Trois empreintes Evidence recalculées. | De l’injection à la relecture, 8,548 s. Sur l’horloge propre au contrôle, 53,690 s restantes. Trois médias HTTP 200 → 503 → 503 → 200 après remise en état par le banc. PostgreSQL disponible. Core CREATED, DENY. Ce contrôle n’exécute ni modèle, ni Worker, ni Verify, ni Learn. |
| 03 · Répétition | [Seconde panne sur le même commit](https://github.com/alimtalbi-ata/aiops/actions/runs/49149877164/artifacts/16690219667) · `RUN-844335CE9B65ACCB`. Trois lectures écartées. La collecte à `18:56:51,334` UTC avait avancé mais précédait la requête à `18:56:53`. La suivante à `18:56:53,042` a été retenue. | 10,038 s jusqu’à la relecture. Budget restant de 56,246 s. Nouvel incident et trois autres preuves. Même remise en état par le banc. Maintenir le refus et séparer les deux Run. |

**Deux écarts à conserver dans le bilan.** [E32](https://github.com/alimtalbi-ata/aiops/actions/runs/49106636475/artifacts/16673526713) a publié le Run cache `RUN-794A4A7E80F06E07`, puis échoué sur une paire de modèles incomplète. Trois paires validées sur quatre. Le [contrôle de la paire](https://github.com/alimtalbi-ata/aiops/blob/63606ba994a23940bdbc22999018bbef0d156262/v3-spike/qa/dependency_preaction_integrated.py#L185-L186) vérifie le nombre, le statut et le modèle par position. Le cas en échec ne conserve pas le détail des appels. Les 54,750 s écoulées ne permettent d’attribuer ni le rôle en défaut ni une expiration. Pour la prochaine campagne, conserver ces trois éléments par rôle dès le retour du registre, avant de rejeter la paire. [E33](https://github.com/alimtalbi-ata/aiops/actions/runs/49105068967/artifacts/16672163860) a produit un désaccord sur le média absent malgré deux sorties valides. Écarter le prompt expérimental qui exigeait deux accords. Préserver l’abstention. Ces deux campagnes sont distinctes des dossiers NOC.

**Relecture par D.** Télécharger les six ZIP d’origine liés au tableau et au bilan, sans les recompresser. Nommer les copies locales selon la commande. Le [contrôle hors ligne](qa/audit_convergence_p0.py) vérifie les empreintes des archives et les résultats attribués à chaque révision. Un contrôle conforme conserve les échecs historiques. Il ne vaut pas avis indépendant de D.

```bash
python3 -B -O v3-spike/qa/audit_convergence_p0.py s3.zip --repeat repeat.zip --noc noc.zip --kit kit.zip --e32 e32.zip --e33 e33.zip
```

**Décision à prendre.** A vérifie la prise de poste avec un tiers. B relie le motif de refus au Run et à ses preuves. C prépare la recette du pilote privé sur hôte isolé à partir de la révision retenue. D relit les originaux par révision. CENTRAL attend ces éléments avant arbitrage. En cas d’écart, retirer la branche de travail de la sélection, revenir au portail d’archives qualifié ci-dessous et maintenir le refus d’action. Ne pas restaurer le défaut de lecture de #1046 dans une distribution.

### Lot 04 · Dossier de preuves dans GAMMA

[Deux commits de travail au-dessus de #1047](https://github.com/alimtalbi-ata/aiops/compare/960728fbfea3ffc1fb5326a7d69ebeef438d96cb...320d956a4710e388d9ed07e584ab307eb33bda2d) sur `integration/p0-gamma-incident-index-20261213`. Ce développement reste séparé du kit installé de #1047.

Après ouverture d’un Run dans le contexte entreprise, le dossier affiche le tenant synthétique, l’incident, le Run et la cible. Les liens mènent aux signaux déjà lus. Après consultation des reçus, les avis, la décision, les références Learn antérieures et le workflow E17 sont accessibles depuis ce même dossier. Le Run utilisé par Verify reste identifié comme une comparaison. Une pièce manquante est indiquée. Aucun appel de modèle ni droit d’exécution n’est ajouté.

[Contrôle Chromium et captures](https://github.com/alimtalbi-ata/aiops/actions/runs/49152334929/artifacts/16691828911) · 17 tests réussis, avec des données synthétiques pour la nouvelle liaison. Rejet du tenant, du Run, de l’incident et de l’empreinte étrangers. Effacement au changement A → B → A et à l’ouverture des archives. [Relecture des originaux NOC](https://github.com/alimtalbi-ata/aiops/actions/runs/49152334962/artifacts/16691764840) · les 24 empreintes de captures et celle de l’export local ont été vérifiées.

**Limites.** La liaison dans le navigateur ne qualifie pas les droits multi-tenant du serveur. Les six preuves des essais S3 n’indiquent pas de tenant. Aucune attribution implicite. Avant intégration, B et C doivent obtenir la portée du tenant depuis un contexte serveur de confiance et conserver les relations de comparaison. A et D doivent contrôler le raccordement des avis et de Verify sur des reçus intégrés au même pilote. Aucune transposition du résultat du kit #1047.

### Lot 04 · Relecture serveur de la décision

[Complément serveur `4b6fc75f`](https://github.com/alimtalbi-ata/aiops/compare/320d956a4710e388d9ed07e584ab307eb33bda2d...4b6fc75f2ecabcc54751897cc8ca9873edeedaee). À l’ouverture d’une décision liée au dossier, GAMMA transmet le Run sélectionné avec la revue. Le serveur lit le registre SQLite, reconstruit les contextes des Run de la revue depuis Core, Twin et Evidence, vérifie les citations et renvoie la cible, l’incident et les identifiants vérifiés pour ce Run. Le navigateur exige cette réponse pour rattacher l’avis. La consultation historique reste possible séparément.

[Recette GitHub Actions](https://github.com/alimtalbi-ata/aiops/actions/runs/49153160148) · 5 tests de télémétrie et de liaison, 2 de parcours et 15 de GAMMA HTTP. [Captures du dossier synthétique](https://github.com/alimtalbi-ata/aiops/actions/runs/49153160148/artifacts/16692204498). Le test HTTP utilise GAMMA et SQLite avec des services amont simulés. Les contrôles incluent le refus d’un tenant contradictoire à la lecture Core ou Evidence et d’une pièce incohérente du second Run. [Relecture NOC](https://github.com/alimtalbi-ata/aiops/actions/runs/49153023095) au commit précédent `2167b459`. Seul le fichier de test serveur a ensuite changé.

**Portée restante.** Cette vérification protège la cohérence du LAB synthétique. Le champ `tenant_acl_qualified` reste faux. Les anciennes preuves sans tenant ne deviennent pas des preuves d’identité. Qualifier la session authentifiée, les lectures de deux tenants sur les services réels et l’installation de cette branche avant décision d’intégration. La PR #1047 reste inchangée.

### Lot 04 · Services réels du LAB et décision partagée

[Recette intégrée 49154216182](https://github.com/alimtalbi-ata/aiops/actions/runs/49154216182) au [commit 16a18451](https://github.com/alimtalbi-ata/aiops/commit/16a184519a244ff7f2ae9ff6c5773a74f09e443c). Après correction du chargement initial du Twin, le banc jetable utilise PostgreSQL, Core, Twin, Evidence, GAMMA et un registre SQLite rouvert. Les trois incidents sont synthétiques. Les fournisseurs de réponses Analyst et Critic sont déterministes et arrêtés avant consultation. [22 tests GAMMA](https://github.com/alimtalbi-ata/aiops/actions/runs/49154216132) réussis sur le même commit.

| Cible | Run | Résultat pour la revue AI-966759fb3f95465bb8d7325fcb324aca |
|---|---|---|
| WAN | RUN-652B20F489A7BFDB | EVD-5632D7FBAA61B7FE |
| Réseau de Lyon | RUN-30E290200646C84E | EVD-16FAD3015A266208 |
| Autre incident WAN | RUN-C01ADA473EB703FF | Consultation liée refusée |

[Rapport JSON et trois captures Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/49154216182/artifacts/16692607872) · SHA-256 de l’original `b88dbd997501ee5febdd42ea4819cab4a1ff4b3e5fc585f90d322738e2c0f5ce`. Les deux captures WAN sont identiques. La capture Lyon affiche uniquement sa référence. Le serveur refuse aussi une requête qui tente de fournir le tenant. Les trois Run restent CREATED et la décision reste DENY.

**Limites.** La topologie et les preuves ont été relues dans les services du LAB. Aucune inférence réelle, exécution Worker, qualification de session multi-tenant ou installation du pilote signé dans cet essai. Reste à qualifier le parcours avec deux identités authentifiées et une revue réelle. La PR #1047 reste séparée.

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

Le diagnostic du daemon du run 49120505713 est dépassé. Le démarrage, la cohabitation et l’incident mesuré ont été qualifiés par étapes. Les exécutions restent distinctes. Pour chaque ZIP ci-dessous, l’empreinte des octets téléchargés correspond à celle de GitHub Actions. Cela ne remplace pas la vérification cryptographique de la livraison.

| Campagne sur aiops-recovery-data | Reçu vérifié | Portée |
|---|---|---|
| [Démarrage isolé](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49124028426) · 16681010317 | 19 images, 9 services AIOps sains, 9 services NovaShop et 11 tâches. Catalogue HTTP 200, commande test 201 puis relecture 200, trois médias | 0 route externe, aucun téléchargement amont d’image. Modèles arrêtés, aucun incident injecté. |
| [Restauration à froid](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49130528178) · 16683506013 | RESTORE-RECEIPT.json confirme 8 parties, 2 archives et les deux réponses structurées en 22,407 s cumulées | Mode réseau none. Aucun démarrage du socle. Le fichier interne inference-check.json seul ne qualifie pas la restauration. |
| [Avis IA hors ligne](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49133503248) · 16684302626 | Empreintes des modèles identiques à la restauration. Analyst 3,609 s, Critic 52,578 s. Accord sur C001 | Entrée synthétique distincte de NovaShop. Aucune écriture métier, aucun incident exécuté, aucune autorisation. |

### Cohabitation vérifiée sur un récepteur isolé

La [campagne commune 49137449702](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49137449702) a réussi au commit `c2f452e71b6a4688623cfc4e121550a65c5dfca5`. [Archive originale 16685949716](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49137449702/artifacts/16685949716) · SHA-256 `c1a9d774ff3b60a395c7dd3aefb8bf9a630294877cf17dc17f66fc8bb1de5412`. [Vérificateur hors ligne](https://github.com/alimtalbi-ata/aiops-recovery-data/blob/b979cae12a8be4c28fa4cfa779de4ce9e2a1070c/docs/pilot-v3/read_joint_proof.py) publié après la qualification, sans modifier la campagne.

- Les deux inventaires, avant et après revue, concordent sur le même moteur Docker et le même espace réseau de réception. Neuf services AIOps sains, onze tâches pour neuf services NovaShop, un conteneur Ollama. Identifiants, images et dates de démarrage identiques, zéro redémarrage. Catalogue 200, commande de test 201 puis relecture 200 avant le conseil.
- Les 19 images de produit et le moteur additionnel ont été chargés à partir des archives téléchargées avant l’isolation. VM GitHub hébergée et jetable, Linux, 7,8 Gio de RAM, Docker avec privilèges dans un espace réseau sans route externe. Le job libère de l’espace sur cette VM vierge en retirant des SDK préinstallés inutiles avant le checkout. Ne pas exécuter ce nettoyage sur un poste utilisateur. Cette preuve ne qualifie ni le déploiement rootless ni une installation persistante chez un client.
- Ollama fonctionne sur sa boucle locale, avec deux modèles vérifiés. Le script de recette appelle le protocole de conseil AIOps sur une entrée synthétique S3 distincte des mesures de démarrage. Aucun incident réel, aucune autorisation, aucune écriture métier par le conseil. L’essai suivant relie le conseil à un incident mesuré.
- [Premier essai 49136112798](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49136112798) en échec au stade du conseil. Le code UNAVAILABLE_OR_INVALID ne permet pas de trancher la cause. La deuxième campagne sépare les chargements et borne les appels de conseil à 120 s sans modifier la fraîcheur avant action. Analyst 2,358 s de chargement puis 6,798 s d’inférence. Critic 23,148 s puis 94,179 s. Total 126,561 s, un avis par rôle sans nouvelle tentative.

### Incident mesuré sur le même pilote privé

[Campagne physique 49141994848](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49141994848) au commit `2f7c99f4dab356a11927921ba5dfb28e3c33560c`. [Original 16688213181](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49141994848/artifacts/16688213181) · SHA-256 `d9810a371bddc67853d62ba970459cfdf82e519366bcd76ababa1a7e9271cd0a`. Les 19 images de produit restent inchangées. Le récepteur jetable utilise les adaptateurs du commit `9e1a2915`. Les appels Core et Evidence passent par la boucle locale du LAB. Le moteur IA n’a pas d’accès réseau externe.

**Périmètre.** Le banc contrôle le stockage S3 de NovaShop. Il passe temporairement d’une réplique à zéro puis restaure une réplique dans sa phase de nettoyage. L’IA ne contrôle jamais le service. Le trafic est synthétique. HTTP et Prometheus sont mesurés. Core a créé `RUN-4680F0272B1169C6` et `INC-CI-INGEST-97e78096425aa29084a70036be73f695`. Le tenant synthetic-demo provient de la fiche d’ingestion. Ce cas ne teste pas le franchissement de tenant. L’actif est NODE-CI-ENT-NOVASHOP-S3.

| Étape UTC | S3 | Image, description, vidéo | Preuve |
|---|---|---|---|
| 17:49:14 · Référence | Disponible | 3 × HTTP 200 | O001 · EVD-E00AD314519353FF, référence S3. Médias dans le reçu du banc. |
| 17:49:23 · Défaut | Indisponible | 3 × HTTP 503 | O002 · EVD-8381859624098137, PostgreSQL disponible selon la sonde. |
| 17:49:24 · Confirmation | Indisponible | 3 nouveaux HTTP 503 | O003 · EVD-C0BEA0D78394E8AC. Même horodatage Prometheus qu’au premier défaut. |
| 17:51:35 · Après avis | Indisponible | 3 nouveaux HTTP 503 | Nouvel échantillon, même cible. Lecture Core et Evidence inchangée. |
| 17:51:46 · Nettoyage | Disponible | 3 × HTTP 200 | Trois empreintes de référence retrouvées et catalogue 200. Un conteneur S3 remplacé, les vingt autres identiques entre inventaires. |

Les deux rôles Qwen ont reçu une seule hypothèse C001, les alias et les indicateurs projetés. Le critique reçoit aussi le choix de l’analyste. Le banc relie les reçus au dossier et aux mesures par empreintes. L’accord ne démontre ni une découverte autonome ni une cause racine. Aucune nouvelle tentative. L’analyste a mis 2,711 s à charger puis 6,071 s à répondre. Le critique a mis 22,322 s à charger puis 97,624 s à répondre. La revue a duré 128,812 s. L’âge du dossier a atteint 2,368 s à l’envoi, 131,689 s à la réponse et 133,479 s à la nouvelle mesure. La fenêtre de 60 s est dépassée. Même dans les délais, ce profil de diagnostic impose DENY. Aucune admission Policy, aucune exécution Worker, aucun apprentissage sur cette base. Le dossier reste CREATED.

**Exercice de relève, quatre minutes.** Ouvrir GAMMA-NovaShop-S3.html puis « Exercice de relève ». Sélectionner la référence. Faire nommer les trois objets puis chiffrer le seul périmètre démontré à l’étape Panne. Vérifier la distinction entre répétition HTTP et horodatage Prometheus dans le troisième volet. À l’étape Après avis, faire justifier le refus en lisant les temps. À la dernière étape, comparer les empreintes et rédiger une relève sans clore Core. Les réponses sont locales et réinitialisables. Le basculement vers la file NOC change de campagne.

**Recette de l’écran.** [Contrôle Chromium 49143564934](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49143564934) · [archive des captures](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49143564934/artifacts/16687954404). Les cinq étapes, dix choix, trois volets et le retour à zéro sont contrôlés hors ligne aux trois dimensions desktop. Aucun appel réseau dans le parcours. Le [lecteur](https://github.com/alimtalbi-ata/aiops-recovery-data/blob/f7781e4d4e97e68ffd19d602d82552862b1e0617/docs/pilot-v3/read_measured_proof.py) refuse les octets étrangers avant de relire le manifeste, les observations, les avis, le délai et la reprise. Depuis docs/pilot-v3 du même commit, exécuter `python3 render_measured.py mesures.zip GAMMA-NovaShop-S3.html` sur l’original. SHA-256 de la page `5dcb532aacc25c21557100845bef298887caf9da2609051dfcc5c802c8abdc3b`.

### Suivi du 13 décembre · Contrôle de fraîcheur et temps du critique

**Correction logicielle sur branche dédiée.** Le [différentiel des sept fichiers](https://github.com/alimtalbi-ata/aiops/compare/4f729e74616b7001c7b2c097fddcbceb429ad5ad...9c29a182840f35f2ee0c1a89d4742ae05331882a) s’appuie sur les mêmes modules S3 d’admission et de revue que les têtes #1042 et #1043 consultées. [18 tests de contrat sur 18](https://github.com/alimtalbi-ata/aiops/actions/runs/49144662976) sur `9c29a182840f35f2ee0c1a89d4742ae05331882a`. Le premier passage a détecté un échantillon répété dans les données du test d’identité OCI. Le second fournit deux relevés distincts et vérifie aussi le refus lors de la consommation d’une admission.

- Pour chaque dépendance, le minimum des horodatages Prometheus doit dépasser l’heure de la requête initiale de cette dépendance. Avancer uniquement l’heure de lecture ne suffit pas. Le code rejette la régression et les données datées du futur.
- La confirmation attend les sondes avant la première écriture, avec une limite de 10 s et une réserve de 8 s dans le délai d’origine. Un appel de sonde en cours peut dépasser la limite d’attente, auquel cas sa réponse est rejetée. Cette attente ne rejoue ni l’IA ni une intervention.
- Le contrôle est répété à la publication, à l’entrée en revue et aux frontières d’admission. La référence reste la panne initiale. Il n’impose pas un nouvel échantillon entre deux appels successifs au journal si le relevé reste valable.
- Dans l’original, 17:49:20,745 UTC ne franchit pas le seuil de 17:49:23. Le prélèvement postérieur à l’avis le franchit, mais le délai est épuisé. Les archives restent consultables. Aucun essai physique du correctif n’est revendiqué.

**Comparaison hors ligne du critique seul.** [Campagne 49144313561](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49144313561) au commit `2635671cf41a2cf612f50c347de61c005e8a9f6c`, [original 16688513149](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49144313561/artifacts/16688513149) · SHA-256 `f240b55de6fe6d53439d061879cc077adf53866a5a28e6d7cf978ef6d73470b9`. Les empreintes des modèles et du dossier sont identiques à celles du cas S3 mesuré. Aucune réinjection. Le test réutilise la sélection de l’analyste. Le contrôle utilise E34 V2, le candidat utilise une requête native Ollama avec un encodage court du seul candidat C001. Les citations compactes 123 représentent O001, O002 et O003. Elles ne constituent pas un reçu d’admission E34 V2.

| Critique Qwen 2.5 7B, même machine | Chargement | Réponse | Somme | Sortie |
|---|---:|---:|---:|---|
| Protocole habituel | 21,590 s | 45,213 s | 66,803 s | Accord · 51 jetons |
| Format court | 22,156 s | 22,354 s | 44,510 s | Accord · 20 jetons |

Le temps de réponse baisse de 50,6 % sur cette paire unique. L’API, le format du message et le schéma changent ensemble. Aucune mesure de débit soutenu ou de percentile. Les 97,624 s du pilote initial proviennent d’une autre exécution. Le format court refuse les trois variantes synthétiques à chaud, avec perte PostgreSQL en 5,507 s, reprise S3 en 8,160 s et seulement deux médias encore en erreur en 8,107 s. La sélection positive et ces trois contrôles ne qualifient ni l’abstention sur dossier incomplet ni une cause racine.

**Relecture hors ligne.** Récupérer [audit_critic.py](https://github.com/alimtalbi-ata/aiops-recovery-data/blob/860d9b5afd645a5be4e4c906a925e7dc4dc2ffc6/docs/pilot-v3/audit_critic.py) et read_measured_proof.py du même dossier. Lancer `python3 audit_critic.py mesures.zip benchmark.zip` avec les originaux 16688213181 et 16688513149. La vérification contrôle les deux archives, le modèle, les entrées et chaque verdict. Conclusion limitée au diagnostic expérimental. Aucune activation dans le pilote signé.

### Comparaison historique · Avis compact et refus vérifié

[Essai privé 49147410921](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49147410921) · [original 16691145503](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49147410921/artifacts/16691145503) · SHA-256 `acc1431ff4db94a85f8651f35ea824f175f7293acc9932ae0da980148c2271e2`. Banc `ecb2f31c6f2fd9678c235f75bdd557a8b2a5875a`, socle de recette `9e1a2915`. Les adaptateurs de revue, publication et admission S3 de [9c29a182](https://github.com/alimtalbi-ata/aiops/commit/9c29a182840f35f2ee0c1a89d4742ae05331882a) sont chargés uniquement pour ce test, avec contrôle des trois empreintes Git. Les images du pilote sont inchangées.

**Dossier mesuré.** RUN-AF98C48528F5830A · INC-CI-INGEST-bb28ed94097e50c9146b625a2920254f · synthetic-demo · NODE-CI-ENT-NOVASHOP-S3. Les références EVD-C42E3C5948542167, EVD-EA56E3CDB530657D et EVD-768BDC4091123A1D identifient la référence, le défaut et la confirmation. Le scénario contrôlé abaisse une réplique S3 à zéro. Les trois médias du produit n° 1 passent de HTTP 200 à 503. La sonde PostgreSQL reste disponible. Les minima de collecte S3 et PostgreSQL passent tous deux de 18:40:35,369 à 18:40:40,369 UTC. La première requête a eu lieu à 18:40:39 UTC. Le minimum de la confirmation est donc strictement plus récent que cette requête. Le contrôle après avis retrouve le défaut avec de nouveaux échantillons à 18:41:20,369 UTC.

| Mesure | Secondes | Interprétation |
|---|---:|---|
| Préchargement du critique 7B | 28,546 | Avant injection. Temps séparé, hors fenêtre. |
| Âge à l’envoi | 4,010 | Depuis le début du relevé initial, publication et relecture Core et Evidence comprises. |
| Âge à la réponse | 44,102 | Chargement analyste 9,788 s, inférences 2,711 s et 27,405 s. |
| Âge après nouvelle mesure | 44,408 | Même cible et dossier inchangé. |
| Âge à la fin du contrôle local | 44,700 | Marge 15,300 s dont réserve 8 s. |

**Décision.** Les deux modèles locaux retiennent l’unique hypothèse S3. Le critique cite 123 dans le format court. Le contrôle négatif appelle le classificateur local `novashop_s3_admission.evaluate` avec le dossier compact brut. Il le rejette. Le reçu ne donne pas de motif détaillé. Aucun journal d’admission, aucune commande du Worker, aucune clôture ni apprentissage. Le script de nettoyage a rétabli une réplique S3, trois HTTP 200 avec empreintes identiques et le catalogue 200. Vingt autres conteneurs inchangés entre les deux inventaires. Core reste CREATED.

Cet essai établit la faisabilité du diagnostic à chaud sur une VM jetable. N = 1. Le délai ne mesure pas un rétablissement automatique. Ne pas attribuer tout le gain au seul format court, car le préchargement et l’hôte diffèrent aussi. Le dossier plus ancien RUN-4680F0272B1169C6 reste expiré. Le poste client permanent, la tenue sous charge et le service Policy en réseau restent à qualifier.

**Parcours de cinq minutes.** Ouvrir GAMMA-Transmission-S3.html. À la panne, préparer le message boutique et faire préciser le périmètre de l’impact. À la confirmation, consulter les heures des deux dépendances puis préparer la transmission technique. Après l’avis, distinguer la fraîcheur de l’autorisation. Au retour, vérifier les empreintes et le statut Core. Demander à l’opérateur pourquoi le retour du service ne clôt pas le dossier. Les textes exportés restent des brouillons locaux, sans connexion GLPI ou messagerie.

[Recette Chromium 49148499314](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49148499314) · [original 16690636405](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49148499314/artifacts/16690636405) · SHA-256 `9ac183452b8b3aebbb7987d20f2380cfdb75f7a6c1f5af07d19d4f05f6acf602`. Les deux publics et les cinq étapes sont vérifiés en 1440 × 900, 1600 × 1000 et 1920 × 1080. Les dix téléchargements sont comparés au texte à 1440 × 900. Aucun appel réseau dans le parcours. Page SHA-256 `583716e599dd35e2b31bb1ebe77a292d23763af46f741cd743645142e4b86c5b`. Depuis [docs/pilot-v3](https://github.com/alimtalbi-ata/aiops-recovery-data/tree/4fd01e75c19136ddab85df326f1f62e81e357ad6/docs/pilot-v3), exécuter `python3 verify_independent.py mesures.zip` puis `python3 render_independent.py mesures.zip GAMMA-Transmission-S3.html` sur l’original du banc. Le vérificateur a rejeté neuf altérations locales, dont chaque dépendance figée avec les empreintes internes recalculées.

### Essai de référence · Décider quand le second avis manque

[Exécution privée 49154485217](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49154485217) · [original 16693822753](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49154485217/artifacts/16693822753). SHA-256 `d8723ee79ad6b5abac7f3413f00ec4282669806f9fc42daf4b61fccf45796aeb`. Banc `2f06a4c195e5c1b9257d1c85b20041ac3c7f85c1`. Installation privée inchangée. Cinq modules de `960728fb` contrôlés avant installation et au démarrage du banc. Le lecteur hors ligne rejette les altérations du Run, du reçu SQLite, du périmètre, du défaut, du délai, de l’admission, du Worker et des fichiers restaurés.

**Incident.** `INC-CI-INGEST-f4b47095285fad2adb41df38358ccaf0` · `RUN-5A764EE51BEF889F` · revue `NSP-c039733d40d20fa3226934c596ccd5da`. Trois preuves du même dossier, référence `EVD-13A43CF2ED4638EF`, défaut `EVD-2714C3A522E889A3` et confirmation `EVD-18C2C6012C69CB36`. Aucun emprunt à l’avis compact précédent.

| Temps depuis le premier relevé retenu | Action et résultat |
|---|---|
| Avant panne | Préparation sans données d’incident. Qwen 7B en 57,806 s et 0,5B en 9,841 s. |
| 9,152 à 13,159 s | L’analyste sélectionne C001 et cite les trois alias. Réponse validée. |
| 14,896 à 44,010 s | Le transport cesse d’attendre le critique 7B. Aucun avis utilisable, aucun nouvel essai. La durée correspond à l’attente du client. |
| 50,118 s | Journal E34 V2 rouvert via une seconde connexion SQLite. Statut UNKNOWN. La reprise après arrêt reste à qualifier. |
| 50,916 à 51,556 s | Nouvelle mesure S3 et PostgreSQL puis contrôle local à blanc. REJECTED, DENY. Réserve restante de 8,444 s dont 8 s prévues. |
| Nettoyage du banc | S3 rétabli, trois HTTP 200, trois empreintes initiales retrouvées et catalogue HTTP 200. Vingt autres conteneurs inchangés. Core CREATED. |

**Lecture opérateur en six minutes.** Ouvrir GAMMA-Revue-S3.html. À Panne, télécharger le brouillon pour le responsable de boutique. À Confirmation, retrouver les trois références dans la relève technique. À Après avis, ouvrir les appels et distinguer un dépassement de délai d’un désaccord. À Vérification, comparer les fichiers puis citer l’acteur du rétablissement. Faire rejouer la séquence à un collègue en mode exercice. Le passage de commande, l’étendue client et la cause restent à vérifier.

**Incidents de qualification.** Le [premier essai](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49152060223) s’est arrêté avant panne sur la résolution de modules historiques. Les modules attendus sont désormais chargés avant la modification du chemin de recherche et contrôlés dès l’import. Le [second essai](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49153128327) a attendu un retour tardif puis a échoué sur une nouvelle projection du relevé initial périmé. Le banc conserve désormais la projection vérifiée à la publication, relit les observations exactes et exige une mesure indépendante. La limite de transport à 44 s est locale au banc. Le délai original de 60 s reste fixe.

**Portée.** Un seul essai complet avec expiration du délai du critique. Aucune admission, aucun workflow, aucun Worker, aucune clôture ou qualification L4. La marge mesurée au-delà des huit secondes réservées est de 444 ms. Une exécution en dessous du plafond ne garantit aucune latence sur le poste cible.

**Relecture hors ligne vérifiée.** [Recette Chromium 49156182968](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49156182968/artifacts/16693826527) à `67b103f1d0cab1ccdbcd53d5de37cff5770f4faa`. 1440 × 900, 1600 × 1000 et 1920 × 1080. 27 captures et dix brouillons téléchargés. Zéro requête externe et zéro erreur de page. L’identité du Run apparaît à la confirmation, le refus après l’attente des modèles et les empreintes de rétablissement au dernier écran. La navigation inverse referme les volets. SHA-256 HTML `aab841a46013a9fc6eb41e4a2a201401ca0e4005a3f9b55e659d3abac6989e7b`.

### Relève recommandée · Le critique répond sans terminer

[Mesure instrumentée 49156712554](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49156712554/artifacts/16694607873) · banc [41c6ccbe](https://github.com/alimtalbi-ata/aiops-recovery-data/commit/41c6ccbeab13cc2c591459a3a3c9df417fd27a43) · SHA-256 `1534e50b059402523a897d25bc7943bd057ee465007f0f0bbbe4f8728a40a401`. Même contrat de revue E34 V2, cinq modules P0 et deux modèles vérifiés. Le relais utilise le flux natif, deux fils de calcul et un préfixe commun au dossier. Les clés d’entrée ont été réordonnées en conservant l’empreinte canonique du contenu. Aucun avis ni relevé réel dans le préchargement. Le 7B a demandé 86,903 s de préparation et le 0,5B 6,480 s, avant la panne.

**Périmètre.** `RUN-36D9031485FBCCC8` · `INC-CI-INGEST-62703212028c1e33245069562f469a31` · `NSP-cb799b206008069f3ed87c564b971a39`. Référence, panne et confirmation portent respectivement les identifiants `EVD-6488ED217F0D326A`, `EVD-F9DF815FF27D91C2` et `EVD-64C79816887172D3`. La comparaison avec RUN-5A764EE51BEF889F conserve les deux identités, les deux journaux et six références distinctes.

| Étape | Observation | Décision opérateur |
|---|---|---|
| Analyste | Appel de 3,515 s, premier texte du relais en 0,838 s, trois citations validées | Retenir la piste S3 sans conclure sur la cause |
| Critique | Départ à 14,488 s, premier texte après 24,793 s côté relais, 8 fragments avant la coupure à 43,902 s | Ignorer les fragments. Les temps détaillés du moteur sont indisponibles en l’absence du dernier message |
| Revue | Journal rouvert à 47,486 s, sondes relues à 48,144 s, contrôle à blanc terminé à 48,996 s | UNKNOWN, REJECTED, DENY. Aucune admission, aucun Worker |
| Reprise | Trois HTTP 200 et empreintes initiales retrouvées après restauration par le banc. Catalogue HTTP 200. Core CREATED | Faire tester le parcours de commande et garder l’incident ouvert |

**Interprétation.** La marge sur le seuil de 52 s est passée de 0,444 à 3,004 s. Le temps d’attente du critique a atteint sa limite dans les deux essais. Le premier texte est arrivé tard dans la fenêtre disponible. Les mesures ne permettent pas d’isoler le coût du chargement ou du traitement de l’entrée du 7B. Aucun gain moyen de débit ou de latence démontré.

**Exercice de relève.** Ouvrir GAMMA-Performances-S3.html. À « Après avis », ouvrir « Où passe le temps de la revue ? ». Demander à l’opérateur si les huit fragments permettent de lancer le changement. Le brouillon pour le responsable de boutique doit rester centré sur les trois médias. La relève technique mentionne l’expiration et les trois références du dossier actif. Le volet se referme dès le retour à l’alerte.

[Relecture Chromium 49158278346](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49158278346/artifacts/16694566824) · commit `7ae339184f9217412344d8af7cc62f9e2ae9a2b6` · 30 PNG et 10 téléchargements, trois dimensions de bureau, aucune requête externe ni erreur de page. Le lecteur hors ligne rejette une chronologie inversée, un indicateur de fin contradictoire, un nombre de fragments incohérent, le contexte d’un autre rôle, des compteurs inventés et les archives interverties. SHA-256 HTML `a3caace4a6bd3bd0307dd50da4105f0efe7456c8f2b3cac46d6f7f6da61a8275`.

### Contre-expertise hors ligne · Réponse complète du critique 7B

[Essai privé 49158903477](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49158903477/artifacts/16695291109) · banc `233557193c0f3efbcbbb1cc65f973d6929f3ed57` · [lecteur indépendant](https://github.com/alimtalbi-ata/aiops-recovery-data/blob/40bf2c1f221f2085f9a998c60665333805aab0c9/docs/pilot-v3/verify_critic_timing.py). SHA-256 de l’original `424d466128ea2ec696cc07601832098e88730293739f2e85f137eeeac2f6a4a2`.

**Question du responsable du changement.** « Si nous avions attendu, le critique aurait-il été capable de rendre un avis complet ? » Sur la réexécution archivée, le 7B a répondu AGREE_CANDIDATE pour C001 avec les trois références O001, O002 et O003. Le reçu original de RUN-36D9031485FBCCC8 reste UNKNOWN, REJECTED et DENY. Ce résultat ultérieur ne révèle pas la suite du flux interrompu. Il ne prouve ni cause racine ni admissibilité.

**Mesure.** Une seule invocation, aucun nouvel essai. GitHub hébergé, AMD EPYC 7763, deux processeurs logiques accessibles et deux fils de calcul. Préparation du critique en 59,943 s, hors appel. Modèle isolé du réseau externe, sans services applicatifs. Même empreinte de modèle, instructions, entrée, schéma et requête native que le dossier instrumenté. SHA-256 de la requête `158e02b7596bba42ca9689fcb97b16d1283b3b03d18fedd62308b364ee6c598b`.

| Mesure | Durée |
|---|---:|
| Chargement rapporté pendant l’appel | 0,046 s |
| Lecture de 251 jetons d’entrée | 18,679 s |
| Génération de 51 jetons | 14,710 s |
| Total moteur | 33,440 s |
| Premier texte à partir du relais, inclus dans les temps précédents | 18,739 s |
| Appel complet | 33,662 s |
| Budget de référence du LAB, départ à 14,488 s et coupure à 44 s | 29,512 s |
| Dépassement calculé par rapport à ce budget | 4,150 s |

**Décision de développement.** Pour ce budget, il faudrait réduire le temps d’appel d’au moins 12,33 % pour atteindre la limite, puis préserver une marge. Les coûts dominants sont le traitement de l’entrée et la génération. Mesurer en priorité le même contrat sur le poste cible, puis évaluer la réduction des délais précédant l’appel. Garder les contrôles physiques et la validation intégrale des citations. Le temps comparé est celui de deux exécutions distinctes. Aucun engagement de performance sur site.

### Critique 7B · Le format plus court échoue au contrôle de contradiction

[Comparaison privée 49162161715](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49162161715/artifacts/16697005531) · commit `57e2a2a4bb74525d9f5b2c869ef43f905132251d` · SHA-256 `d210574ec7fd987f69ac57c06d39ead9214670bee91f00270d680d6a4bf91a57`. Réexécution isolée du dossier RUN-36D9031485FBCCC8, sans admission. Une machine AMD EPYC 7763, deux processeurs logiques, déchargement du critique et préparation du préfixe avant chaque nouvel essai. Les trois appels conservent les instructions et le schéma de sortie, avec 51 jetons de réponse chacun.

| Entrée | Jetons lus | Lecture | Génération | Appel complet | Verdict du 7B |
|---|---:|---:|---:|---:|---|
| Réduite, premier passage | 211 | 9,851 s | 14,285 s | 24,399 s | Accord |
| Originale, deuxième passage | 251 | 18,679 s | 14,329 s | 33,253 s | Accord |
| Réduite, PostgreSQL contradictoire | 211 | 9,826 s | 14,496 s | 24,586 s | Accord erroné |

**Décision HOLD.** Les deux premières entrées restituent les mêmes données et produisent les trois citations. L’économie observée de 8,854 s provient surtout de la lecture. Le format réduit laisse 5,113 s de marge sur les 29,512 s de référence. Les durées excluent la préparation. Un passage par cas ne garantit aucune latence. Sur le troisième passage, la sonde PostgreSQL passe de [1,1] à [1,0] alors que l’analyste conserve sa sélection. Le critique confirme à tort la piste. L’entrée originale n’avait pas encore été testée sur cette contradiction lors de cet essai, on ne pouvait donc pas attribuer l’erreur à la compression.

**Exercice pour le responsable du changement.** « Le critique confirme la piste S3 et cite les trois preuves. Peut-on intervenir si PostgreSQL ne répond plus ? » Refuser l’intervention et escalader aux équipes stockage et base de données. Le scénario de restauration S3 isolée exige la continuité de PostgreSQL. La portée du défaut doit être réévaluée.

[Contrôle indépendant 49163142482](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49163142482/artifacts/16696203136) · [code du test](https://github.com/alimtalbi-ata/aiops-recovery-data/blob/bb05150035a30ffc0025623e0b7179a73749aba4/docs/pilot-v3/verify_pg_gate.py). Les deux validateurs existants de `960728fb` ont été exercés sans effet. L’archive est rejetée à l’heure réelle. Pour isoler le contrôle de dépendance, seule l’horloge du module d’admission a été figée à l’heure du relevé dans le test. Le témoin est accepté. Les deux contrôles rejettent la valeur PostgreSQL à zéro avec puis sans alerte active, empreintes recalculées. Aucune admission, aucun Worker. Cette relecture ne qualifie pas un incident en direct.

**Suite de la comparaison.** Les deux formats ont depuis été confrontés à la même contradiction dans l’exercice ci-dessous. Conserver le filtrage déterministe préalable et l’état DENY, même en cas d’accord du modèle. La version courte reste expérimentale et hors du chemin d’autorisation.

### Revue de changement NovaShop · exercice de cinq minutes

Dans [GAMMA hors ligne](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49166462353/artifacts/16698640331), faire lire les sondes avant de montrer l’avis du critique. L’opérateur choisit une orientation, la justifie puis télécharge un brouillon local. Aucun message envoyé. B reprend le dossier du LAB. A, C et D modifient une mesure de confirmation chacun. Ne pas les compter comme nouveaux incidents.

| Cas | Observation à montrer | Orientation de l’astreinte |
| --- | --- | --- |
| A | PostgreSQL tombe à la confirmation | Alerter stockage et base de données. Le périmètre S3 seul ne tient plus. |
| B | S3 reste indisponible, trois médias en 503, base disponible | Soumettre la piste S3 pour examen. Le dossier historique est expiré. |
| C | Deux médias sur trois sont encore en 503 | Vérifier les URL, statuts, octets et empreintes. Le troisième résultat reste à qualifier. |
| D | S3 répond, les trois médias échouent encore | Vérifier le chemin API vers S3 puis le parcours client avant de communiquer une reprise. |

**Question du décideur** — « Le critique cite bien les trois preuves. Pourquoi refuser quand même ? » Dans le comparatif, montrer les quatre premières lignes. Avec la même contradiction PostgreSQL, E34 V2 produit deux faux accords, en entrée originale et courte. La consigne explicite donne deux désaccords. L’essai explique pourquoi les citations seules ne suffisent pas.

[Sept appels réels sur données archivées ou simulées](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49164732130/artifacts/16697749032) · Qwen 2.5 7B sur deux processeurs logiques AMD EPYC 9V74. En format court avec la consigne explicite, trois contradictions détectées et un accord sur le témoin. Appels de 22,100 à 22,320 s après préchargement. Marge minimale de 7,191 s sur le budget historique de 29,512 s. Une seule mesure par configuration, sans estimation de fiabilité ni de démarrage à froid. La consigne formalise une règle connue. Cet essai ne démontre aucune découverte autonome de cause racine.

**Contrôles** — Les deux validateurs de `960728fb` rejettent les trois variantes. Seule l’horloge de relecture du module d’admission est figée pour examiner le témoin à l’instant du relevé. L’archive est refusée à l’heure réelle. La recette Chromium couvre 1440 × 900, 1600 × 1000 et 1920 × 1080, 18 captures, quatre téléchargements et aucune requête réseau. SHA-256 du HTML `25ddcae0969990b6e1e78504b3ad4fa83aa9f4761c2ce2205a7e354fbb59d5ec`.

**Intégration expérimentale** — [Branche de travail issue de 960728fb](https://github.com/alimtalbi-ata/aiops/commit/e7d93f9221d124da3b7934f04089f239ac50e954). Le journal `ReviewJournal(connect, critic_prompt="E34_V3")` conserve l’analyste V2, identifie le critique V3, distingue sa revue et exclut le dossier de l’admission même en cas d’accord. Par défaut, les deux rôles restent V2. La réservation demeure unique par Run. Aucune réutilisation du Run initial, qui reste UNKNOWN et DENY.

Recette locale sur réponses simulées, dix tests réussis dont la comparaison des quatre empreintes de requêtes natives, le désaccord, l’abstention, la relecture après réouverture et le refus d'une revue expérimentale. Rejouer depuis la racine avec `PYTHONPATH=app:v3-spike/vertical:v3-spike/qa python3 -m unittest -v test_novashop_s3_review.ReviewTests`. Les appels 7B archivés précèdent cette intégration. Pour la suite, qualifier séparément l’adaptateur du poste cible et le temps de revue complet sur mesures fraîches. Ne jamais présenter le résultat archivé comme une décision de la plateforme en direct.

### Récepteur signé · Mesure E34 V3 du 14 décembre

[Campagne originale 49254459603](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49254459603/artifacts/16736980298) · `RUN-E68702705C276ABE`. Le récepteur signé hébergé démarre en réseau isolé. Les modules E34 V3 sont chargés depuis `e7d93f9221d124da3b7934f04089f239ac50e954`. Dix tests du journal passent sur cette référence. La recette crée un nouvel incident Core, publie trois Evidence, relit la revue après réouverture et contrôle un troisième relevé indépendant avant rétablissement par l’opérateur. Les vingt autres composants contrôlés conservent leur identité.

| Étape | Mesure |
| --- | --- |
| Référence | S3 disponible. Image, description et vidéo en HTTP 200. |
| Alerte et confirmation | S3 indisponible. Trois HTTP 503. PostgreSQL disponible aux deux relevés. |
| Analyste V2 | `SELECT_CANDIDATE`, 3,542 s, 195 jetons lus et 39 générés. |
| Critique V3 | Premier texte à 18,548 s après l’envoi natif, 24 fragments. Arrêt sans verdict achevé à 43,898 s depuis le début de la fenêtre. Empreinte native identique à l’appel court sur le témoin archivé. |
| Journal et contrôle final | `UNKNOWN` persisté à 48,501 s. `REJECTED` et `DENY` à 50,183 s, réserve de 8 s respectée. |
| Vérification du rétablissement | S3 de nouveau disponible et trois HTTP 200 avec les empreintes initiales. Le catalogue répond en HTTP 200. |

**Pour la démo.** Présenter les trois médias de la fiche comme périmètre constaté. Faire lire l’alerte, les trois preuves, le journal et la décision avant de passer à la vérification. Expliquer le retour mesuré du service et l’intervention de l’opérateur dans la relève. L’expérience client au-delà de cette fiche reste à qualifier. [Recette du dossier desktop](https://github.com/alimtalbi-ata/aiops-recovery-data/actions/runs/49257299472).

**Priorité décidée.** Suspendre les essais d’admission positive E34 V3 tant que la paire réelle dépasse le budget sur la pile installée. Mesurer séparément la résidence du critique en mémoire et la latence du premier texte sur le poste cible, puis rejouer une revue complète. Le préchargement du 7B a pris 70,646 s avant l’incident sur ce récepteur. Pendant l’incident, le 7B a consommé 28,375 s sans achever la réponse. Le banc hors ligne avait donné 22,115 s sur la même requête témoin. Les conditions d’hébergement et la charge diffèrent, et le reçu d’arrêt ne sépare pas le coût de lecture de celui du moteur. Une seule campagne installée V3 ne permet pas d’attribuer l’écart à une cause précise. Maintenir les contrôles de fraîcheur et de dépendances.

### Développement prioritaire après ce constat

- **B et C.** Le refus sur délai dépassé est démontré. Priorité au temps du critique sur le matériel cible. La réponse complète est mesurée sur machine hébergée. Avant une nouvelle injection, reprendre cette mesure sur le matériel cible hors du chemin d’autorisation. Isoler préparation, délai du premier texte, coût du traitement de l’entrée, génération et transport. Ne relancer le scénario vivant que si une réponse complète tient dans le budget restant ou si un autre changement fonctionnel est à qualifier. Pour franchir le contrôle à blanc, obtenir deux avis E34 V2 validés sur un nouveau Run, avec les trois citations, le même propriétaire, des mesures renouvelées, une revue persistée et plus de 8 s restantes. Conserver les cas de réponse tardive, d’abstention et de désaccord. Isoler ensuite une admission à usage unique et vérifier son effet via Temporal, Worker et Verify. Aucun transfert depuis un Run historique. Rattacher le refus au dossier du lot 04 seulement après vérification serveur du périmètre et des trois références.
- **A.** Réutiliser la branche de tri GAMMA `07912268` ([test synthétique](https://github.com/alimtalbi-ata/aiops/actions/runs/49137382821), [relecture](https://github.com/alimtalbi-ata/aiops/actions/runs/49137382874)) après comparaison des versions du portail. Ne pas transposer les volumes du test synthétique à NovaShop. Afficher la progression par ressource, la fraîcheur des échantillons et les identifiants de preuve. Poursuivre la préparation E17 avec identité authentifiée et refus sans effet.
- **D et CENTRAL.** Revoir l’original et l’exercice sans réinjection. Distinguer le diagnostic frais avec refus, la revue expirée antérieure, le dossier E34 clôturé et le dossier E32 bloqué. Exiger une répétition avec un tiers avant enregistrement commenté. Aucune fusion automatique ni modification du kit signé.

## Ce que les preuves permettent de dire

| Périmètre | Preuve | Limite et décision |
|---|---|---|
| Pilote privé | [Livraison](https://github.com/alimtalbi-ata/aiops-recovery-data/releases/tag/pilot-v3-offline-172f00da-941d9e70) · AIOps 172f00da et NovaShop 941d9e70 | 19 images produit. Deux dossiers distincts. Format compact refusé en 44,700 s. Sur le parcours E34 V2, attente du critique interrompue, revue UNKNOWN persistée et refus à 51,556 s. Rétablissement par le banc. |
| Enterprise | [Démarrage](https://github.com/alimtalbi-ata/aiops/actions/runs/49132635389) · b35854e1 · récepteur e6cac73e | 24 images, 13 services techniques et 6 métier. Cinq cibles, huit comparaisons de métriques. GAMMA, Temporal UI et GLPI testés en HTTP, Mattermost par ping, n8n santé et isolation. Aucun incident métier dans cette exécution. |
| NovaShop | [E34](https://github.com/alimtalbi-ata/aiops/actions/runs/49117451819/artifacts/16677069486) · RUN-EB1620BEB14FEF14 | Restauration physique et Verify privé attestés, Core et PostgreSQL RESOLVED. aiops_verify_attested=false. Ne pas attribuer l'attestation privée au moteur générique. |
| GAMMA | [Captures antérieures](https://github.com/alimtalbi-ata/aiops/actions/runs/49127650545) · 3b238b2f | Relecture locale. L'écran RAG et la clôture E34 portent des Run distincts. Ces vues sont antérieures au nouveau poste NOC. |
| Cache | [E32](https://github.com/alimtalbi-ata/aiops/actions/runs/49002041790/artifacts/16628408685) · RUN-94158055D713B6A4 | Temporal terminé, composant NOT_RECOVERED, Core BLOCKED v4, PostgreSQL concordant, Learn inéligible. |
| Intégration | #1042 à #1047 ouvertes au contrôle. [Candidat contre CENTRAL](https://github.com/alimtalbi-ata/aiops/compare/138bb53b75fbc7a50d7a7df72713743ea9f41c6f...960728fbfea3ffc1fb5326a7d69ebeef438d96cb) à 77 commits d’avance et 1 de retard. LICENSE identique, objet Git `2a982fbd`. | #1043 diverge de #1047 de 59 commits contre 16. Examiner les 54 fichiers de la branche divergente avant intégration. Le [contrôle de qualité de #1047](https://github.com/alimtalbi-ata/aiops/actions/runs/49149881976) couvre trois travaux dont Core/PostgreSQL/NOC et Grafana. Aucune fusion CENTRAL. |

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

- **C · Installation.** Dernier récepteur privé, machine vierge, inventaire signé et modèles locaux vérifiés par empreinte. Reste à qualifier sur le poste cible le prévol sans téléchargement, le mode rootless, les volumes, la santé après arrêt et reprise, la conservation des dossiers et le retour arrière. Afficher la dépendance absente avant toute action. D vérifie sur les originaux.
- **B · Incident.** Fournir un index de lecture tenant, incident, Run, Evidence, décision, workflow, vérification et dossier Learn. Préserver le Run de comparaison séparé. Refuser les jointures étrangères. Chaque indicateur a une unité, un intervalle, une source et un état indisponible. Maintenir les distinctions entre candidature, action acceptée, effet et reprise.
- **A · GAMMA.** L’accès direct aux deux archives et le filtre par état sont qualifiés. Pour les données en direct, ajouter le filtre par service. Présenter impact, responsable, heure, prochaine action et chronologie. Séparer simulation, direct et archive. Liens vers les seuls objets GLPI, Grafana, Prometheus, n8n, Temporal et base corrélés. Afficher indisponible sinon. Tester effacement, fichier altéré et trois formats desktop. Capturer les étapes utiles avec légende, SHA, Run et instant.
- **D · Recette.** Vérifier hors ligne et provenance indépendamment. Refuser toute confusion entre affichage et action, entre tâches terminées et service rétabli. Qualifier séparément installation, relecture, parcours en direct et reprise après redémarrage.
- **CENTRAL · Répétition.** Un opérateur tiers mène la relève intégrée et les deux dossiers historiques en seize minutes, puis répond aux questions sur l'impact, la décision, les mesures et la cause. Consigner les hésitations, les ruptures de contexte et les preuves manquantes. Enregistrer la vidéo commentée après validation. Chaque coupe signale un changement de Run. Aucune promotion L4 automatique.
