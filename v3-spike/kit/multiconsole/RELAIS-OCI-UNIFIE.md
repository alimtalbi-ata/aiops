# Relais de qualification : transport OCI unifié

## Point d’arrêt confirmé

La [CI 47444999901](https://github.com/alimtalbi-ata/aiops/actions/runs/47444999901) s’est arrêtée avant la production de l’archive signée : 70 tests sur 71 réussis. L’unique échec, `test_member_bound_tracks_largest_exact_profile`, attendait la limite de l’ancien profil (3 355 membres) alors que le profil unifié de 17 images calcule `17 × 258 + 1 = 4 387`. Ne pas relancer ce SHA en l’état.

## Preuves réutilisables

Sur le descendant [e11f21a0](https://github.com/alimtalbi-ata/aiops/commit/e11f21a0c27b06be83544b62a799d1fe7070657c), les **16 tests ciblés passent en local**, en exécutant le code exact extrait du dépôt :

```sh
cd v3-spike/kit/release-lab
python3 -m unittest -v \
  test_oci_envelope.EnvelopeTests.test_member_bound_tracks_largest_exact_profile \
  test_oci_transport
```

La limite de membres suit le plus grand profil exact, et les tests vérifient le transport du BOM de 17 images ainsi que le rejet d’une source étrangère, d’une identité d’image commune contradictoire ou d’une console manquante. Les objets des tests sont des fixtures, pas une archive runtime à distribuer.

## Producteur et réception à froid confirmés

- Producteur [47445450016](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016), commit `8a08bef13c054a7c88418992de5614d6b0b073cf` : 17 images. [Reçu du producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506) : ZIP contrôlé, signature Ed25519 vérifiée indépendamment.
- Récepteur [47446807586](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586), commit `c4698a3d341eb59e0d4d6968c69bde6083897dd8` : même archive et même BOM, 17 images reçues, 13 services démarrés sans sources ni recompilation, cinq cibles de supervision et huit comparaisons de métriques. Les quatre images de recette ne sont pas exécutées dans ce passage. [Reçu du récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586/artifacts/15899628709) : SHA/CRC du ZIP contrôlés.
- [Archive de distribution exacte](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900256320), 2 158 895 780 octets, échéance GitHub le **6 décembre à 00 h 24, heure de Paris**. L’empreinte déclarée pour le ZIP est `82d448b767cfdead0e61c2cf07c7d71276d902204062aa514450ba026dbc04a0` ; pas de copie durable vérifiée dans ce contrôle. L’empreinte de l’archive interne reliée par les deux reçus est `b969462a4f2e5a49d0e929afdc4065c1533f4f309bdc608c76d54d77002e1ada`.

Ne pas rejouer le producteur ni sa réception pour reproduire des preuves déjà présentes. Préserver les octets originaux par le circuit C autorisé. Ce passage ne qualifie ni une campagne métier ou des appliances, ni un scan de vulnérabilités, ni le L4 de la PR #1035, ni la production.

## Choisir le témoin : ce qui a vraiment tourné à froid

| Profil et révision | Ce que le job a effectivement qualifié | Ce qu’il ne faut pas promettre |
| --- | --- | --- |
| [Enterprise historique 47369546120](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120) · `c1e4a4f4` | Le job `enterprise-cold-pull` a vérifié la signature et les identités de transport, démarré les appliances depuis les images froides sans montage source puis exécuté **six épisodes**, sur trois familles. Parmi eux : vCenter récupéré `RUN-F03281064118977D`, NAS non récupéré `RUN-681C32A54C6ECEB4`. Relecture desktop après redémarrage. | Le job séparé `cold-install` est SKIPPED. Ce succès ne qualifie pas l’installeur autonome du profil unifié, l’admission n8n–GLPI ni le train #1035. Les actions relèvent des fixtures LAB, pas d’une réparation d’un système client. |
| [Récepteur unifié 47446807586](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586) · `c4698a3d` | 17 images importées, 13 services démarrés sans sources, cinq cibles de collecte et huit comparaisons. Vérification des quatre appliances. | Appliances vérifiées mais non exécutées. Pas de scénario métier, pas de transfert du résultat vCenter/NAS. |
| [Admission installée 47443072930](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930) · `ed1ad76a` | Profil technique démarré à froid, sept services complémentaires distincts. n8n CLI admet un événement, GAMMA rattache l’incident, GLPI affiche le ticket. PostgreSQL confirme identité et mode DEMO. | Ce n’est pas une distribution unique signée des 20 services. Pas de remédiation, pas de contraste récupéré/non récupéré, pas de comparaison directe des deux empreintes en base sur ce Run. |
| [Preuve SQL installée 47466212630](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630) · `b7fa6e27` | Deux empreintes GAMMA concordent avec PostgreSQL pour `RUN-5CD2DBF83A2A616E`, zéro reçu d’exécution, lecture seule. | Run distinct, sans add-on ni capture. Cette preuve ne complète pas rétroactivement les reçus de l’autre Run. |

**Séquence de reprise.** Pour démontrer dès maintenant deux verdicts à partir d’images froides, s’appuyer sur les preuves historiques et conserver leur étiquette. Pour revendiquer les mêmes scénarios sur le **paquet unifié**, comparer d’abord en lecture seule les empreintes des neuf images runtime et des appliances utilisées par le harnais historique, ainsi que l’identité du contrat de démarrage. Même digest ne vaut pas exécution sur le nouveau profil. Si un écart subsiste, le plus petit contrôle utile est un épisode récupéré et un refus ou non-récupéré de famille différente sur le même paquet signé, avec GAMMA, reçus séparés et verdicts réellement mesurés. Pas de requalification des six cas par défaut, pas de reconstruction d’un original. Toute promotion de #1035 reste conditionnée au verdict indépendant exact de D.

## Résultat de la comparaison signée des deux nomenclatures

J’ai relu [le ZIP signé historique 15860115620](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860115620) et [le ZIP signé unifié 15900027506](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506). Pour chacun : SHA-256 du ZIP et CRC vérifiés, signature Ed25519 vérifiée avec la clé LAB jointe par son producteur, hash du BOM recalculé et comparé au manifeste signé, même plateforme `linux/amd64`, production non autorisée. Ce contrôle ne télécharge ni ne reconstruit les archives d’images et ne confirme pas leur conservation durable.

| Groupe | Manifestes **et** configurations OCI |
| --- | --- |
| Identiques (3 rôles) | `postgres`, `temporal`, `temporal-postgres`. |
| Différents (10 rôles) | `core`, `evidence`, `gamma`, `policy`, `twin`, `worker` ; quatre appliances : `capacity-client`, `e17-target`, `enterprise-browser`, `enterprise-owner`. |
| Ajoutés dans l’unifié (4 rôles) | `alertmanager`, `grafana`, `prometheus`, `temporal-ui`. Aucun rôle historique retiré. |

Par exemple, le manifeste de `gamma` passe de `d6ce384558be…` à `c3d8c8c8456f…`, et celui de `enterprise-owner` de `cc843deec67c…` à `082f45ac90d6…`. Le résultat prouve une différence de contenu OCI, pas sa cause ni une régression fonctionnelle. **Décision technique : ne pas transférer la preuve des six épisodes.** Si l’unifié doit devenir le profil de démonstration métier, préparer deux épisodes ciblés (une récupération et un refus/non-récupéré de famille différente) à partir des appliances correspondant à ses propres empreintes. Garder la campagne historique telle quelle. Aucune CI relancée dans ce contrôle.


## Vérification de compatibilité : pas de sélecteur « deux épisodes » dans le paquet actuel

Contrôle en lecture seule sur le ZIP unifié **15900027506** : les 27 fichiers de `bundle/` (hors manifeste lui-même) concordent, sans fichier supplémentaire, avec le manifeste lié à la signature. Les quatre liens cryptographiques ont été recalculés : nomenclature des images, manifeste de support, vérificateur de support, index SBOM. Le support signé contient la topologie de base (9 services) et son extension observabilité (4 services), pas les surcharges `compose.enterprise-proxy-lab.yml`, `compose.gamma-history-lab.yml` ni `enterprise_oci_campaign.sh`. Le service Worker du Compose de base n'a pas le raccord cible Enterprise ni les variables propres à ce LAB. Leur absence dans la topologie signée ne démontre ni l'absence de code dans les images ni une régression.

| Brique existante | Réemploi possible et limite constatée |
| --- | --- |
| [Récepteur unifié exact c4698a3d](https://github.com/alimtalbi-ata/aiops/blob/c4698a3d341eb59e0d4d6968c69bde6083897dd8/v3-spike/kit/release-lab/console-cold-receiver.py#L77-L137) | Point d'entrée à réutiliser pour l'identité des 17 images et des 13 services. Le récepteur valide l'inventaire fermé, les digests et les réseaux internes, puis arrête les conteneurs en fin de job. Une extension LAB doit opérer **avant le nettoyage**, dans le même daemon contrôlé. Pas de redémarrage opportuniste via `bundle/install-ci.py` : c'est un autre chemin, avec `--pull always`, non qualifié par cette recette. |
| [Harnais Enterprise à la révision unifiée](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/kit/release-lab/enterprise_oci_campaign.sh#L19-L79) | Ne se branche pas tel quel : classification de la nomenclature historique, contrat de reçus distinct, recréation d'un bundle de base, réseau/projet nommés, surcharge Worker et petites dépendances IA épinglées hors BOM. Ne pas réétiqueter les reçus unifiés ni remplacer son Compose par ce harnais. |
| [Exécution des épisodes](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/qa/enterprise_proxy_product_worker_campaign.py#L165-L173), [relecture](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/qa/enterprise_proxy_restart_replay.py#L26-L48) et [captures](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/qa/enterprise_proxy_gamma_product_browser.py#L29-L36) | Sur cette révision, le propriétaire boucle sur 3 familles × 2 verdicts et ne reçoit qu'un chemin de rapport. La relecture et la capture exigent six cas réussis. Filtrer le rapport après exécution n'évite aucun test ; filtrer avant relecture casse les contrats. Aucun mode « deux épisodes » établi, aucune modification des appliances livrées. |

**Décision pour la démo :** garder les deux preuves historiques froides et leur attribution tant qu'une voie ciblée ne ferme pas ces deux lacunes (raccord Worker LAB et sélection des épisodes). Ne pas relancer six cas en attendant. Si B connaît déjà un point d'entrée natif pour la paire sur les mêmes digests, le vérifier avant toute adaptation. Sinon, séparer explicitement **bundle signé inchangé** et **harnais de qualification LAB révisé et épinglé** : tester d'abord le contrat de sélection et les incompatibilités hors runtime ; un changement nécessaire dans une appliance impose un **nouveau** tuple signé et une distinction nette avec l'original, pas un remplacement silencieux.

Critère de fermeture : une exécution commune dont le rapport lie le hash du harnais, les SHA source/producteur/récepteur, BOM et transport signés, le daemon et les identités runtime, ainsi que deux Run ID distincts (vCenter récupéré et NAS non récupéré ou refusé). Par Run, produire le verdict Verify et les mesures brutes, la décision Policy, le reçu Worker exact ou la preuve de son absence, et une capture GAMMA lisible. Vérifier la relecture seulement si on la revendique. Toute ressource non présente dans le BOM (modèles, fixtures, harnais) reste étiquetée **dépendance de qualification LAB**, jamais service du paquet. Ne pas extrapoler à #1035, à la production, ni à un installeur différent.
