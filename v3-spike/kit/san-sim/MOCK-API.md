# Contrat de lecture du mock stockage

Point d'entrée sur le réseau collector : http://storage-mock-api:8081.
Le jeton mock_api_reader est le seul destiné au futur consommateur ; ne
l'exposer ni au port hôte ni dans les journaux.

| Méthode et ressource | Résultat |
|---|---|
| GET /healthz | Santé du processus, sans jeton et sans preuve métier |
| GET /mock/v1/{profile}/runs/{run}/bundle | Les cinq vues issues d'une lecture du moteur |
| GET /mock/v1/{profile}/runs/{run}/{resource} | capacity, paths, replication, snapshots ou copies |

Profils : powermax, powerstore, flasharray, ontap. Envoyer Authorization:
Bearer suivi du jeton lecteur et un Run de forme RUN-0123456789ABCDEF.
Les sous-vues acceptent une comparaison au format
?revision=3&instance=00000000-0000-0000-0000-000000000000. Les deux valeurs
se prennent dans le bundle de la lecture initiale ; ne pas réutiliser une
preuve quand l'instance a changé. Pas de mode de comparaison par défaut :
sans paramètres, il s'agit d'une observation au moment de la requête.
Les réponses ne sont pas mises en cache.

| Code | Signification |
|---|---|
| 200 | Observation de simulation ; toujours vendor_api_compatible=false |
| 401 | Jeton lecteur absent ou invalide |
| 404 | Profil, Run ou ressource inexistante, ou paramètres mal formés |
| 405 | Méthode non autorisée ; aucune écriture et aucun relais de commande |
| 409 | Instance ou révision périmée |
| 502 | Moteur inaccessible ou réponse incohérente |

Champs communs : api_version, profile, run_id, simulator_instance,
revision, target, resource, data et marqueurs simulated,
physical_io_verified, vendor_api_compatible, production_authorized.
La révision est celle du moteur ; la façade ne la génère pas et ne contient
aucun scénario artificiellement rétabli. Un snapshot local READY et une
copie distante LAGGING sont deux résultats distincts.
