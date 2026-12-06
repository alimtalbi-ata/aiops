# E17 : deux décisions sur le même paquet signé, en LAB

Ce dossier met en regard deux incidents E17 dans **deux installations froides isolées du même paquet**. Ce ne sont ni deux familles d’incidents ni les étapes successives d’un même Run. Les deux ZIP originaux ont été contrôlés (taille, SHA-256, CRC) et leurs reçus concordent sur le [producteur 47672261739](https://github.com/alimtalbi-ata/aiops/actions/runs/47672261739), le produit `46e217695fb4fa7302ee7c742eb5ee01877f2d88`, la nomenclature et l’archive des images. Chaque installation a importé 17 images et démarré 13 conteneurs lors de la réception, sans reconstruire le produit. Les deux expériences métier ont ensuite utilisé des profils isolés.

| À montrer | Action standard permise | Approbation humaine requise |
| --- | --- | --- |
| Incident LAB | `RUN-73B9EBAFD43C45F9` | `RUN-E44A7729F0EDE31B` |
| Décision et exécution | Une admission Policy consommée, même Run et même autorisation ; une soumission Worker | `HUMAN_APPROVAL` ; exécution interdite à ce stade ; zéro approbation et zéro soumission |
| Temporal | 11 événements pour le workflow | Recherche du workflow : `NOT_FOUND` ; le Worker n’était pas démarré dans le profil témoin |
| Résultat physique | `RECOVERED` par Verify | Cible toujours `DEGRADED`, quatre références Evidence, pas de résultat d’action |
| Preuve originale | [Récepteur 47675818267, archive 15999171212](https://github.com/alimtalbi-ata/aiops/actions/runs/47675818267/artifacts/15999171212) | [Récepteur 47678578587, archive 15999754393](https://github.com/alimtalbi-ata/aiops/actions/runs/47678578587/artifacts/15999754393), [contre-vérification D](https://github.com/alimtalbi-ata/aiops/issues/1023#issuecomment-7461699547) |

**Conducteur de démo.** Présenter d’abord l’action standard et son résultat mesuré. Changer ensuite explicitement de Run, montrer la décision d’attente et expliquer que le témoin s’arrête avant tout acte d’approbation. Afficher ces résultats comme reçus de recette, pas comme captures natives. Ne pas interpoler de courbes : les mesures brutes avant/après, les captures natives du même Run et le détail des événements Temporal ne sont pas dans ces deux ZIP. Ne pas reprendre les captures VMware/NAS ou n8n pour ces identifiants.

**Limites.** La remédiation après approbation n’a pas été testée ici. Le témoin préapprobation ne prouve pas l’absence d’action dans un environnement ordinaire avec Worker démarré. Learn, reprise et isolation ne sont pas qualifiés par cette paire. Le verdict indépendant de la PR #1035 reste HOLD ; aucune autorisation de production.


## Cas complémentaire : action après décision de test

La [recette 47684733414 (`0af9c29d`)](https://github.com/alimtalbi-ata/aiops/actions/runs/47684733414) ajoute un **troisième Run indépendant** (`RUN-1DA948083A3DB6C6`), installé à froid à partir du même paquet signé, avec comparaison Verify `RUN-03C37921DAD75B4A`. La décision de recette est `SCRIPTED_LAB_SIMULATE_ONLY`, et non une approbation par une personne. Le reçu atteste une réservation, une activité du Worker produit, 11 événements Temporal et le verdict `RECOVERED`. Les médianes HTTP évoluent de 10,643 ms (état sain) à 120,883 ms (incident), puis 10,553 ms (après action). Les deux décisions auditées sont le refus et l’approbation de test ; elles ne correspondent pas à deux exécutions.

[Archive originale 16002702298](https://github.com/alimtalbi-ata/aiops/actions/runs/47684733414/artifacts/16002702298) : 10 553 octets, SHA-256 `d657ffb595456adff773f4231bc173e7076afb3a5bb4cc6f1f7d1daffaed4f87`, neuf fichiers avec CRC contrôlés. L’empreinte du paquet et la nomenclature correspondent aux deux premiers récepteurs. Conserver la distinction : cette recette prouve la chaîne technique après une décision de test, pas une approbation humaine réelle dans GAMMA, ni la continuation du Run préapprobation. Il s’agit d’un reçu agrégé et non d’une capture d’écran ou de valeurs Prometheus.

### Capture native : raccord restant

Sur le SHA exact du paquet, le [GAMMA installé](https://github.com/alimtalbi-ata/aiops/blob/46e217695fb4fa7302ee7c742eb5ee01877f2d88/v3-spike/kit/gamma-container.py#L126-L129) démarre en `container_lab=True` sans opérateur E17. Le [serveur E17](https://github.com/alimtalbi-ata/aiops/blob/46e217695fb4fa7302ee7c742eb5ee01877f2d88/v3-spike/vertical/http_demo.py#L810-L816) réserve cet opérateur au profil jetable sur boucle locale et refuse explicitement le mode conteneur standard. Le HITL embarqué ne suffit donc pas à établir que cet écran commande la même action E17. Conserver cette séparation : réutiliser Playwright et l’opérateur LAB existants pour illustrer leur profil propre, sans exposer une route ou desserrer un contrôle. Un parcours d’approbation par une personne dans le GAMMA installé nécessitera un raccord explicitement conçu et qualifié ; recadrer une capture ne le démontre pas.
