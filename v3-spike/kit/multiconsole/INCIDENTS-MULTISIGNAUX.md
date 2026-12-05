# Démo d'incident : corréler, décider, réparer si autorisé, vérifier

Un scénario de la démo doit partir d'une panne simulée du LAB et de signaux produits pendant son exécution. Le catalogue sert à choisir le cas, pas à fournir à l'IA sa réponse. Garder la vérité du simulateur hors du prompt. Rattacher la preuve au même Run, au même actif et à la même fenêtre. Un résultat Verify négatif prime sur le succès du workflow d'action.

## Premier incrément vérifié

[`lab_log_metric_ingress.py`](./lab_log_metric_ingress.py) lance une fixture HTTP jetable en boucle locale. Il relève les codes HTTP et des durées monotones, émet des logs simulés horodatés sur le même trajet et forme le lot `synthetic-demo`. Les valeurs ci-dessous sont celles de l'exécution, pas des seuils produit :

| Scénario | Signaux produits | Mesures du LAB | Ce qui n'a **pas** été exécuté |
| --- | --- | --- | --- |
| Dépendance indisponible | 7 : logs de connexion refusée et contrôle de route normal, plus métriques avant/panne/après | HTTP 200 → 503 → 200 ; médianes de cinq sondes : 4,718 → 46,105 → 4,600 ms | Le harnais a rétabli sa **propre** fixture. Ce n'est pas une action AIOPS ni un playbook exécuté. |
| Signaux en conflit | 5 : indication de dépendance indisponible et route en échec, plus métriques avant/panne | HTTP 200 → 503 ; 4,742 → 45,986 ms | Pas de remise en état ni de conclusion causale. |

Le [véritable adaptateur d'ingestion](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/vertical/ingestion_demo.py) a accepté les deux lots indépendamment : un dossier par lot, logs et métriques conservés avec leurs empreintes, doublon exact dédupliqué, médiane falsifiée rejetée. Il regroupe à ce stade par locataire/ressource ; ne pas lui attribuer une analyse temporelle ou causale multi-actifs. La corrélation seule retourne `RCA UNKNOWN / DENY`. Aucune IA, Policy runtime, Temporal, Ansible, exécution hôte ou nouveau Run Core appelé par ce test.

## Parcours à intégrer et à prouver

1. **Ingest → Twin/Evidence.** Ingestion des seules lignes `records`. Rendre visibles la fenêtre, la ressource et les liens de dépendance vérifiés. Ne pas injecter le nom du cas ou son attente dans les entrées de l'IA. Distinguer une métrique mesurée d'un log produit par un proxy.
2. **Analyst → Critic.** Proposer une ou plusieurs hypothèses avec les Evidence ID qui les soutiennent et les contredisent. L'analyste peut proposer « dépendance indisponible » ; il ne doit ni confondre une erreur HTTP avec la cause, ni conclure si le contrôle de route contredit son hypothèse. Si les preuves sont insuffisantes, rendre `UNKNOWN` ou un désaccord motivé, puis demander la mesure manquante. Les reçus d'une autre famille de proxy ne qualifient pas ces deux nouveaux cas.
3. **Policy → Temporal → Worker.** L'IA propose un identifiant issu d'un catalogue, et **jamais** une commande shell, un playbook non validé, un inventaire ou des arguments libres. Si le changement standard est préapprouvé, que les preuves sont fraîches et que la cible LAB/le Run/le plan concordent, Policy peut admettre **une** exécution idempotente et bornée. Le Worker résout l'identifiant vers le workflow approuvé dans le catalogue. Exemple pour la recette : réarmer une dépendance jetable au moyen d'un rôle Ansible épinglé, sur un inventaire LAB figé. Pas d'Ansible annoncé comme existant sur le chemin qualifié : aucune intégration correspondante n'a été vérifiée. En cas de doute, rejeter l'automatisation et faire remonter l'action proposée à un humain.
4. **Verify → Learn.** Refaire la sonde utilisateur après le workflow et comparer au témoin. Une exécution réussie n'autorise pas de clôture si l'utilisateur subit encore une panne. En conserver la trace après redémarrage, sans nouvelle exécution en relecture.
5. **Écrans par rôle.** GAMMA : chronologie des signaux, hypothèses/contradictions et décision. Temporal : statut et étapes du même workflow, pas un écran vert générique. Grafana : mêmes observations avant/après, même fenêtre et identifiant, ou mention explicite de relecture. Le dossier final relie Run, preuve, version du modèle, décision, workflow, reçu et mesures.

**Critère de fermeture du premier parcours intégral :** un Run positif dont le changement standard est exécuté exactement une fois et re-mesuré ; un Run contradictoire affichant l'abstention et zéro exécution. Pas de script généraliste, pas de production. Réutiliser Core/Evidence/Policy/Temporal/Worker déjà présents avant d'ajouter un adaptateur Ansible. La boucle nouvelle reste distincte de la V12 et de #1035 tant qu'elle n'a pas son propre reçu.
