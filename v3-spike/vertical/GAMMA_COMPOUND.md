# P0.19 — Incidents simultanés en LAB

Depuis v3-spike/vertical, exécuter `python -m unittest test_gamma_compound` puis `python test_gamma_compound.py > compound.json`. Le workflow GAMMA independent RCA regression joint ce fichier à gamma-comparison.

Le symptôme de délai dépassé reste fixe. Chaque groupe de signaux est rejoué dans les deux ordres, sans modifier les horodatages. Les contrôles comparent les alertes, les pistes, leurs références de signaux avec le rejeu isolé, le guide attendu et les liens requires orientés de la CMDB.

| Cas | Résultat attendu |
|---|---|
| DNS et SAN | Deux chemins distincts depuis Paiement |
| Identité et WAN avec bruit lyonnais | Deux dépendances partagées par CRM et Paiement, aucune piste lyonnaise |
| Cache, TLS et DNS | Trois pistes pour Paiement |
| SAN et pool SQL | SAN pour Paiement, pool pour CRM |
| SAN ancien | DNS seul |
| DNS contradictoire | SAN seul |
| WAN en double | Une piste WAN et une piste identité |
| DNS contradictoire, SAN ancien et bruit lyonnais | Aucune piste malgré les alertes |

Dans inputs, ~ indique un signal ancien, ! des valeurs contradictoires et + un doublon. Une liste errors vide signifie que les contrôles du cas sont satisfaits. Les chemins décrivent une propagation possible. Le lien du symptôme à une application reste indéterminé. Aucun ordre causal ni impact utilisateur mesuré ne peut être déduit. IA et génération RAG non exécutées. LAB, PROD DENY, L4 HOLD.
