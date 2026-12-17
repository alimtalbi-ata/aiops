# GAMMA sur OCI Enterprise · Cahier de recette du 17 décembre 2026

**HOLD L4.** Les contrôles ci-dessous portent sur plusieurs versions. La présence d’un fichier identique ne transfère aucun verdict fonctionnel. La branche de regroupement sert à la qualification. Aucune fusion, aucune autorisation de production.

## Contre-recette D · Mesures Capacity du 17 décembre 2026 à 08 h 42, heure de Paris

**HOLD L4.** Les trois versions ci-dessous restent distinctes. Les résultats des sections précédentes dans le temps sont conservés à titre historique.

| Étapes | Périmètre vérifié |
|---|---|
| T1–T2 | Le [récepteur 4eebac4902c82f55daf48148df9f13d1cffe03ad](https://github.com/alimtalbi-ata/aiops/actions/runs/49995699918) a restauré 24 images, redémarré 13 services techniques et lancé six services métier. La campagne Capacity utilise un autre runtime. |
| T3–T4 | [Kit source e475fc892872de4e60e8d562b92b090ccef23756](https://github.com/alimtalbi-ata/aiops/actions/runs/49999604902/artifacts/17092180376). Neuf épisodes de détection, 18 appels réels, 8 137 jetons. Incidents provoqués en LAB. Les premières fenêtres ne sont pas indépendantes. |
| T5–T6 | Trois historiques Worker liés, trois récupérations, trois refus Policy avec escalade et trois récidives consultatives. L’identité du Worker et la causalité restent non attestées. Le [bureau 40aec87b13768ad7603a101520421bb7c13df0fa](https://github.com/alimtalbi-ata/aiops/actions/runs/50001258514/artifacts/17091237052) emploie des réponses synthétiques à 12 s. Les contrôles D portent sur les paires réelles de relevés du LAB. |
| T7 | Relecture des trois cas Learn après redémarrage du kit source. Sur le récepteur, RUN-E5977BC66E15B395 a quatre preuves, 20 tables et 110 lignes cumulées dans le reçu de restauration PostgreSQL. La restauration de Temporal et du collecteur reste ouverte. |
| T8 | [Trois archives d’origine](capacity-kpi-pins.json). Le HTML et le CSS de la vue Capacity diffèrent de la surcouche OCI vérifiée. Le refus de correspondance est attendu. Le rapprochement de la barre latérale sur 4eebac4 demeure valide pour cette version. |

### Défaut → relevé après action

| Famille | Run | Délai brut | Affichage corrigé |
|---|---|---:|---:|
| Charge CPU | RUN-0B922F0EB963623E | 44,626457 s | 44,63 s |
| Quota disque | RUN-4C94A0905A7D30F2 | 122,615019 s | 122,62 s |
| Pool SQL simulé | RUN-42D1A6B6E0B3C7A4 | 82,523195 s | 82,52 s |

Médiane sur ces trois récupérations de 82,523195 s. Ces durées ne mesurent pas une indisponibilité client. Sur le disque, la conversion préalable en millisecondes et l’arrondi flottant produisaient 122,61 s. Le correctif conserve les microsecondes et arrondit une seule fois au centième le plus proche, vers le haut à égalité.

Depuis ce répertoire, exécuter `python3 audit_capacity_kpi.py originals` puis `node check_capacity_display.cjs`. La recette vérifie les 12 altérations du parcours, 42 de la décision et 36 de la mémoire, puis trois durées, cinq limites et quatre refus. L’option `--require-installed` refuse les empreintes différentes. Cet audit relit les reçus sans réexécuter le runtime. Le correctif d’affichage doit encore être installé par C et revu indépendamment sur le candidat de livraison avant toute fusion.

## État du 17 décembre 2026 après la restauration et la nouvelle barre GAMMA

**HOLD sur 253c8e645f53e0121ffcd89995fd314165b09f86.** Ce candidat descend de B puis de C. Le contenu HTML et CSS de la surcouche C diffère du contenu testé sur A. La filiation Git ne prouve pas l’installation de la nouvelle interface. Les résultats précédents restent historiques.

| Étapes | Preuve et portée |
|---|---|
| T1–T2 | [Récepteur C](https://github.com/alimtalbi-ata/aiops/actions/runs/49989542563/job/154089584208) sur 965ba916f9b24b7e6d45d217423e41f3d7aed0c9. 24 images, 13 services techniques redémarrés et 6 métiers. L’installation client complète et le refus d’un moteur privilégié restent à qualifier. |
| T3–T4 | [B](https://github.com/alimtalbi-ata/aiops/actions/runs/49990474027/artifacts/17086302492) sur 727bef1c9cfab5bb93179e304a785ddc35ce3f34. Neuf dossiers et 42 mutations rejetées selon le rapport, sur traces Capacity 5d8e23fc. Aucune nouvelle inférence. |
| T5–T6 | [A](https://github.com/alimtalbi-ata/aiops/actions/runs/49992500579/artifacts/17087842621) sur le candidat. 24 captures du parcours synthétique à quatre résolutions, 36 captures de commandes et cinq autres vues modélisées. Le récepteur C a quatre captures distinctes. Sur ce parcours installé, seul le POST de création LAB est constaté, sans action Worker. |
| T7 | [Restauration C](https://github.com/alimtalbi-ata/aiops/actions/runs/49989542563/artifacts/17087745606). RUN-C3AF0FF46852EDE6 et quatre preuves. Le reçu indique un clone PostgreSQL sans réseau, la source inchangée et le refus d’écrasement. 47 031 octets de sauvegarde déclarés, 20 tables, 110 lignes cumulées. D relit les reçus sans disposer du dump ni restaurer de nouveau la base. Temporal et collecteur non restaurés. |
| T8 | [Six archives épinglées](journey-pins.json). Huit mutations du reçu rejetées et refus du rapprochement des interfaces. Le succès de la CI de contrôle atteste le refus attendu. Aucune validation D de livraison. |

Depuis ce dossier, lancer `python3 -O audit_journey.py DOSSIER_DES_ZIP` avec les archives nommées par ID. L’option `--require-installed` doit refuser ce jeu historique. Le prochain essai doit installer les nouveaux fichiers dans le récepteur isolé, rejouer la sélection et son invalidation, puis vérifier les mesures, l’historique Temporal, la relecture Learn et la reprise sur un SHA commun. Conserver les preuves d’origine pour comparaison.

## Ce que l’opérateur peut vérifier

1. Sur le récepteur éphémère, les archives Learn s’ouvrent sans création de Run. Un identifiant inconnu efface les preuves affichées.
2. « Créer un exemple LAB » publie un incident synthétique. Actualiser le catalogue, filtrer, effacer le filtre et ouvrir la ligne du Run. Le contexte est invalidé au changement de sélection.
3. Le dossier retrouve quatre preuves du même Run. Les cinq étapes donnent accès aux contrôles existants. La navigation seule ne soumet aucune demande Worker.
4. Le seul POST constaté sur cette séquence concerne /api/v1/ingest/create. Les archives restent historiques. Aucune inférence ni récupération autonome ne doit être déduite des cartes.

## Campagnes et preuves

| Cible | Résultat et limites |
|---|---|
| T1/T2 · [Récepteur OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/49945157414/job/153942911104) · dedf81155493e7198d0fa606a1e692f3c8b98cba | Package [49129015851](https://github.com/alimtalbi-ata/aiops/actions/runs/49129015851), source b35854e1bca2193b76a65e4ad06cbcb92ab09750. Signature et SBOM vérifiés, 24 images restaurées, 13 services techniques redémarrés, 6 métiers démarrés. Moteur rootless hébergé. Installation client vierge, refus rootful et restauration globale à qualifier. |
| T3 · [Services](https://github.com/alimtalbi-ata/aiops/actions/runs/49944649512/job/153941200802) | 46 nœuds, 78 relations, 26 types, 16 Runs, 64 preuves, 16 rejeux idempotents. Publication et relecture identiques. DNS sur boucle locale avec contrôleur de test, succès sur 5 requêtes 5/0/5 et contrôle négatif 5/0/0. Aucun appel IA ni Worker DNS. |
| T4 · Diagnostic | Ne pas attribuer une cause à partir de la seule topologie. Les anciennes archives Learn ne constituent pas une nouvelle campagne IA. |
| T5/T6 · [Chromium synthétique](https://github.com/alimtalbi-ata/aiops/actions/runs/49944649445/job/153941199596) | 17 tests réussis, 45 PNG dont 36 liés à huit manifestes. Le filtre reste replié à l’ouverture. Le contrôle des preuves s’appuie sur leur identifiant DOM, indépendamment de la langue. |
| T5/T6 · [Dossier OCI](https://github.com/alimtalbi-ata/aiops/actions/runs/49945157414/artifacts/17067378510) | RUN-65B7E62F1991B4BA, 4 captures réelles de Chromium, origine étrangère refusée. La [surcouche](https://github.com/alimtalbi-ata/aiops/actions/runs/49945157414/artifacts/17067078106) ajoute trois fichiers en lecture seule. La signature de l’image ne couvre pas cette extension. |
| T7 · [PostgreSQL et Temporal E17 du kit source](https://github.com/alimtalbi-ata/aiops/actions/runs/49944649512/job/153941200494) | Deux restaurations dans une base distincte. Après E17, 17 tables, 106 065 octets, schéma logique et données vérifiés, source inchangée. Compaction physique documentée de run_events.event_key. Restauration Temporal et autorité du collecteur non exécutées. |
| T8 · Traçabilité | [Quatorze archives d’origine](pins.json) et [cinq fichiers livrés](files.json). Rejouer python3 -O audit.py DOSSIER_DES_ZIP pins.json avec les archives nommées par ID. Toute altération doit échouer. |

Les tests source T3, T5 et T7 ci-dessus portent sur 1e9a318f635e788bb36fed542513b0c55b384443. Son workflow global est en échec sur [Capacity](https://github.com/alimtalbi-ata/aiops/actions/runs/49944649512/job/153941200239), code CLI_CAPACITY_RESUME. La reprise et l’acceptation inattendue d’un rejeu sont distinguées sur [le candidat C](https://github.com/alimtalbi-ata/aiops/actions/runs/49946144544/job/153946239611). Le diagnostic ne confère aucune nouvelle tentative.

## E17 · Cible HTTP synthétique, Worker et Temporal réels

| Run | Avant | Incident | Après | Verify |
|---|---:|---:|---:|---|
| RUN-8053D2EE092C506D | 10,711 ms | 120,794 ms | 10,613 ms | RECOVERED |
| RUN-7C5A43179544E690 | 10,616 ms | 120,770 ms | 120,859 ms | NOT_RECOVERED |

Une activité et onze événements Temporal par essai. Huit captures E17 vérifiées. Une paire inversée et une réponse tardive sont rejetées. Ces deux essais contrôlés ne permettent pas d’estimer un taux de réussite en production ni un MTTR client.

## Intégration à vérifier

Le parent commun 1e9a318f contient les adaptations des PR #1052 et #1056. Le récepteur et C y ajoutent respectivement six et quatre chemins disjoints. Le candidat commun en reprend les fichiers au SHA près. La comparaison avec CENTRAL 138bb53b recense 698 chemins différents sur le récepteur avant regroupement. Ne pas importer ce delta en bloc. Priorité à une recette autonome et à la restauration sur le même SHA, puis à la revue indépendante D avant toute fusion par C.

## Contre-recette D · Capacity et candidat commun

**HOLD sur 09c806df0074576367be98c2d1f84cf30b1acd70.** [Audit et 29 tests](https://github.com/alimtalbi-ata/aiops/actions/runs/49947277560) et [17 tests Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/49947277601) réussis. Les trois ZIP du navigateur contiennent 45 captures synthétiques, dont 36 liées à huit manifestes. Le candidat commun n'a pas exécuté la campagne Capacity ci-dessous.

### T3 à T7 · Kit source 5d8e23fca3c87b24f49d637112d7e3d49393f1fe

[Job C](https://github.com/alimtalbi-ata/aiops/actions/runs/49946144544/job/153946239611) · [Archive originale](https://github.com/alimtalbi-ata/aiops/actions/runs/49946144544/artifacts/17068311416). Services et inférences réels sur incidents provoqués en LAB. Les observations dépendent de la cible et ne mesurent pas la disponibilité d'un parc client.

| Famille et Run | Avant | Défaut | Après | Défaut → après |
|---|---|---|---|---:|
| CPU · RUN-D0B6D62E8881DE7E | charge inactive | active | inactive | 40,164 s |
| Disque · RUN-6A58AC407B16D29A | 65 536 octets libres | 4 096 | 65 536 | 99,833 s |
| Base · RUN-FDF53629924CD1BC | 0 connexion, requête OK | 3, requête KO | 0, requête OK | 68,849 s |

- T3/T4. Neuf épisodes de détection, premières fenêtres non indépendantes. Dix-huit appels validés, 8 137 jetons. Les revues de modèles sont séquentielles. Aucune causalité démontrée.
- T5/T6. Trois historiques Temporal liés, identité Worker non attestée. Trois récupérations, trois refus Policy HTTP 409 avec escalade et trois récurrences. Médiane sur les trois récupérations de 68,849197 s. GAMMA présente 15 vues et sept transitions vérifiées, avec 18 PNG.
- T7. Les rejeux d'activation et de reprise sont refusés. Neuf conteneurs conservés, neuf services sains après redémarrage. Trois cas Learn retrouvés par identifiant et empreinte sans nouvelle inférence ni soumission. Une réouverture ne qualifie pas une restauration de sauvegarde.
- T8. Depuis ce répertoire, exécuter `python3 check_capacity.py DOSSIER_DES_ZIP` après audit.py. Les 17 champs du rapport sont recalculés hors empreinte du ZIP intermédiaire CI, absent de la livraison. Le SHA-256 du ZIP publié est contrôlé séparément. Douze mutations existantes et six supplémentaires doivent échouer (rejeu, images, périmètre OCI, Learn, cible, retour à la référence).

La contre-recette D relit les preuves sans exécuter le runtime. Restent ouverts sur un SHA unique T1/T2 avec installation vierge et isolation, T3–T6 sur distribution OCI, T7 avec restauration des autorités et T8 avec nouvelle exécution indépendante et contrôles CENTRAL. Aucun transfert de validation vers CENTRAL.
