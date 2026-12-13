# E17 nominatif — préparation de la recette opérateur sur d482ff84

**État : chaîne source prête pour la recette ; approbation humaine et exécution sur ce kit non prouvées.**

## Périmètres vérifiés

- [Précédent témoin navigateur `48499492036`](https://github.com/alimtalbi-ata/aiops/actions/runs/48499492036/artifacts/16380688168), kit `ab91c2c9` : ZIP de 27 809 octets SHA-256 `80f4176b9312162c2ea1866b046b7d48627621d8f9d56f2cf5baa485f3e33c90`, 14 entrées CRC vérifiées, PNG natif 1 920 × 1 080 conforme à son reçu. Même Run : 403 sans droit, 200 avec droit de lecture, 403 après révocation. Connexion scriptée ; aucun droit de décision, aucune commande, aucune approbation humaine.
- [Métadonnées signées du candidat commun `d482ff84`](https://github.com/alimtalbi-ata/aiops/actions/runs/48977570435/artifacts/16618139186) : les 147 fichiers collectés par `stage-e17-target.py --check-source … --named-owner` correspondent octet pour octet au contexte scellé (5 autres entrées : Dockerfile et dépendances verrouillées). Neuf tests locaux décision/permission passent sous Python `-O`. Les suites opérateur HTTP/submission n’ont pas été qualifiées par ce contrôle : elles exigent le PostgreSQL de recette dédié, non provisionné ici.
- Sur 26 fichiers ciblés examinés, 23 blobs sont identiques entre candidats. Les trois différences sont la sonde de lecture, le staging qui inclut les dépendances nouvelles du candidat, et le module HITL qui ajoute la branche de saisine n8n sans approbation. La route, les contrôles nominatifs, les migrations 010/011/012 et les reçus Worker E17 restent identiques. Ce constat justifie de réutiliser les contrôles, pas de transférer le résultat navigateur entre kits.

## Une seule recette nouvelle, en présence de l’opérateur

1. **Avant de créer un incident** : confirmer un LAB nominatif durable, isolé et accessible à l’opérateur via IdP/TLS privé. Épingler candidat, cible de test, périmètre et durée. Garder les invitations, liens privés et identifiants hors du dépôt public.
2. **Lecture puis décision** : le même Run et la même cible doivent être visibles en GAMMA. `e17:read` ne confère pas `e17:decide`. Le droit de décision est propre au tenant, à la ressource et au plan. Sans droit actif ou après révocation : pas de commande et pas de reçu d’autorisation. Le contrôle automatisé de refus ne doit pas simuler l’opérateur.
3. **Action explicite** : une personne habilitée prend elle-même la décision. Une approbation est différente de la soumission. Ne pas cliquer à sa place. L’autorisation ne vaut que pour la cible de LAB ; aucune action en production. En cas de retour ambigu ou de timeout après soumission, relire les journaux et ne pas relancer.
4. **Preuve de clôture** : sur le même Run, recouper le reçu de décision, la réservation et l’unique essai Temporal, l’observation client indépendante et l’état Core/PostgreSQL. Conserver un relevé expurgé, sans identité, jeton ou lien privé. Un workflow terminé ou un screenshot seul ne qualifie pas la récupération.

Critère d’arrêt : pas de LAB nominatif durable ou pas d’opérateur réellement disponible → aucun Run ni action. E17 reste ouvert et ne bloque pas la préparation du BOM Enterprise.
