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

## Échantillons de forme constructeur, transport toujours AIOPS LAB

Deux ressources de lecture optionnelles suivent les mêmes règles et le
même épinglage d'instance/révision. Elles renvoient un paquet
`synthetic-parser-sample/v1` dont `reference_operation` décrit la source
du format. Le payload est volontairement incomplet. Les chemins
constructeur ne sont pas exposés, aucune authentification constructeur
n'est émulée, aucun SDK constructeur n'est déclaré compatible.

| Profil / ressource | Échantillon et source |
|---|---|
| ONTAP / vendorcapacity | Collection `records` avec `space.size`, `available`, `used`. [ONTAP REST](https://docs.netapp.com/us-en/ontap-restapi/get-storage-volumes.html) |
| ONTAP / vendorreplication | `healthy` et retard `lag_time` en ISO 8601 ; un lien disponible ne suffit pas. [SnapMirror REST](https://docs.netapp.com/us-en/ontap-restapi/get-snapmirror-relationships.html) |
| PowerStore / vendorcapacity | Liste de volumes `id,name,size` ; **taille provisionnée seulement**, pas occupation physique. [PowerStore REST](https://developer.dell.com/apis/3898/versions/4.1.0/docs/Intro-files/01-Overview/01-The-PowerStore-REST-API.md) |
| PowerMax / vendorcapacity | SRP `srpId,total_usable_cap_gb,total_used_cap_gb`, conversion décimale du cas synthétique. [PyU4V, données de test Dell](https://github.com/dell/PyU4V/blob/master/PyU4V/tests/unit_tests/pyu4v_common_data.py) |
| FlashArray / vendorcapacity | Collection `items`, capacité et `space.total_physical`. [FlashArray REST 2.60](https://code.purestorage.com/swagger/redoc/fa2.60-api-reference.html) |

La recette compare les cinq échantillons aux observations normalisées du
même Run, refuse un mauvais profil et une écriture, puis redémarre le
moteur et réinjecte les mêmes Run. Une demande liée à l'ancienne instance
doit toujours recevoir 409, même si le Run et sa révision sont identiques.

## Vues NAS

Pour les profils `ontap-nas`, `flashblade` et `powerscale`, la cible
modélisée est `lab-nas-share-01`. Le bundle NAS expose `protocols`,
`quota`, `snapshots` et `replication`. Les routes individuelles
s'appellent de la même façon. Les vues `paths`, `copies` et les
exemples de formats constructeur sont réservés aux profils qui les
implémentent ; ils retournent 404 sur les profils NAS.

Les répétitions du bundle NAS gardent Run, instance, révision et type
d'incident existant si mappé. Un retard de réplication NAS sans type
canonique spécifiquement vérifié conserve `scenario_type: null`.
