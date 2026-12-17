# GAMMA sur OCI Enterprise · Cahier de recette du 17 décembre 2026

**HOLD L4.** Les contrôles ci-dessous portent sur plusieurs versions. La présence d’un fichier identique ne transfère aucun verdict fonctionnel. La branche de regroupement sert à la qualification. Aucune fusion, aucune autorisation de production.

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
| T8 · Traçabilité | [Dix archives d’origine](pins.json) et [cinq fichiers livrés](files.json). Rejouer python3 -O audit.py DOSSIER_DES_ZIP pins.json avec les archives nommées par ID. Toute altération doit échouer. |

Les tests source T3, T5 et T7 ci-dessus portent sur 1e9a318f635e788bb36fed542513b0c55b384443. Son workflow global est en échec sur [Capacity](https://github.com/alimtalbi-ata/aiops/actions/runs/49944649512/job/153941200239), code CLI_CAPACITY_RESUME. La reprise et l’acceptation inattendue d’un rejeu sont distinguées sur [le candidat C](https://github.com/alimtalbi-ata/aiops/actions/runs/49946144544/job/153946239611). Le diagnostic ne confère aucune nouvelle tentative.

## E17 · Cible HTTP synthétique, Worker et Temporal réels

| Run | Avant | Incident | Après | Verify |
|---|---:|---:|---:|---|
| RUN-8053D2EE092C506D | 10,711 ms | 120,794 ms | 10,613 ms | RECOVERED |
| RUN-7C5A43179544E690 | 10,616 ms | 120,770 ms | 120,859 ms | NOT_RECOVERED |

Une activité et onze événements Temporal par essai. Huit captures E17 vérifiées. Une paire inversée et une réponse tardive sont rejetées. Ces deux essais contrôlés ne permettent pas d’estimer un taux de réussite en production ni un MTTR client.

## Intégration à vérifier

Le parent commun 1e9a318f contient les adaptations des PR #1052 et #1056. Le récepteur et C y ajoutent respectivement six et quatre chemins disjoints. Le candidat commun en reprend les fichiers au SHA près. La comparaison avec CENTRAL 138bb53b recense 698 chemins différents sur le récepteur avant regroupement. Ne pas importer ce delta en bloc. Priorité à une recette autonome et à la restauration sur le même SHA, puis à la revue indépendante D avant toute fusion par C.
