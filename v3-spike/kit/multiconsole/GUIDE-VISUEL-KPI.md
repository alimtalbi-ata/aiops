# Visuels AIOPS : expliquer l’impact, puis montrer la preuve

![Schéma opérateur et exemple réel de sondes E32](parcours-et-kpi-lab.svg)

## Quels chiffres afficher ?

| Indicateur | Définition et unité | Illustration correcte |
|---|---|---|
| Réussite d’une sonde | Succès / nombre de tentatives, pour le même Run et la même phase | Barres segmentées avant / panne / après ; afficher aussi le dénominateur |
| Disponibilité côté utilisateur | Transactions ou lectures clientes réussies / testées, pour le service concerné | Mini-frise par protocole ou parcours ; ne pas assimiler une sonde cache à un paiement |
| Collecte disponible | Prometheus `up` (0/1) ou pourcentage de collectes réussies sur une fenêtre de cinq minutes | Graphe distinct intitulé « collecte » ; un trou n’est ni zéro ni un service sain |
| Latence | Temps observé du service en ms ; p50/p95 avec périmètre, période et volume si ces données existent | Courbe ou distribution, seuil légendé et population affichée ; aucun percentile estimé sans données adaptées |
| Durée du workflow | Fin Temporal moins début Temporal, en s | Chronologie de l’exécution, séparée du temps de rétablissement |
| Temps de rétablissement | De la première indisponibilité constatée à la première vérification positive admissible | N’afficher que si les deux horodatages mesurés sont disponibles ; sinon « non mesuré » |
| Volume et type d’erreur | Nombre d’événements dédupliqués ou d’échecs par source, service, type et fenêtre ; préciser ce qui est compté | Barres par catégorie : délai dépassé, connexion, capacité, décision refusée. Une classe n’est pas une cause racine. |
| Issue de l’incident | Verdict Verify et état persistant Core ; les compteurs Grafana sont agrégés | Vert uniquement pour un rétablissement vérifié, ambre pour un blocage, gris pour une donnée absente ; texte et icône avec la couleur |

Exemple unique : [E32 rétabli sur d482ff84](https://github.com/alimtalbi-ata/aiops/actions/runs/48998267466/artifacts/16627571111). Le type d’incident est `CACHE_CONNECTION_FAILURE`. Pendant la panne, les cinq sondes de connexion ont échoué ; cela ne signifie ni cinq incidents ni cinq erreurs d’un même code. Le reçu n’établit pas ici la répartition des codes d’erreur. Le workflow Temporal affiche environ 2,06 s, **pas** le délai de rétablissement. Les trois phases donnent 5/5, 0/5, 5/5 ; elles n’autorisent pas une courbe horaire inventée. Le cas négatif sur un autre kit ne doit pas être fusionné avec ce Run.

## À l’écran, une seule question par outil

| Écran | À quoi sert l’écran ? | À mettre en évidence |
|---|---|---|
| GAMMA | Qui est affecté et que sait-on ? | Service, Run, preuves, lien vers Verify. La carte des étapes est un guide, pas un indicateur temps réel. |
| Grafana / Prometheus | Quand et en quelle quantité ? | Unité et fenêtre. Séparer collecte, erreurs et mesure du service ; un graphe agrégé n’est pas une courbe d’incident. |
| Twin / Evidence | Où le symptôme se propage-t-il ? | Nœud source, liens et périmètre mesurés ; relation modélisée ou hypothèse en pointillés dans le schéma. |
| n8n | Quel événement du Twin ou du lab a été transmis ? | Nœud d’entrée, sortie Core, Run, lien ticket si disponible. Pas de preuve d’autorisation par ce seul écran. |
| GLPI / Mattermost | Qu’est-ce que les équipes et les utilisateurs doivent savoir ? | Ticket, impact concret, mise à jour horodatée. Utiliser un vrai ticket et une vraie vue native, ou omettre l’écran. |
| Temporal | Qu’a exécuté le workflow ? | ID, état, tentative et événements ; ne pas conclure sur l’état du service. |
| PostgreSQL / Verify | Quelle est la preuve finale ? | Relecture en lecture seule et mesure côté client, mêmes identifiants ; pas de captures contenant des secrets. |

Pour les montages et les slides : associer chaque extrait à son Run, à sa source et à son périmètre. Mettre les légendes autour des consoles natives plutôt que modifier leurs captures ; distinguer « LAB mesuré », « simulé », « hypothèse » et « historique ». Ne pas régénérer des incidents pour refaire une image.
